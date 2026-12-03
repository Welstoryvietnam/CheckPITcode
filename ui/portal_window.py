"""
portal_window.py — Cửa sổ độc lập Cổng Dịch vụ công Thuế (PyQt6-WebEngine)
Có thể chạy trực tiếp hoặc được kích hoạt từ Web App (http://localhost:8001).
"""

import sys
import os

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from PyQt6.QtWidgets import QApplication, QMainWindow
from PyQt6.QtGui import QIcon
from core.database import init_db
from ui.portal_browser import PortalBrowserWidget


def main():
    init_db()
    app = QApplication(sys.argv)
    app.setApplicationName("Cổng Dịch vụ công & Nộp 05-ĐK-TH-TCT")
    app.setStyle("Fusion")

    win = QMainWindow()
    win.setWindowTitle("🏛️ Cổng Dịch vụ công Thuế & Nộp Mẫu 05-ĐK-TH-TCT — Welstory Vietnam")
    win.resize(1280, 820)

    icon_path = os.path.join(ROOT_DIR, "assets", "app.ico")
    if os.path.exists(icon_path):
        win.setWindowIcon(QIcon(icon_path))

    browser = PortalBrowserWidget(win)
    browser.ensure_loaded()
    win.setCentralWidget(browser)
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
