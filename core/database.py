"""
database.py — Quản lý kết nối SQLAlchemy (SQLite nội bộ hoặc PostgreSQL trên Cloud).
"""

import os
import sys
from contextlib import contextmanager
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

if getattr(sys, "frozen", False):
    ROOT_DIR = os.path.dirname(sys.executable)
else:
    ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

if os.environ.get("VERCEL"):
    DATA_DIR = "/tmp/mst_data"
else:
    DATA_DIR = os.path.join(ROOT_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)

DEFAULT_SQLITE_PATH = os.path.join(DATA_DIR, "mst_system.db")


def get_database_url() -> str:
    """Lấy DATABASE_URL từ biến môi trường, mặc định dùng SQLite cục bộ."""
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        return f"sqlite:///{DEFAULT_SQLITE_PATH}"
    # Một số nền tảng Cloud (Heroku/Railway/Render) trả về postgres://
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    return url


DATABASE_URL = get_database_url()
IS_SQLITE = DATABASE_URL.startswith("sqlite")

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if IS_SQLITE else {},
    pool_pre_ping=True,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    """FastAPI Dependency cung cấp phiên làm việc Database."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def db_session():
    """Context manager tiện lợi cho Desktop App / Background Scheduler."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _ensure_employee_columns():
    """Bổ sung cột mới cho bảng employees nếu DB cũ đã tồn tại."""
    from sqlalchemy import inspect, text
    inspector = inspect(engine)
    if "employees" not in inspector.get_table_names():
        return
    existing = {c["name"] for c in inspector.get_columns("employees")}
    new_cols = {
        "date_of_birth": "VARCHAR(20) DEFAULT ''",
        "gender": "VARCHAR(16) DEFAULT ''",
        "nationality": "VARCHAR(64) DEFAULT 'Việt Nam'",
        "id_issue_date": "VARCHAR(20) DEFAULT ''",
        "id_issue_place": "VARCHAR(150) DEFAULT ''",
        "address": "VARCHAR(255) DEFAULT ''",
        "reg_status": "VARCHAR(50) DEFAULT ''",
        "reg_submitted_at": "DATETIME",
    }
    with engine.begin() as conn:
        for col_name, col_def in new_cols.items():
            if col_name not in existing:
                conn.execute(text(f"ALTER TABLE employees ADD COLUMN {col_name} {col_def}"))


def init_db():
    """Tạo toàn bộ bảng nếu chưa tồn tại và khởi tạo tài khoản admin mặc định."""
    import core.models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    _ensure_employee_columns()
    from core.auth import ensure_default_admin
    with db_session() as db:
        ensure_default_admin(db)
