"""
services.py — Nghiệp vụ dùng chung: lưu kết quả tra cứu, đối chiếu nhân sự, phát hiện biến động & thống kê Dashboard.
"""

from datetime import datetime
from typing import Optional
from sqlalchemy import func
from sqlalchemy.orm import Session

from core.models import Employee, LookupBatch, LookupHistory, AlertLog


def normalize_status_category(status_text: str) -> str:
    """Phân loại trạng thái MST về 3 nhóm chuẩn để thống kê."""
    s = (status_text or "").lower()
    if not s or "chưa kiểm tra" in s or "chờ" in s:
        return "pending"
    if "đang hoạt động" in s or "dang hoat dong" in s:
        return "active"
    return "inactive"


def record_lookup_result(
    db: Session,
    input_value: str,
    data: Optional[dict],
    result_status: str = "Thành công",
    note: str = "",
    checked_by: str = "system",
    batch_id: Optional[int] = None,
    sync_employee: bool = True,
) -> dict:
    """
    Ghi nhận một kết quả tra cứu vào `lookup_history`.
    Nếu `sync_employee=True` hoặc CCCD/MST đã có trong `employees`, tự động cập nhật trạng thái
    và tạo `AlertLog` nếu phát hiện trạng thái MST thay đổi.
    """
    val = (input_value or "").strip()
    now = datetime.now()

    mst = (data or {}).get("mst", "")
    name = (data or {}).get("name", "")
    tax_authority = (data or {}).get("tax_authority", "")
    new_status = (data or {}).get("status", "")
    last_updated = (data or {}).get("last_updated") or (data or {}).get("issue_date", "")

    emp = db.query(Employee).filter(Employee.cccd == val).first()
    if not emp and mst:
        emp = db.query(Employee).filter(Employee.mst == mst).first()

    previous_status = emp.tax_status if emp else ""
    is_changed = False

    if result_status == "Thành công" and new_status:
        if emp:
            if previous_status and previous_status != "Chưa kiểm tra" and previous_status != new_status:
                is_changed = True
                alert = AlertLog(
                    employee_id=emp.id,
                    cccd=emp.cccd,
                    employee_name=emp.full_name or name,
                    old_status=previous_status,
                    new_status=new_status,
                    message=(
                        f"Nhân sự {emp.full_name or name} ({emp.cccd}) thay đổi trạng thái MST: "
                        f"'{previous_status}' → '{new_status}'"
                    ),
                )
                db.add(alert)

            emp.mst = mst or emp.mst
            emp.full_name = emp.full_name or name
            emp.tax_authority = tax_authority or emp.tax_authority
            emp.tax_status = new_status
            emp.last_updated = last_updated or emp.last_updated
            emp.last_checked_at = now
            if emp.reg_status in ("Chờ đăng ký", "Đã nộp hồ sơ ĐK"):
                emp.reg_status = "Đã cấp MST"
        elif sync_employee:
            emp = Employee(
                cccd=val,
                mst=mst,
                full_name=name,
                tax_authority=tax_authority,
                tax_status=new_status,
                last_updated=last_updated,
                last_checked_at=now,
            )
            db.add(emp)
            db.flush()
    elif result_status == "Không tìm thấy":
        if emp:
            emp.tax_status = "Chưa có MST"
            emp.last_checked_at = now
            if not emp.reg_status:
                emp.reg_status = "Chờ đăng ký"
        elif sync_employee:
            emp = Employee(
                cccd=val,
                tax_status="Chưa có MST",
                reg_status="Chờ đăng ký",
                last_checked_at=now,
            )
            db.add(emp)
            db.flush()

    hist = LookupHistory(
        batch_id=batch_id,
        employee_id=emp.id if emp else None,
        input_value=val,
        mst=mst,
        name=name,
        tax_authority=tax_authority,
        status=new_status,
        previous_status=previous_status,
        is_status_changed=is_changed,
        last_updated=last_updated,
        result_status=result_status,
        note=note,
        checked_by=checked_by,
        checked_at=now,
    )
    db.add(hist)
    db.flush()

    return {
        "history_id": hist.id,
        "employee_id": emp.id if emp else None,
        "is_status_changed": is_changed,
        "previous_status": previous_status,
    }


def get_dashboard_stats(db: Session) -> dict:
    """Tổng hợp số liệu cho Dashboard."""
    employees = db.query(Employee).all()
    total_emp = len(employees)
    active_cnt = 0
    inactive_cnt = 0
    pending_cnt = 0
    dept_map: dict[str, dict] = {}

    for e in employees:
        cat = normalize_status_category(e.tax_status)
        if cat == "active":
            active_cnt += 1
        elif cat == "inactive":
            inactive_cnt += 1
        else:
            pending_cnt += 1

        dept = e.department.strip() if e.department else "Chưa phân phòng ban"
        if dept not in dept_map:
            dept_map[dept] = {"department": dept, "total": 0, "active": 0, "inactive": 0, "pending": 0}
        dept_map[dept]["total"] += 1
        dept_map[dept][cat] += 1

    unread_alerts = db.query(AlertLog).filter(AlertLog.is_read == False).count()  # noqa: E712
    total_lookups = db.query(LookupHistory).count()
    recent_alerts = (
        db.query(AlertLog)
        .order_by(AlertLog.created_at.desc())
        .limit(10)
        .all()
    )

    return {
        "total_employees": total_emp,
        "active_count": active_cnt,
        "inactive_count": inactive_cnt,
        "pending_count": pending_cnt,
        "unread_alerts": unread_alerts,
        "total_lookups": total_lookups,
        "departments": list(dept_map.values()),
        "recent_alerts": [
            {
                "id": a.id,
                "cccd": a.cccd,
                "employee_name": a.employee_name,
                "old_status": a.old_status,
                "new_status": a.new_status,
                "message": a.message,
                "is_read": a.is_read,
                "created_at": a.created_at.strftime("%d/%m/%Y %H:%M"),
            }
            for a in recent_alerts
        ],
    }
