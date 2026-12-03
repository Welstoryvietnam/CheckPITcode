"""
web_app.py — Phiên bản Web App của Hệ thống Tra cứu MST TNCN hàng loạt v2.0
Phát triển: thang88.tran | Welstory Vietnam

Chạy bằng lệnh:
    python web_app.py
Hoặc mở cho toàn mạng LAN công ty:
    uvicorn web_app:app --host 0.0.0.0 --port 8000
"""

import os
import io
import csv
import uuid
import base64
import tempfile
from contextlib import asynccontextmanager
from typing import Optional
from fastapi import FastAPI, UploadFile, File, HTTPException, Header, Depends
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy.orm import Session
import openpyxl

from core.scraper import GDTScraper
from core.ocr import solve_captcha, is_ocr_available
from core.exporter import export_to_excel, export_to_csv
from core.database import init_db, get_db
from core.auth import decode_token
from core.services import record_lookup_result
from core.scheduler import start_scheduler, stop_scheduler
from api.routes import router as v3_router

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(ROOT_DIR, "web")
ASSETS_DIR = os.path.join(ROOT_DIR, "assets")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    start_scheduler()
    yield
    stop_scheduler()


app = FastAPI(
    title="Hệ thống Quản lý & Tra cứu MST TNCN v3.0, phát triển thang88.tran",
    version="3.0.0",
    lifespan=lifespan,
)

app.include_router(v3_router)

# Mount thư mục assets (logo, icon)
if os.path.exists(ASSETS_DIR):
    app.mount("/assets", StaticFiles(directory=ASSETS_DIR), name="assets")

# Lưu trữ các phiên scraper theo session_id trên trình duyệt
_SESSIONS: dict[str, GDTScraper] = {}


def _get_scraper(session_id: str) -> GDTScraper:
    if session_id not in _SESSIONS:
        if len(_SESSIONS) > 200:
            # Dọn bớt session cũ
            oldest = next(iter(_SESSIONS))
            _SESSIONS.pop(oldest, None)
        _SESSIONS[session_id] = GDTScraper()
    return _SESSIONS[session_id]


def _pil_to_base64(img) -> str:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


# ── Models ────────────────────────────────────────────────────

class AutoLookupRequest(BaseModel):
    session_id: str
    value: str
    mode: str = "cccd"          # "cccd" hoặc "mst"
    auto_ocr: bool = True
    ocr_threshold: float = 0.5  # 0.1 - 1.0
    max_attempts: int = 4
    sync_employee: bool = True


class ManualLookupRequest(BaseModel):
    session_id: str
    value: str
    mode: str = "cccd"
    captcha_text: str
    sync_employee: bool = True


def _extract_user_claims(authorization: Optional[str]) -> tuple[str, str]:
    if authorization and authorization.lower().startswith("bearer "):
        payload = decode_token(authorization.split(" ", 1)[1].strip())
        if payload and payload.get("sub"):
            return payload["sub"], payload.get("role", "recruiter")
    return "web_user", "recruiter"


class ExportRequest(BaseModel):
    rows: list[dict]
    format: str = "excel"       # "excel" hoặc "csv"


# ── Endpoints ─────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def index():
    html_path = os.path.join(WEB_DIR, "index.html")
    with open(html_path, encoding="utf-8") as f:
        return f.read()


@app.get("/api/status")
async def status():
    return {
        "ocr_available": is_ocr_available(),
        "version": "3.0",
        "author": "thang88.tran",
    }


@app.post("/api/parse-file")
async def parse_file(file: UploadFile = File(...)):
    """Đọc danh sách CMND/CCCD/MST từ file Excel hoặc CSV người dùng tải lên."""
    ext = os.path.splitext(file.filename or "")[1].lower()
    content = await file.read()
    skip_headers = {
        "cmnd", "cccd", "mst", "số cmnd", "số cccd",
        "mã số thuế", "cmnd/cccd", "số cmnd/cccd", "stt",
    }
    values: list[str] = []

    try:
        if ext == ".csv":
            text = content.decode("utf-8-sig", errors="replace")
            reader = csv.reader(io.StringIO(text))
            for i, row in enumerate(reader):
                if row:
                    v = str(row[0]).strip()
                    if v and (i > 0 or v.lower() not in skip_headers):
                        values.append(v)
        elif ext in (".xlsx", ".xls"):
            wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            ws = wb.active
            for i, row in enumerate(ws.iter_rows(values_only=True)):
                if row and row[0] is not None:
                    v = str(row[0]).strip()
                    if i == 0 and v.lower() in skip_headers:
                        continue
                    if v:
                        values.append(v)
            wb.close()
        else:
            raise HTTPException(status_code=400, detail="Chỉ hỗ trợ file .xlsx hoặc .csv")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Lỗi đọc file: {e}")

    return {"values": values, "count": len(values)}


def _fallback_personal_auto(
    scraper: GDTScraper,
    value: str,
    ocr_threshold: float,
    db: Session,
    checked_by: str,
    sync_employee: bool,
    logs: list[str],
):
    """Tự động kiểm tra bổ sung sang mstcn.jsp (Cá nhân) khi mstdn.jsp trả về NOT_FOUND."""
    if not is_ocr_available():
        return None
    logs.append(f"🔄 [{value}] Không thấy trên mstdn.jsp, đang kiểm tra tiếp trên mstcn.jsp (Cá nhân)...")
    for _ in range(1, 5):
        try:
            scraper.init_session(mode="personal")
            fb_img = scraper.get_captcha_image()
            fb_ocr, fb_conf = solve_captcha(fb_img) if fb_img else ("", 0.0)
            if not fb_ocr or fb_conf < ocr_threshold:
                continue
            fb_data = scraper.lookup_by_cccd(value, fb_ocr)
            if isinstance(fb_data, list):
                fb_data = fb_data[0]
            record_lookup_result(
                db, input_value=value, data=fb_data,
                result_status="Thành công", checked_by=checked_by,
                sync_employee=sync_employee,
            )
            db.commit()
            return {"status": "ok", "data": fb_data, "logs": logs}
        except ValueError as fb_e:
            if str(fb_e) == "CAPTCHA_WRONG":
                continue
            return {"status": "not_found", "logs": logs}
        except Exception:
            break
    return None


@app.post("/api/lookup-auto")
def lookup_auto(
    req: AutoLookupRequest,
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    """
    Thực hiện tra cứu 1 mã với cơ chế tự động giải CAPTCHA bằng AI (ddddocr).
    Tự động lưu lịch sử tra cứu và đối chiếu vào bảng nhân sự.
    """
    scraper = _get_scraper(req.session_id)
    gdt_mode = "personal" if req.mode == "cccd" else "business"
    checked_by, user_role = _extract_user_claims(authorization)
    allow_sync = bool(req.sync_employee and user_role != "recruiter")
    allow_reg_not_found = (user_role == "admin")
    logs: list[str] = []

    # Nếu bật OCR tự động, thử tối đa max_attempts lần
    if req.auto_ocr and is_ocr_available():
        for attempt in range(1, req.max_attempts + 1):
            try:
                scraper.init_session(mode=gdt_mode)
            except ConnectionError as e:
                return {"status": "error", "error": f"CONNECTION: {e}", "logs": logs}

            cap_img = scraper.get_captcha_image()
            ocr_text, conf = solve_captcha(cap_img) if cap_img else ("", 0.0)
            prefix = "🤖 OCR" if attempt == 1 else f"🤖 OCR lại (lần {attempt})"
            logs.append(f"{prefix} [{req.value}]: '{ocr_text}' (confidence={conf:.0%})")

            # Nếu dưới ngưỡng tự tin -> trả ảnh về cho người dùng xác nhận ngay
            if not ocr_text or conf < req.ocr_threshold:
                return {
                    "status": "need_captcha",
                    "captcha_image": _pil_to_base64(cap_img) if cap_img else "",
                    "ocr_hint": ocr_text,
                    "ocr_confidence": conf,
                    "logs": logs,
                }

            # Gửi tra cứu (GDTScraper đã tự căn 2.3s chống F5 rate-limit)
            try:
                data = scraper.lookup_by_cccd(req.value, ocr_text) if req.mode == "cccd" else scraper.lookup_by_mst(req.value, ocr_text)
                if isinstance(data, list):
                    data = data[0]
                record_lookup_result(
                    db,
                    input_value=req.value,
                    data=data,
                    result_status="Thành công",
                    checked_by=checked_by,
                    sync_employee=allow_sync,
                )
                db.commit()
                return {"status": "ok", "data": data, "logs": logs}
            except ValueError as e:
                code = str(e)
                if code == "CAPTCHA_WRONG":
                    logs.append(f"⚠️ [{req.value}] Sai CAPTCHA (lần {attempt}), đang tải ảnh mới...")
                    continue
                elif code == "NOT_FOUND":
                    if req.mode in ("both", "mst"):
                        fb_res = _fallback_personal_auto(
                            scraper, req.value, req.ocr_threshold, db, checked_by, allow_sync, logs
                        )
                        if fb_res is not None:
                            if fb_res.get("status") == "ok":
                                return fb_res
                            # Chỉ tài khoản admin mới tự động chuyển người chưa có MST sang Chờ đăng ký
                            record_lookup_result(
                                db, input_value=req.value, data=None,
                                result_status="Không tìm thấy", note="NOT_FOUND",
                                checked_by=checked_by, sync_employee=allow_reg_not_found,
                            )
                            db.commit()
                            return fb_res
                        # Nếu OCR thất bại khi tra cứu cổng 2 -> trả CAPTCHA của cổng Cá nhân cho người dùng nhập
                        try:
                            scraper.init_session(mode="personal")
                            cap_img2 = scraper.get_captcha_image()
                            hint2, conf2 = solve_captcha(cap_img2) if cap_img2 else ("", 0.0)
                            return {
                                "status": "need_captcha",
                                "next_mode": "cccd",
                                "captcha_image": _pil_to_base64(cap_img2) if cap_img2 else "",
                                "ocr_hint": hint2,
                                "ocr_confidence": conf2,
                                "message": "Không thấy ở cổng Chung/HKD — vui lòng nhập CAPTCHA để kiểm tra tiếp cổng Cá nhân (mstcn.jsp)",
                                "logs": logs,
                            }
                        except ConnectionError:
                            pass
                    record_lookup_result(
                        db, input_value=req.value, data=None,
                        result_status="Không tìm thấy", note="NOT_FOUND",
                        checked_by=checked_by, sync_employee=allow_reg_not_found,
                    )
                    db.commit()
                    return {"status": "not_found", "logs": logs}
                else:
                    return {"status": "error", "error": code, "logs": logs}
            except ConnectionError as e:
                return {"status": "error", "error": f"CONNECTION: {e}", "logs": logs}

    # Khi tắt OCR hoặc sau khi thử tự động chưa qua -> tải ảnh CAPTCHA mới để người dùng nhập trên web
    try:
        scraper.init_session(mode=gdt_mode)
        cap_img = scraper.get_captcha_image()
        ocr_hint, conf = solve_captcha(cap_img) if (req.auto_ocr and cap_img and is_ocr_available()) else ("", 0.0)
        return {
            "status": "need_captcha",
            "captcha_image": _pil_to_base64(cap_img) if cap_img else "",
            "ocr_hint": ocr_hint,
            "ocr_confidence": conf,
            "logs": logs,
        }
    except ConnectionError as e:
        return {"status": "error", "error": f"CONNECTION: {e}", "logs": logs}


@app.post("/api/lookup-manual")
def lookup_manual(
    req: ManualLookupRequest,
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    """Gửi mã CAPTCHA do người dùng xác nhận trên trình duyệt."""
    scraper = _get_scraper(req.session_id)
    gdt_mode = "personal" if req.mode == "cccd" else "business"
    checked_by, user_role = _extract_user_claims(authorization)
    allow_sync = bool(req.sync_employee and user_role != "recruiter")
    allow_reg_not_found = (user_role == "admin")

    try:
        data = (
            scraper.lookup_by_cccd(req.value, req.captcha_text)
            if req.mode == "cccd"
            else scraper.lookup_by_mst(req.value, req.captcha_text)
        )
        if isinstance(data, list):
            data = data[0]
        record_lookup_result(
            db,
            input_value=req.value,
            data=data,
            result_status="Thành công",
            checked_by=checked_by,
            sync_employee=allow_sync,
        )
        db.commit()
        return {"status": "ok", "data": data}
    except ValueError as e:
        code = str(e)
        if code == "CAPTCHA_WRONG":
            # Tải sẵn CAPTCHA mới để người dùng nhập lại ngay
            try:
                scraper.init_session(mode=gdt_mode)
                cap_img = scraper.get_captcha_image()
                ocr_hint, conf = solve_captcha(cap_img) if (cap_img and is_ocr_available()) else ("", 0.0)
                return {
                    "status": "need_captcha",
                    "captcha_image": _pil_to_base64(cap_img) if cap_img else "",
                    "ocr_hint": ocr_hint,
                    "ocr_confidence": conf,
                    "message": "Sai mã CAPTCHA, vui lòng nhập lại!",
                }
            except ConnectionError as ce:
                return {"status": "error", "error": f"CONNECTION: {ce}"}
        elif code == "NOT_FOUND":
            if req.mode in ("both", "mst"):
                fb_logs: list[str] = []
                fb_res = _fallback_personal_auto(
                    scraper, req.value, 0.45, db, checked_by, allow_sync, fb_logs
                )
                if fb_res is not None:
                    if fb_res.get("status") == "ok":
                        return fb_res
                    record_lookup_result(
                        db, input_value=req.value, data=None,
                        result_status="Không tìm thấy", note="NOT_FOUND",
                        checked_by=checked_by, sync_employee=allow_reg_not_found,
                    )
                    db.commit()
                    return fb_res
                try:
                    scraper.init_session(mode="personal")
                    cap_img2 = scraper.get_captcha_image()
                    hint2, conf2 = solve_captcha(cap_img2) if (cap_img2 and is_ocr_available()) else ("", 0.0)
                    return {
                        "status": "need_captcha",
                        "next_mode": "cccd",
                        "captcha_image": _pil_to_base64(cap_img2) if cap_img2 else "",
                        "ocr_hint": hint2,
                        "ocr_confidence": conf2,
                        "message": "Không thấy ở cổng Chung/HKD — nhập CAPTCHA để kiểm tra tiếp cổng Cá nhân (mstcn.jsp)",
                    }
                except ConnectionError:
                    pass
            record_lookup_result(
                db, input_value=req.value, data=None,
                result_status="Không tìm thấy", note="NOT_FOUND",
                checked_by=checked_by, sync_employee=allow_reg_not_found,
            )
            db.commit()
            return {"status": "not_found"}
        return {"status": "error", "error": code}
    except ConnectionError as e:
        return {"status": "error", "error": f"CONNECTION: {e}"}


@app.post("/api/export")
def export_results(req: ExportRequest):
    """Xuất kết quả ra file Excel (.xlsx) hoặc CSV (.csv) để tải về trình duyệt."""
    if not req.rows:
        raise HTTPException(status_code=400, detail="Không có dữ liệu để xuất")

    suffix = ".xlsx" if req.format == "excel" else ".csv"
    fd, tmp_path = tempfile.mkstemp(suffix=suffix)
    os.close(fd)

    if req.format == "excel":
        export_to_excel(req.rows, tmp_path)
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        filename = "Ket_qua_tra_cuu_MST.xlsx"
    else:
        export_to_csv(req.rows, tmp_path)
        media_type = "text/csv; charset=utf-8"
        filename = "Ket_qua_tra_cuu_MST.csv"

    return FileResponse(tmp_path, media_type=media_type, filename=filename)


if __name__ == "__main__":
    import sys
    import uvicorn
    import socket

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    port = int(os.environ.get("PORT", "8001"))
    hostname = socket.gethostname()
    local_ip = socket.gethostbyname(hostname)
    print("=" * 60)
    print("  WEB APP: Hệ thống Quản lý & Tra cứu MST TNCN v3.0")
    print("  Phát triển: thang88.tran | Welstory Vietnam")
    print("=" * 60)
    print(f"  -> Mở trên máy này:      http://localhost:{port}")
    print(f"  -> Mở từ máy khác (LAN): http://{local_ip}:{port}")
    print("=" * 60)
    uvicorn.run(app, host="0.0.0.0", port=port)
