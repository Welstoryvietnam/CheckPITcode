"""
models.py — Các bảng dữ liệu cốt lõi cho Hệ thống Quản lý & Tra cứu MST TNCN v3.0.
"""

from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Boolean, DateTime, ForeignKey, Text
)
from sqlalchemy.orm import relationship
from core.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(64), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    full_name = Column(String(120), default="")
    role = Column(String(32), default="hr", nullable=False)  # admin | hr | accountant
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.now, nullable=False)


class Employee(Base):
    __tablename__ = "employees"

    id = Column(Integer, primary_key=True, index=True)
    employee_code = Column(String(50), index=True, default="")
    full_name = Column(String(150), default="")
    cccd = Column(String(32), unique=True, index=True, nullable=False)
    mst = Column(String(32), index=True, default="")
    department = Column(String(120), index=True, default="")
    tax_authority = Column(String(200), default="")
    tax_status = Column(String(200), index=True, default="Chưa kiểm tra")
    last_updated = Column(String(50), default="")
    last_checked_at = Column(DateTime, nullable=True)
    # Thông tin phục vụ đăng ký MST mới (Mẫu 05-ĐK-TH-TCT)
    date_of_birth = Column(String(20), default="")
    gender = Column(String(16), default="")
    nationality = Column(String(64), default="Việt Nam")
    id_issue_date = Column(String(20), default="")
    id_issue_place = Column(String(150), default="")
    address = Column(String(255), default="")
    reg_status = Column(String(50), default="")  # "" | "Chờ đăng ký" | "Đã nộp hồ sơ ĐK" | "Đã cấp MST"
    reg_submitted_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.now, nullable=False)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, nullable=False)

    histories = relationship("LookupHistory", back_populates="employee", cascade="all, delete-orphan")
    alerts = relationship("AlertLog", back_populates="employee", cascade="all, delete-orphan")


class LookupBatch(Base):
    __tablename__ = "lookup_batches"

    id = Column(Integer, primary_key=True, index=True)
    batch_name = Column(String(150), default="Đợt tra cứu")
    created_by = Column(String(64), default="system")
    total_count = Column(Integer, default=0)
    success_count = Column(Integer, default=0)
    failed_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.now, nullable=False)

    items = relationship("LookupHistory", back_populates="batch", cascade="all, delete-orphan")


class LookupHistory(Base):
    __tablename__ = "lookup_history"

    id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(Integer, ForeignKey("lookup_batches.id", ondelete="SET NULL"), nullable=True)
    employee_id = Column(Integer, ForeignKey("employees.id", ondelete="SET NULL"), nullable=True)
    input_value = Column(String(32), index=True, nullable=False)
    mst = Column(String(32), default="")
    name = Column(String(150), default="")
    tax_authority = Column(String(200), default="")
    status = Column(String(200), default="")
    previous_status = Column(String(200), default="")
    is_status_changed = Column(Boolean, default=False, nullable=False)
    last_updated = Column(String(50), default="")
    result_status = Column(String(64), default="Thành công")
    note = Column(Text, default="")
    checked_by = Column(String(64), default="system")
    checked_at = Column(DateTime, default=datetime.now, index=True, nullable=False)

    batch = relationship("LookupBatch", back_populates="items")
    employee = relationship("Employee", back_populates="histories")


class AlertLog(Base):
    __tablename__ = "alert_logs"

    id = Column(Integer, primary_key=True, index=True)
    employee_id = Column(Integer, ForeignKey("employees.id", ondelete="CASCADE"), nullable=True)
    cccd = Column(String(32), index=True, default="")
    employee_name = Column(String(150), default="")
    old_status = Column(String(200), default="")
    new_status = Column(String(200), default="")
    message = Column(Text, nullable=False)
    is_read = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.now, index=True, nullable=False)

    employee = relationship("Employee", back_populates="alerts")


class ScheduleConfig(Base):
    __tablename__ = "schedule_configs"

    id = Column(Integer, primary_key=True, index=True)
    enabled = Column(Boolean, default=False, nullable=False)
    interval_hours = Column(Integer, default=24, nullable=False)
    run_hour = Column(Integer, default=2, nullable=False)
    last_run_at = Column(DateTime, nullable=True)
    last_summary = Column(Text, default="")
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, nullable=False)
