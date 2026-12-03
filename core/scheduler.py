"""
scheduler.py — Lịch kiểm tra định kỳ tự động trạng thái MST nhân sự (APScheduler).
"""

import time
import threading
from datetime import datetime
from apscheduler.schedulers.background import BackgroundScheduler

from core.database import db_session
from core.models import Employee, ScheduleConfig
from core.scraper import GDTScraper
from core.ocr import solve_captcha, is_ocr_available
from core.services import record_lookup_result

_scheduler: BackgroundScheduler | None = None
_job_lock = threading.Lock()
_JOB_ID = "mst_periodic_check"


def run_periodic_check_now() -> dict:
    """
    Thực hiện quét kiểm tra định kỳ toàn bộ nhân sự trong bảng `employees`.
    Sử dụng `GDTScraper` + `ddddocr` tự động; chỉ cập nhật những mã giải được CAPTCHA.
    """
    if not _job_lock.acquire(blocking=False):
        return {"status": "busy", "message": "Tiến trình kiểm tra định kỳ đang chạy"}

    checked = 0
    changed = 0
    errors = 0

    try:
        if not is_ocr_available():
            return {"status": "error", "message": "ddddocr chưa sẵn sàng để chạy tự động"}

        with db_session() as db:
            emp_list = [
                {"id": e.id, "cccd": e.cccd}
                for e in db.query(Employee).all()
            ]

        scraper = GDTScraper()
        for item in emp_list:
            cccd = item["cccd"]
            ok = False
            for _ in range(3):
                try:
                    scraper.init_session(mode="personal")
                    cap_img = scraper.get_captcha_image()
                    if not cap_img:
                        continue
                    ocr_text, conf = solve_captcha(cap_img)
                    if not ocr_text or conf < 0.45:
                        continue
                    data = scraper.lookup_by_cccd(cccd, ocr_text)
                    if isinstance(data, list):
                        data = data[0]
                    with db_session() as db:
                        res = record_lookup_result(
                            db,
                            input_value=cccd,
                            data=data,
                            result_status="Thành công",
                            checked_by="scheduler",
                            sync_employee=True,
                        )
                        if res.get("is_status_changed"):
                            changed += 1
                    checked += 1
                    ok = True
                    break
                except ValueError as ve:
                    if str(ve) == "CAPTCHA_WRONG":
                        time.sleep(2.0)
                        continue
                    with db_session() as db:
                        record_lookup_result(
                            db,
                            input_value=cccd,
                            data=None,
                            result_status="Không tìm thấy" if str(ve) == "NOT_FOUND" else "Lỗi",
                            note=str(ve),
                            checked_by="scheduler",
                            sync_employee=False,
                        )
                    errors += 1
                    ok = True
                    break
                except Exception:
                    time.sleep(2.0)

            if not ok:
                errors += 1
            time.sleep(1.5)

        summary = f"Đã kiểm tra {checked}/{len(emp_list)} nhân sự | Biến động: {changed} | Lỗi: {errors}"
        with db_session() as db:
            cfg = db.query(ScheduleConfig).first()
            if not cfg:
                cfg = ScheduleConfig(enabled=False, interval_hours=24, run_hour=2)
                db.add(cfg)
            cfg.last_run_at = datetime.now()
            cfg.last_summary = summary

        return {
            "status": "ok",
            "checked": checked,
            "changed": changed,
            "errors": errors,
            "summary": summary,
        }
    finally:
        _job_lock.release()


def apply_schedule_config(enabled: bool, interval_hours: int, run_hour: int) -> None:
    """Cập nhật lịch chạy APScheduler theo cấu hình mới."""
    global _scheduler
    if _scheduler is None:
        return
    if _scheduler.get_job(_JOB_ID):
        _scheduler.remove_job(_JOB_ID)

    if enabled:
        hours = max(1, int(interval_hours))
        _scheduler.add_job(
            run_periodic_check_now,
            trigger="interval",
            hours=hours,
            id=_JOB_ID,
            replace_existing=True,
        )


def start_scheduler() -> None:
    """Khởi động BackgroundScheduler khi FastAPI bật."""
    global _scheduler
    if _scheduler is not None:
        return
    _scheduler = BackgroundScheduler()
    _scheduler.start()

    with db_session() as db:
        cfg = db.query(ScheduleConfig).first()
        if not cfg:
            cfg = ScheduleConfig(enabled=False, interval_hours=24, run_hour=2)
            db.add(cfg)
            db.flush()
        if cfg.enabled:
            apply_schedule_config(cfg.enabled, cfg.interval_hours, cfg.run_hour)


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
