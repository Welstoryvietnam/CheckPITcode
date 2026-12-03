"""
auth.py — Xác thực người dùng (bcrypt + JWT) và phân quyền (Admin / HR / Accountant).
"""

import os
from datetime import datetime, timedelta
from typing import Optional

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from core.database import get_db
from core.models import User

SECRET_KEY = os.environ.get("SECRET_KEY", "welstory-mst-system-v3-secret-key-change-in-prod")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = int(os.environ.get("TOKEN_EXPIRE_HOURS", "24"))

ROLE_ADMIN = "admin"
ROLE_HR = "hr"
ROLE_ACCOUNTANT = "accountant"
ROLE_RECRUITER = "recruiter"
VALID_ROLES = {ROLE_ADMIN, ROLE_HR, ROLE_ACCOUNTANT, ROLE_RECRUITER}

security = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def create_access_token(user: User) -> str:
    expire = datetime.utcnow() + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
    payload = {
        "sub": user.username,
        "role": user.role,
        "uid": user.id,
        "exp": expire,
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str) -> Optional[dict]:
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except Exception:
        return None


def authenticate_user(db: Session, username: str, password: str) -> Optional[User]:
    user = db.query(User).filter(User.username == username.strip()).first()
    if not user or not user.is_active:
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user


def ensure_default_admin(db: Session) -> None:
    """Tạo tài khoản admin và tuyendung mặc định nếu chưa tồn tại."""
    if not db.query(User).filter(User.username == "admin").first():
        default_pw = os.environ.get("DEFAULT_ADMIN_PASSWORD", "admin123")
        admin = User(
            username="admin",
            password_hash=hash_password(default_pw),
            full_name="Quản trị hệ thống",
            role=ROLE_ADMIN,
            is_active=True,
        )
        db.add(admin)
        db.flush()

    if not db.query(User).filter(User.username == "tuyendung").first():
        recruiter = User(
            username="tuyendung",
            password_hash=hash_password("tuyendung123"),
            full_name="Nhân viên Tuyển dụng",
            role=ROLE_RECRUITER,
            is_active=True,
        )
        db.add(recruiter)
        db.flush()


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db),
) -> User:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Vui lòng đăng nhập để tiếp tục",
        )
    payload = decode_token(credentials.credentials)
    if not payload or "sub" not in payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Phiên đăng nhập đã hết hạn hoặc không hợp lệ",
        )
    user = db.query(User).filter(User.username == payload["sub"]).first()
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Tài khoản không tồn tại hoặc đã bị khóa",
        )
    return user


def require_roles(*allowed_roles: str):
    """Dependency kiểm tra quyền truy cập theo vai trò."""
    def _checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Bạn không có quyền thực hiện thao tác này",
            )
        return user
    return _checker
