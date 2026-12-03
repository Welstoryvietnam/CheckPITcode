"""
main.py — Entry point Hệ thống Quản lý & Tra cứu MST TNCN v3.0 (Desktop App).
"""

import sys
import os
import ctypes

# Đảm bảo import đúng module khi chạy trực tiếp
sys.path.insert(0, os.path.dirname(__file__))

from PyQt6.QtWidgets import QApplication, QDialog
from PyQt6.QtGui import QIcon
from core.database import init_db
from ui.login_dialog import LoginDialog
from ui.main_window import MainWindow, _resource_path


def main():
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("welstory.mstsystem.v3")
        except Exception:
            pass

    init_db()

    app = QApplication(sys.argv)
    app.setApplicationName("Hệ thống Quản lý & Tra cứu MST TNCN v3.0, phát triển thang88.tran")
    app.setOrganizationName("thang88.tran")
    app.setStyle("Fusion")

    icon_path = _resource_path(os.path.join("assets", "app.ico"))
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))

    login = LoginDialog()
    if login.exec() != QDialog.DialogCode.Accepted or not login.user_info:
        sys.exit(0)

    window = MainWindow(user_info=login.user_info)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
