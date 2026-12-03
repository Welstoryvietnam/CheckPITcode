"""
routes.py — Các API quản trị, nhân sự, lịch sử tra cứu, cảnh báo & lịch chạy định kỳ (v3.0).
"""

import io
import os
import sys
import csv
import subprocess
import tempfile
from datetime import datetime
from typing import Optional

import openpyxl
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import or_
from sqlalchemy.orm import Session

from core.database import get_db
from core.models import User, Employee, LookupHistory, AlertLog, ScheduleConfig
from core.auth import (
    authenticate_user,
    create_access_token,
    get_current_user,
    require_roles,
    hash_password,
    ROLE_ADMIN,
    ROLE_HR,
    ROLE_ACCOUNTANT,
    VALID_ROLES,
)
from core.services import get_dashboard_stats
from core.scheduler import apply_schedule_config, run_periodic_check_now
from core.exporter import export_to_excel, export_to_csv
from core.registration_exporter import export_htkk_excel, export_05dk_xml

router = APIRouter(prefix="/api", tags=["MST System v3.0"])


# ── Pydantic Schemas ──────────────────────────────────────────

class LoginRequest(BaseModel):
    username: str
    password: str


class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str


class UserCreateRequest(BaseModel):
    username: str
    password: str
    full_name: str = ""
    role: str = ROLE_HR


class UserUpdateRequest(BaseModel):
    full_name: Optional[str] = None
    role: Optional[str] = None
    is_active: Optional[bool] = None
    password: Optional[str] = None


class EmployeeRequest(BaseModel):
    employee_code: str = ""
    full_name: str = ""
    cccd: str
    mst: str = ""
    department: str = ""
    tax_authority: str = ""
    tax_status: str = "Chưa kiểm tra"


class ScheduleUpdateRequest(BaseModel):
    enabled: bool
    interval_hours: int = 24
    run_hour: int = 2


class RegistrationProfileRequest(BaseModel):
    full_name: Optional[str] = None
    employee_code: Optional[str] = None
    department: Optional[str] = None
    date_of_birth: str = ""
    gender: str = ""
    nationality: str = "Việt Nam"
    id_issue_date: str = ""
    id_issue_place: str = ""
    address: str = ""
    reg_status: Optional[str] = None


class RegistrationExportRequest(BaseModel):
    employee_ids: list[int]
    company_mst: str = ""
    company_name: str = ""
    tax_office: str = ""


class MarkSubmittedRequest(BaseModel):
    employee_ids: list[int]


# ── Auth Endpoints ────────────────────────────────────────────

@router.post("/auth/login")
def login(req: LoginRequest, db: Session = Depends(get_db)):
    user = authenticate_user(db, req.username, req.password)
    if not user:
        raise HTTPException(status_code=401, detail="Sai tên đăng nhập hoặc mật khẩu")
    token = create_access_token(user)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "username": user.username,
            "full_name": user.full_name,
            "role": user.role,
        },
    }


@router.get("/auth/me")
def get_me(user: User = Depends(get_current_user)):
    return {
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "role": user.role,
        "is_active": user.is_active,
    }


@router.post("/auth/change-password")
def change_password(
    req: ChangePasswordRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from core.auth import verify_password
    if not verify_password(req.old_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Mật khẩu cũ không đúng")
    if len(req.new_password) < 4:
        raise HTTPException(status_code=400, detail="Mật khẩu mới phải từ 4 ký tự")
    db_user = db.query(User).filter(User.id == user.id).first()
    db_user.password_hash = hash_password(req.new_password)
    db.commit()
    return {"status": "ok"}


# ── User Management (Admin only) ──────────────────────────────

@router.get("/users")
def list_users(
    _: User = Depends(require_roles(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    users = db.query(User).order_by(User.id.asc()).all()
    return [
        {
            "id": u.id,
            "username": u.username,
            "full_name": u.full_name,
            "role": u.role,
            "is_active": u.is_active,
            "created_at": u.created_at.strftime("%d/%m/%Y %H:%M"),
        }
        for u in users
    ]


@router.post("/users")
def create_user(
    req: UserCreateRequest,
    _: User = Depends(require_roles(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    uname = req.username.strip()
    if not uname or len(req.password) < 4:
        raise HTTPException(status_code=400, detail="Tên đăng nhập và mật khẩu (>=4 ký tự) là bắt buộc")
    if req.role not in VALID_ROLES:
        raise HTTPException(status_code=400, detail="Vai trò không hợp lệ")
    if db.query(User).filter(User.username == uname).first():
        raise HTTPException(status_code=400, detail="Tên đăng nhập đã tồn tại")

    u = User(
        username=uname,
        password_hash=hash_password(req.password),
        full_name=req.full_name.strip(),
        role=req.role,
        is_active=True,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return {"id": u.id, "username": u.username, "role": u.role}


@router.put("/users/{user_id}")
def update_user(
    user_id: int,
    req: UserUpdateRequest,
    admin: User = Depends(require_roles(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    u = db.query(User).filter(User.id == user_id).first()
    if not u:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản")
    if req.full_name is not None:
        u.full_name = req.full_name.strip()
    if req.role is not None:
        if req.role not in VALID_ROLES:
            raise HTTPException(status_code=400, detail="Vai trò không hợp lệ")
        u.role = req.role
    if req.is_active is not None:
        if u.id == admin.id and not req.is_active:
            raise HTTPException(status_code=400, detail="Không thể tự khóa tài khoản đang đăng nhập")
        u.is_active = req.is_active
    if req.password:
        u.password_hash = hash_password(req.password)
    db.commit()
    return {"status": "ok"}


@router.delete("/users/{user_id}")
def delete_user(
    user_id: int,
    admin: User = Depends(require_roles(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    if user_id == admin.id:
        raise HTTPException(status_code=400, detail="Không thể xóa chính tài khoản đang đăng nhập")
    u = db.query(User).filter(User.id == user_id).first()
    if not u:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản")
    db.delete(u)
    db.commit()
    return {"status": "ok"}


# ── Dashboard & Alerts ────────────────────────────────────────

@router.get("/dashboard/stats")
def dashboard_stats(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_dashboard_stats(db)


@router.post("/alerts/read-all")
def mark_all_alerts_read(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db.query(AlertLog).filter(AlertLog.is_read == False).update({"is_read": True})  # noqa: E712
    db.commit()
    return {"status": "ok"}


# ── Employees Management ──────────────────────────────────────

@router.get("/employees")
def list_employees(
    q: str = Query("", description="Tìm theo CCCD, MST, Họ tên, Mã NV"),
    department: str = Query(""),
    status_filter: str = Query(""),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Employee)
    if q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Employee.cccd.ilike(like),
                Employee.mst.ilike(like),
                Employee.full_name.ilike(like),
                Employee.employee_code.ilike(like),
            )
        )
    if department.strip():
        query = query.filter(Employee.department == department.strip())
    if status_filter == "active":
        query = query.filter(Employee.tax_status.ilike("%đang hoạt động%"))
    elif status_filter == "inactive":
        query = query.filter(
            ~Employee.tax_status.ilike("%đang hoạt động%"),
            Employee.tax_status != "Chưa kiểm tra",
        )
    elif status_filter == "pending":
        query = query.filter(Employee.tax_status == "Chưa kiểm tra")

    rows = query.order_by(Employee.id.desc()).all()
    return [
        {
            "id": e.id,
            "employee_code": e.employee_code,
            "full_name": e.full_name,
            "cccd": e.cccd,
            "mst": e.mst,
            "department": e.department,
            "tax_authority": e.tax_authority,
            "tax_status": e.tax_status,
            "last_updated": e.last_updated,
            "last_checked_at": e.last_checked_at.strftime("%d/%m/%Y %H:%M") if e.last_checked_at else "",
        }
        for e in rows
    ]


@router.post("/employees")
def upsert_employee(
    req: EmployeeRequest,
    _: User = Depends(require_roles(ROLE_ADMIN, ROLE_HR)),
    db: Session = Depends(get_db),
):
    cccd = req.cccd.strip()
    if not cccd:
        raise HTTPException(status_code=400, detail="CCCD/MST đầu vào không được trống")

    emp = db.query(Employee).filter(Employee.cccd == cccd).first()
    if emp:
        emp.employee_code = req.employee_code.strip() or emp.employee_code
        emp.full_name = req.full_name.strip() or emp.full_name
        emp.mst = req.mst.strip() or emp.mst
        emp.department = req.department.strip() or emp.department
        emp.tax_authority = req.tax_authority.strip() or emp.tax_authority
        if req.tax_status and req.tax_status != "Chưa kiểm tra":
            emp.tax_status = req.tax_status
    else:
        emp = Employee(
            employee_code=req.employee_code.strip(),
            full_name=req.full_name.strip(),
            cccd=cccd,
            mst=req.mst.strip(),
            department=req.department.strip(),
            tax_authority=req.tax_authority.strip(),
            tax_status=req.tax_status or "Chưa kiểm tra",
        )
        db.add(emp)
    db.commit()
    db.refresh(emp)
    return {"id": emp.id, "cccd": emp.cccd}


@router.post("/employees/import")
async def import_employees(
    file: UploadFile = File(...),
    _: User = Depends(require_roles(ROLE_ADMIN, ROLE_HR)),
    db: Session = Depends(get_db),
):
    """
    Import danh sách nhân sự từ Excel/CSV.
    Hỗ trợ cột: [CCCD] hoặc [Mã NV, Họ tên, CCCD, Phòng ban].
    """
    ext = os.path.splitext(file.filename or "")[1].lower()
    content = await file.read()
    rows_raw = []

    try:
        if ext == ".csv":
            text = content.decode("utf-8-sig", errors="replace")
            rows_raw = list(csv.reader(io.StringIO(text)))
        elif ext in (".xlsx", ".xls"):
            wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            ws = wb.active
            rows_raw = [list(r) for r in ws.iter_rows(values_only=True)]
            wb.close()
        else:
            raise HTTPException(status_code=400, detail="Chỉ hỗ trợ .xlsx hoặc .csv")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Lỗi đọc file: {e}")

    added = 0
    updated = 0
    skip_words = {"stt", "cccd", "cmnd", "cmnd/cccd", "số cccd", "mã nv", "ma nv", "họ tên"}

    for idx, row in enumerate(rows_raw):
        cells = [str(c).strip() if c is not None else "" for c in row]
        if not any(cells):
            continue
        if idx == 0 and any(c.lower() in skip_words for c in cells[:3]):
            continue

        # Hỗ trợ 2 định dạng phổ biến:
        # 1 cột: [cccd]
        # 3-4 cột: [employee_code, full_name, cccd, department]
        if len(cells) >= 3 and cells[2]:
            emp_code, full_name, cccd = cells[0], cells[1], cells[2]
            dept = cells[3] if len(cells) > 3 else ""
        else:
            emp_code, full_name, cccd, dept = "", "", cells[0], ""

        if not cccd:
            continue

        existing = db.query(Employee).filter(Employee.cccd == cccd).first()
        if existing:
            if emp_code:
                existing.employee_code = emp_code
            if full_name:
                existing.full_name = full_name
            if dept:
                existing.department = dept
            updated += 1
        else:
            db.add(Employee(
                employee_code=emp_code,
                full_name=full_name,
                cccd=cccd,
                department=dept,
                tax_status="Chưa kiểm tra",
            ))
            added += 1

    db.commit()
    return {"added": added, "updated": updated, "total_processed": added + updated}


@router.delete("/employees/{emp_id}")
def delete_employee(
    emp_id: int,
    _: User = Depends(require_roles(ROLE_ADMIN, ROLE_HR)),
    db: Session = Depends(get_db),
):
    emp = db.query(Employee).filter(Employee.id == emp_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhân viên")
    db.delete(emp)
    db.commit()
    return {"status": "ok"}


@router.get("/employees/export")
def export_employees(
    q: str = Query(""),
    department: str = Query(""),
    status_filter: str = Query(""),
    format: str = Query("excel"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = list_employees(q=q, department=department, status_filter=status_filter, _=user, db=db)
    export_rows = [
        {
            "stt": i + 1,
            "input_value": r["cccd"],
            "mst": r["mst"],
            "name": r["full_name"],
            "tax_authority": r["tax_authority"],
            "cccd": r["cccd"],
            "last_updated": r["last_updated"] or r["last_checked_at"],
            "status": r["tax_status"],
            "result_status": "Thành công" if r["tax_status"] != "Chưa kiểm tra" else "Chờ",
            "note": r["department"],
        }
        for i, r in enumerate(items)
    ]
    suffix = ".xlsx" if format == "excel" else ".csv"
    fd, tmp_path = tempfile.mkstemp(suffix=suffix)
    os.close(fd)
    if format == "excel":
        export_to_excel(export_rows, tmp_path)
        return FileResponse(
            tmp_path,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            filename="Danh_sach_MST_nhan_su.xlsx",
        )
    export_to_csv(export_rows, tmp_path)
    return FileResponse(tmp_path, media_type="text/csv; charset=utf-8", filename="Danh_sach_MST_nhan_su.csv")


# ── Lookup History ────────────────────────────────────────────

@router.get("/history")
def list_history(
    q: str = Query(""),
    limit: int = Query(200, ge=1, le=1000),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(LookupHistory)
    if q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                LookupHistory.input_value.ilike(like),
                LookupHistory.mst.ilike(like),
                LookupHistory.name.ilike(like),
            )
        )
    rows = query.order_by(LookupHistory.checked_at.desc()).limit(limit).all()
    return [
        {
            "id": h.id,
            "input_value": h.input_value,
            "mst": h.mst,
            "name": h.name,
            "tax_authority": h.tax_authority,
            "status": h.status,
            "previous_status": h.previous_status,
            "is_status_changed": h.is_status_changed,
            "last_updated": h.last_updated,
            "result_status": h.result_status,
            "note": h.note,
            "checked_by": h.checked_by,
            "checked_at": h.checked_at.strftime("%d/%m/%Y %H:%M:%S"),
        }
        for h in rows
    ]


# ── Scheduler Config (Admin / HR) ─────────────────────────────

@router.get("/scheduler")
def get_scheduler_config(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cfg = db.query(ScheduleConfig).first()
    if not cfg:
        cfg = ScheduleConfig(enabled=False, interval_hours=24, run_hour=2)
        db.add(cfg)
        db.commit()
        db.refresh(cfg)
    return {
        "enabled": cfg.enabled,
        "interval_hours": cfg.interval_hours,
        "run_hour": cfg.run_hour,
        "last_run_at": cfg.last_run_at.strftime("%d/%m/%Y %H:%M:%S") if cfg.last_run_at else "",
        "last_summary": cfg.last_summary,
    }


@router.put("/scheduler")
def update_scheduler_config(
    req: ScheduleUpdateRequest,
    _: User = Depends(require_roles(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    cfg = db.query(ScheduleConfig).first()
    if not cfg:
        cfg = ScheduleConfig()
        db.add(cfg)
    cfg.enabled = req.enabled
    cfg.interval_hours = max(1, req.interval_hours)
    cfg.run_hour = max(0, min(23, req.run_hour))
    db.commit()
    apply_schedule_config(cfg.enabled, cfg.interval_hours, cfg.run_hour)
    return {"status": "ok"}


@router.post("/scheduler/run-now")
def trigger_scheduler_now(
    _: User = Depends(require_roles(ROLE_ADMIN, ROLE_HR)),
):
    return run_periodic_check_now()


# ── Đăng ký MST mới (Mẫu 05-ĐK-TH-TCT / HTKK & DVC Thuế) ─────

def _serialize_reg_employee(e: Employee) -> dict:
    return {
        "id": e.id,
        "employee_code": e.employee_code,
        "full_name": e.full_name,
        "cccd": e.cccd,
        "mst": e.mst,
        "department": e.department,
        "tax_status": e.tax_status,
        "date_of_birth": e.date_of_birth,
        "gender": e.gender,
        "nationality": e.nationality or "Việt Nam",
        "id_issue_date": e.id_issue_date,
        "id_issue_place": e.id_issue_place,
        "address": e.address,
        "reg_status": e.reg_status or ("Chờ đăng ký" if e.tax_status == "Chưa có MST" else ""),
        "reg_submitted_at": e.reg_submitted_at.strftime("%d/%m/%Y %H:%M") if e.reg_submitted_at else "",
    }


@router.get("/registration/pending")
def list_pending_registrations(
    include_all: bool = Query(False),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Employee)
    if not include_all:
        query = query.filter(
            or_(
                Employee.tax_status == "Chưa có MST",
                Employee.reg_status.in_(["Chờ đăng ký", "Đã nộp hồ sơ ĐK"]),
            )
        )
    rows = query.order_by(Employee.id.desc()).all()
    return [_serialize_reg_employee(e) for e in rows]


@router.put("/employees/{emp_id}/registration")
def update_employee_registration(
    emp_id: int,
    req: RegistrationProfileRequest,
    _: User = Depends(require_roles(ROLE_ADMIN, ROLE_HR)),
    db: Session = Depends(get_db),
):
    emp = db.query(Employee).filter(Employee.id == emp_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhân viên")
    if req.full_name is not None:
        emp.full_name = req.full_name.strip()
    if req.employee_code is not None:
        emp.employee_code = req.employee_code.strip()
    if req.department is not None:
        emp.department = req.department.strip()
    emp.date_of_birth = req.date_of_birth.strip()
    emp.gender = req.gender.strip()
    emp.nationality = req.nationality.strip() or "Việt Nam"
    emp.id_issue_date = req.id_issue_date.strip()
    emp.id_issue_place = req.id_issue_place.strip()
    emp.address = req.address.strip()
    if req.reg_status is not None:
        emp.reg_status = req.reg_status.strip()
    elif not emp.reg_status:
        emp.reg_status = "Chờ đăng ký"
    db.commit()
    return _serialize_reg_employee(emp)


@router.post("/registration/mark-submitted")
def mark_registration_submitted(
    req: MarkSubmittedRequest,
    _: User = Depends(require_roles(ROLE_ADMIN, ROLE_HR)),
    db: Session = Depends(get_db),
):
    if not req.employee_ids:
        raise HTTPException(status_code=400, detail="Chưa chọn nhân viên nào")
    now = datetime.now()
    emps = db.query(Employee).filter(Employee.id.in_(req.employee_ids)).all()
    for emp in emps:
        emp.reg_status = "Đã nộp hồ sơ ĐK"
        emp.reg_submitted_at = now
    db.commit()
    return {"updated": len(emps)}


@router.post("/registration/export-htkk")
def export_registration_htkk(
    req: RegistrationExportRequest,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    emps = db.query(Employee).filter(Employee.id.in_(req.employee_ids)).all()
    if not emps:
        raise HTTPException(status_code=400, detail="Không tìm thấy nhân viên được chọn")
    fd, tmp_path = tempfile.mkstemp(suffix=".xlsx")
    os.close(fd)
    export_htkk_excel([_serialize_reg_employee(e) for e in emps], tmp_path)
    return FileResponse(
        tmp_path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename="Bang_ke_05_DK_TH_TCT_HTKK.xlsx",
    )


@router.post("/registration/export-xml")
def export_registration_xml(
    req: RegistrationExportRequest,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    emps = db.query(Employee).filter(Employee.id.in_(req.employee_ids)).all()
    if not emps:
        raise HTTPException(status_code=400, detail="Không tìm thấy nhân viên được chọn")
    fd, tmp_path = tempfile.mkstemp(suffix=".xml")
    os.close(fd)
    company_info = {
        "company_mst": req.company_mst,
        "company_name": req.company_name,
        "tax_office": req.tax_office,
    }
    export_05dk_xml(company_info, [_serialize_reg_employee(e) for e in emps], tmp_path)
    return FileResponse(
        tmp_path,
        media_type="application/xml; charset=utf-8",
        filename="05_DK_TH_TCT_DVC_Thue.xml",
    )


@router.post("/registration/open-portal")
def open_desktop_portal_module(_: User = Depends(get_current_user)):
    """Khởi chạy cửa sổ Cổng Dịch vụ công nhúng (PyQt6-WebEngine) hỗ trợ tự động điền 05-ĐK."""
    root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    script_path = os.path.join(root_dir, "ui", "portal_window.py")
    if not os.path.exists(script_path):
        raise HTTPException(status_code=404, detail="Không tìm thấy module portal_window.py")
    try:
        subprocess.Popen([sys.executable, script_path], cwd=root_dir)
        return {"status": "ok", "message": "Đã mở cửa sổ Cổng Dịch vụ công & Tự động điền 05-ĐK!"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Không thể mở cửa sổ trên máy chủ: {e}")
