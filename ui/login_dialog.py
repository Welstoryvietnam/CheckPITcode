"""
login_dialog.py — Hộp thoại đăng nhập cho Desktop App v3.0.
"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QLabel, QLineEdit, QPushButton, QHBoxLayout, QMessageBox
)
from PyQt6.QtCore import Qt

from core.database import db_session
from core.auth import authenticate_user


class LoginDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Đăng nhập — Hệ thống MST TNCN v3.0")
        self.setFixedSize(360, 230)
        self.user_info: dict | None = None

        lay = QVBoxLayout(self)
        lay.setSpacing(10)

        title = QLabel("🔐 ĐĂNG NHẬP HỆ THỐNG v3.0")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("font-size: 12pt; font-weight: bold; color: #1565C0;")
        lay.addWidget(title)

        self.txt_user = QLineEdit("admin")
        self.txt_user.setPlaceholderText("Tên đăng nhập")
        lay.addWidget(QLabel("Tên đăng nhập:"))
        lay.addWidget(self.txt_user)

        self.txt_pass = QLineEdit("admin123")
        self.txt_pass.setEchoMode(QLineEdit.EchoMode.Password)
        self.txt_pass.setPlaceholderText("Mật khẩu")
        self.txt_pass.returnPressed.connect(self._on_login)
        lay.addWidget(QLabel("Mật khẩu:"))
        lay.addWidget(self.txt_pass)

        btns = QHBoxLayout()
        btn_ok = QPushButton("Đăng nhập")
        btn_ok.setStyleSheet("background:#1565C0; color:white; font-weight:bold; padding:6px 14px;")
        btn_ok.clicked.connect(self._on_login)
        btn_cancel = QPushButton("Thoát")
        btn_cancel.clicked.connect(self.reject)
        btns.addWidget(btn_ok)
        btns.addWidget(btn_cancel)
        lay.addLayout(btns)

    def _on_login(self):
        username = self.txt_user.text().strip()
        password = self.txt_pass.text()
        with db_session() as db:
            user = authenticate_user(db, username, password)
            if not user:
                QMessageBox.warning(self, "Đăng nhập thất bại", "Sai tên đăng nhập hoặc mật khẩu!")
                return
            self.user_info = {
                "id": user.id,
                "username": user.username,
                "full_name": user.full_name,
                "role": user.role,
            }
        self.accept()
