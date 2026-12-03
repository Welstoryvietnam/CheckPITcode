"""
main_window.py — Cửa sổ chính của ứng dụng tra cứu MST TNCN hàng loạt.
Phiên bản 2.0: Tích hợp OCR tự động giải CAPTCHA.
"""

import os
import sys
import io
import csv
from datetime import datetime

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QTableWidget, QTableWidgetItem,
    QFileDialog, QProgressBar, QMessageBox, QComboBox,
    QDoubleSpinBox, QGroupBox, QSplitter,
    QTextEdit, QHeaderView, QAbstractItemView, QLineEdit,
    QDialog, QDialogButtonBox, QFrame, QCheckBox, QSlider,
    QStatusBar, QMenu, QTabWidget,
)
from PyQt6.QtCore import Qt, QSize, pyqtSlot
from PyQt6.QtGui import QFont, QColor, QPixmap, QIcon, QKeySequence, QShortcut

from core.worker   import LookupWorker
from core.exporter import export_to_excel, export_to_csv
from core.ocr      import is_ocr_available
from ui.portal_browser import PortalBrowserWidget
from ui.db_tabs import EmployeesTab, HistoryTab, RegistrationQueueTab
import openpyxl


# ─────────────────────────────────────────────────────────────
# CAPTCHA Dialog (nâng cấp với gợi ý OCR)
# ─────────────────────────────────────────────────────────────

class CaptchaDialog(QDialog):
    """Dialog hiển thị ảnh CAPTCHA — có gợi ý OCR, người dùng xác nhận/sửa."""

    def __init__(self, captcha_image, item_info: str,
                 ocr_hint: str = "", ocr_confidence: float = 0.0,
                 parent=None):
        super().__init__(parent)
        self.setWindowTitle("Xác nhận mã CAPTCHA")
        self.setModal(True)
        self.setMinimumWidth(420)
        self._skipped = False

        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(16, 16, 16, 16)

        # Thông tin item
        info_lbl = QLabel(f"<b>Đang tra cứu:</b>  <code>{item_info}</code>")
        info_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(info_lbl)

        # OCR badge
        if ocr_hint:
            pct = int(ocr_confidence * 100)
            color = "#2E7D32" if ocr_confidence >= 0.5 else "#E65100"
            badge = QLabel(
                f'<span style="background:{color};color:white;padding:2px 8px;'
                f'border-radius:4px;font-size:9pt;">🤖 OCR gợi ý: '
                f'<b>{ocr_hint}</b> ({pct}%)</span>'
            )
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(badge)

        # Ảnh CAPTCHA
        self.captcha_lbl = QLabel()
        self.captcha_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.captcha_lbl.setStyleSheet(
            "border: 2px solid #1565C0; border-radius: 6px;"
            " padding: 10px; background: white;"
        )
        self.captcha_lbl.setMinimumHeight(70)
        if captcha_image:
            self._set_image(captcha_image)
        else:
            self.captcha_lbl.setText("(Không có ảnh CAPTCHA)")
        layout.addWidget(self.captcha_lbl)

        # Input
        hint_lbl = QLabel("Nhập mã trong ảnh (không phân biệt HOA/thường):")
        layout.addWidget(hint_lbl)

        self.captcha_input = QLineEdit()
        self.captcha_input.setFont(QFont("Consolas", 18, QFont.Weight.Bold))
        self.captcha_input.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.captcha_input.setMaxLength(10)
        self.captcha_input.setText(ocr_hint)          # Điền sẵn gợi ý OCR
        self.captcha_input.selectAll()
        self.captcha_input.returnPressed.connect(self.accept)
        layout.addWidget(self.captcha_input)

        # Buttons
        btn_layout = QHBoxLayout()
        self.btn_ok = QPushButton("✅  Xác nhận")
        self.btn_ok.setObjectName("btn_primary")
        self.btn_ok.clicked.connect(self.accept)
        btn_layout.addWidget(self.btn_ok)

        self.btn_skip = QPushButton("⏭  Bỏ qua mã này")
        self.btn_skip.clicked.connect(self._on_skip)
        btn_layout.addWidget(self.btn_skip)

        layout.addLayout(btn_layout)
        self.captcha_input.setFocus()

    def _set_image(self, pil_image):
        buf = io.BytesIO()
        pil_image.save(buf, format="PNG")
        buf.seek(0)
        pixmap = QPixmap()
        pixmap.loadFromData(buf.read())
        scaled = pixmap.scaled(
            max(pixmap.width() * 3, 300),
            max(pixmap.height() * 3, 80),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.captcha_lbl.setPixmap(scaled)

    def _on_skip(self):
        self._skipped = True
        self.reject()

    def get_text(self) -> str:
        return self.captcha_input.text().strip().lower()

    def was_skipped(self) -> bool:
        return self._skipped


# ─────────────────────────────────────────────────────────────
# Manual Input Dialog
# ─────────────────────────────────────────────────────────────

class ManualInputDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Nhập thủ công")
        self.setMinimumSize(420, 360)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(
            "Nhập mỗi số CMND/CCCD hoặc MST trên một dòng:"
        ))
        self.text_edit = QTextEdit()
        self.text_edit.setPlaceholderText(
            "012345678901\n034567890123\n..."
        )
        self.text_edit.setFont(QFont("Consolas", 11))
        layout.addWidget(self.text_edit)

        btn_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok |
            QDialogButtonBox.StandardButton.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

    def get_values(self) -> list[str]:
        return [v.strip() for v in self.text_edit.toPlainText().splitlines() if v.strip()]


# ─────────────────────────────────────────────────────────────
# Main Window
# ─────────────────────────────────────────────────────────────

class MainWindow(QMainWindow):
    COLUMNS = [
        "STT", "CMND/CCCD / MST đầu vào",
        "Mã số thuế", "Họ tên",
        "Cơ quan thuế", "Số CMND (KQ)",
        "Ngày cập nhật gần nhất", "Trạng thái hoạt động",
        "Kết quả tra cứu", "Ghi chú",
    ]

    def __init__(self, user_info: dict | None = None):
        super().__init__()
        self._user_info = user_info or {"username": "desktop_user", "full_name": "Desktop", "role": "admin"}
        self.setWindowTitle("🔍 Hệ thống Quản lý & Tra cứu MST TNCN v3.0, phát triển thang88.tran")
        self.setMinimumSize(1140, 720)
        self.resize(1320, 800)

        self._items:   list[dict] = []
        self._results: list[dict] = []
        self._worker:  LookupWorker | None = None
        self._running  = False
        self._ocr_ok   = is_ocr_available()

        icon_path = _resource_path(os.path.join("assets", "app.ico"))
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        self._build_ui()
        self._apply_style()
        self._update_ocr_status()

    # ── UI Build ──────────────────────────────────────────────

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(6)

        # ── Header Banner (Logo Welstory Vietnam + Title) ──
        header_frame = QFrame()
        header_frame.setObjectName("header_banner")
        header_lay = QHBoxLayout(header_frame)
        header_lay.setContentsMargins(14, 8, 14, 8)
        header_lay.setSpacing(16)

        logo_lbl = QLabel()
        logo_path = _resource_path(os.path.join("assets", "logo_banner.png"))
        if os.path.exists(logo_path):
            pix = QPixmap(logo_path)
            logo_lbl.setPixmap(
                pix.scaledToHeight(48, Qt.TransformationMode.SmoothTransformation)
            )
        header_lay.addWidget(logo_lbl)

        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        lbl_main_title = QLabel("HỆ THỐNG QUẢN LÝ & TRA CỨU MÃ SỐ THUẾ TNCN  v3.0")
        lbl_main_title.setStyleSheet("font-size: 13pt; font-weight: bold; color: #1565C0;")
        lbl_sub_title = QLabel("Kết nối Cổng thông tin Tổng cục Thuế  •  Phát triển: thang88.tran")
        lbl_sub_title.setStyleSheet("font-size: 9.5pt; color: #616161;")
        title_box.addWidget(lbl_main_title)
        title_box.addWidget(lbl_sub_title)
        header_lay.addLayout(title_box)
        header_lay.addStretch()

        user_lbl = QLabel(f"👤 {self._user_info.get('username', 'admin')} ({self._user_info.get('role', 'admin')})")
        user_lbl.setStyleSheet("background:#E3F2FD; color:#1565C0; padding:4px 10px; border-radius:12px; font-weight:bold;")
        header_lay.addWidget(user_lbl)

        btn_stats = QPushButton("📊 Thống kê DB")
        btn_stats.clicked.connect(self._show_db_stats)
        header_lay.addWidget(btn_stats)

        root.addWidget(header_frame)

        # ── Tab Container: Tra cứu + Cổng Dịch vụ công nhúng ──
        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)

        lookup_tab = QWidget()
        lookup_lay = QVBoxLayout(lookup_tab)
        lookup_lay.setContentsMargins(6, 6, 6, 6)
        lookup_lay.setSpacing(6)

        # ── Config group ──
        cfg = QGroupBox("⚙️  Cấu hình tra cứu")
        cfg_lay = QHBoxLayout(cfg)
        cfg_lay.setSpacing(12)

        cfg_lay.addWidget(QLabel("Chế độ:"))
        self.mode_combo = QComboBox()
        self.mode_combo.addItems([
            "🔄 Tự động cả 2 cổng (mstdn.jsp + mstcn.jsp)",
            "Thông tin NNT TNCN (mstcn.jsp - Cá nhân)",
            "Thông tin NNT (mstdn.jsp - Chung / HKD / DN)",
        ])
        cfg_lay.addWidget(self.mode_combo)

        cfg_lay.addWidget(_vline())

        # OCR toggle
        self.chk_ocr = QCheckBox("🤖 Tự động giải CAPTCHA (OCR)")
        self.chk_ocr.setChecked(self._ocr_ok)
        self.chk_ocr.setEnabled(self._ocr_ok)
        self.chk_ocr.setToolTip(
            "Dùng AI nhận dạng ảnh CAPTCHA tự động\n"
            "Người dùng chỉ cần xác nhận khi OCR không chắc chắn"
            if self._ocr_ok else
            "ddddocr chưa được cài đặt.\nChạy: pip install ddddocr"
        )
        cfg_lay.addWidget(self.chk_ocr)

        # Ngưỡng confidence
        cfg_lay.addWidget(QLabel("Ngưỡng tự động:"))
        self.ocr_threshold = QDoubleSpinBox()
        self.ocr_threshold.setRange(0.1, 1.0)
        self.ocr_threshold.setSingleStep(0.05)
        self.ocr_threshold.setValue(0.50)
        self.ocr_threshold.setSuffix("%")
        self.ocr_threshold.setDecimals(0)
        self.ocr_threshold.setSpecialValueText("0%")
        # Hiển thị như phần trăm
        self.ocr_threshold.setRange(10, 100)
        self.ocr_threshold.setValue(50)
        self.ocr_threshold.setSuffix("%")
        self.ocr_threshold.setToolTip(
            "OCR confidence ≥ ngưỡng này → tự động submit\n"
            "OCR confidence < ngưỡng → hỏi người dùng xác nhận"
        )
        cfg_lay.addWidget(self.ocr_threshold)

        cfg_lay.addWidget(_vline())

        cfg_lay.addWidget(QLabel("Delay (giây):"))
        self.delay_min = QDoubleSpinBox()
        self.delay_min.setRange(0.5, 30.0)
        self.delay_min.setValue(1.5)
        self.delay_min.setSingleStep(0.5)
        cfg_lay.addWidget(self.delay_min)
        cfg_lay.addWidget(QLabel("–"))
        self.delay_max = QDoubleSpinBox()
        self.delay_max.setRange(0.5, 60.0)
        self.delay_max.setValue(3.5)
        self.delay_max.setSingleStep(0.5)
        cfg_lay.addWidget(self.delay_max)

        cfg_lay.addStretch()
        lookup_lay.addWidget(cfg)

        # ── Import group ──
        imp = QGroupBox("📂  Nhập dữ liệu")
        imp_lay = QHBoxLayout(imp)

        self.btn_import = QPushButton("📂  Nhập từ Excel / CSV")
        self.btn_import.clicked.connect(self._on_import_file)
        imp_lay.addWidget(self.btn_import)

        self.btn_manual = QPushButton("✏️  Nhập thủ công")
        self.btn_manual.clicked.connect(self._on_add_manual)
        imp_lay.addWidget(self.btn_manual)

        self.btn_clear = QPushButton("🗑️  Xóa dòng đã chọn")
        self.btn_clear.setToolTip("Chọn một hoặc nhiều dòng trong bảng rồi bấm nút này (hoặc phím Delete) để xóa")
        self.btn_clear.clicked.connect(self._on_delete_selected)
        imp_lay.addWidget(self.btn_clear)

        imp_lay.addStretch()
        self.lbl_count = QLabel("0 mã")
        self.lbl_count.setStyleSheet("font-weight:bold; color:#1565C0; font-size:11pt;")
        imp_lay.addWidget(self.lbl_count)

        lookup_lay.addWidget(imp)

        # ── Splitter: table + log ──
        splitter = QSplitter(Qt.Orientation.Vertical)

        self.table = QTableWidget()
        self.table.setColumnCount(len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels(self.COLUMNS)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._on_table_context_menu)
        self._del_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Delete), self.table)
        self._del_shortcut.activated.connect(self._on_delete_selected)
        self._set_col_widths()
        splitter.addWidget(self.table)

        log_box = QGroupBox("📋  Nhật ký hoạt động")
        log_lay = QVBoxLayout(log_box)
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setFont(QFont("Consolas", 9))
        self.log_text.setMaximumHeight(120)
        log_lay.addWidget(self.log_text)
        splitter.addWidget(log_box)

        splitter.setStretchFactor(0, 4)
        splitter.setStretchFactor(1, 1)
        lookup_lay.addWidget(splitter, 1)

        # ── Progress ──
        self.progress = QProgressBar()
        self.progress.setFormat("Sẵn sàng  %p%")
        self.progress.setValue(0)
        self.progress.setTextVisible(True)
        self.progress.setFixedHeight(22)
        lookup_lay.addWidget(self.progress)

        # ── Action buttons ──
        act = QHBoxLayout()

        self.btn_start = QPushButton("▶  Bắt đầu tra cứu")
        self.btn_start.setObjectName("btn_primary")
        self.btn_start.setMinimumHeight(36)
        self.btn_start.clicked.connect(self._on_start)
        act.addWidget(self.btn_start)

        self.btn_pause = QPushButton("⏸  Tạm dừng")
        self.btn_pause.clicked.connect(self._on_pause)
        self.btn_pause.setEnabled(False)
        act.addWidget(self.btn_pause)

        self.btn_stop = QPushButton("⏹  Dừng")
        self.btn_stop.clicked.connect(self._on_stop)
        self.btn_stop.setEnabled(False)
        act.addWidget(self.btn_stop)

        act.addStretch()

        self.btn_export_xl = QPushButton("📊  Xuất Excel")
        self.btn_export_xl.clicked.connect(lambda: self._on_export("excel"))
        self.btn_export_xl.setEnabled(False)
        act.addWidget(self.btn_export_xl)

        self.btn_export_csv = QPushButton("📄  Xuất CSV")
        self.btn_export_csv.clicked.connect(lambda: self._on_export("csv"))
        self.btn_export_csv.setEnabled(False)
        act.addWidget(self.btn_export_csv)

        self.btn_to_reg = QPushButton("📝  Chuyển sang Chờ ĐK MST")
        self.btn_to_reg.setStyleSheet("background:#E65100; color:white; font-weight:bold;")
        self.btn_to_reg.setToolTip("Chuyển các dòng đang chọn (hoặc các dòng Không tìm thấy) sang tab Chờ đăng ký MST mới (05-ĐK)")
        self.btn_to_reg.clicked.connect(self._on_send_to_registration)
        act.addWidget(self.btn_to_reg)

        lookup_lay.addLayout(act)

        self.tabs.addTab(lookup_tab, "🔍  Tra cứu MST hàng loạt")
        self.employees_tab = EmployeesTab(self)
        self.employees_tab.send_to_lookup.connect(self._on_employees_to_lookup)
        self.tabs.addTab(self.employees_tab, "👥  Nhân sự (Database)")
        self.reg_queue_tab = RegistrationQueueTab(self)
        self.reg_queue_tab.send_to_lookup.connect(self._on_employees_to_lookup)
        self.reg_queue_tab.go_to_portal.connect(lambda: self.tabs.setCurrentWidget(self.portal_tab))
        self.tabs.addTab(self.reg_queue_tab, "📝  Chờ đăng ký MST (05-ĐK)")
        self.history_tab = HistoryTab(self)
        self.tabs.addTab(self.history_tab, "📜  Lịch sử tra cứu")
        self.portal_tab = PortalBrowserWidget(self)
        self.tabs.addTab(self.portal_tab, "🏛️  Cổng Dịch vụ công & Nộp 05-ĐK")
        self.tabs.currentChanged.connect(self._on_tab_changed)

    def _on_tab_changed(self, index: int):
        w = self.tabs.widget(index)
        if w is self.employees_tab:
            self.employees_tab.refresh()
        elif w is self.reg_queue_tab:
            self.reg_queue_tab.refresh()
        elif w is self.history_tab:
            self.history_tab.refresh()
        elif w is self.portal_tab:
            self.portal_tab.ensure_loaded()

    def _on_send_to_registration(self):
        if not self._results:
            QMessageBox.information(self, "Trống", "Chưa có dữ liệu kết quả để chuyển!")
            return
        selected_rows = sorted({index.row() for index in self.table.selectionModel().selectedRows()})
        if selected_rows:
            targets = [self._results[r] for r in selected_rows if r < len(self._results)]
        else:
            targets = [r for r in self._results if "không tìm thấy" in str(r.get("result_status", "")).lower()]
        if not targets:
            QMessageBox.information(
                self, "Chưa chọn dòng",
                "Không tìm thấy dòng 'Không tìm thấy' nào!\n"
                "(Mẹo: Bạn có thể nhấp chọn trực tiếp các dòng muốn chuyển trong bảng rồi bấm lại nút này)."
            )
            return

        from core.database import db_session
        from core.models import Employee
        added = 0
        with db_session() as db:
            for r in targets:
                cccd = str(r.get("input_value", "")).strip()
                if not cccd:
                    continue
                emp = db.query(Employee).filter(Employee.cccd == cccd).first()
                if not emp:
                    emp = Employee(
                        cccd=cccd,
                        full_name=r.get("name", ""),
                        tax_status="Chưa có MST",
                        reg_status="Chờ đăng ký",
                    )
                    db.add(emp)
                    added += 1
                else:
                    emp.reg_status = "Chờ đăng ký"
                    if not emp.tax_status or emp.tax_status == "Chưa kiểm tra":
                        emp.tax_status = "Chưa có MST"
                    added += 1

        self.tabs.setCurrentWidget(self.reg_queue_tab)
        self.reg_queue_tab.refresh()
        self._log(f"📝 Đã chuyển {added} nhân sự sang tab Chờ đăng ký MST (05-ĐK)")

    def _on_employees_to_lookup(self, values: list[str]):
        if values:
            self._add_items(values)
            self.tabs.setCurrentIndex(0)
            self._log(f"🔄 Đã nạp {len(values)} nhân sự từ Database sang hàng chờ tra cứu")

    def _set_col_widths(self):
        for i, w in enumerate([45, 160, 120, 230, 210, 145, 148, 210, 120, 160]):
            self.table.setColumnWidth(i, w)

    # ── Style ─────────────────────────────────────────────────

    def _apply_style(self):
        self.setStyleSheet("""
            QMainWindow, QWidget {
                font-family: "Segoe UI", Arial, sans-serif;
                font-size: 10pt;
            }
            QFrame#header_banner {
                background: #FFFFFF;
                border: 1px solid #E0E0E0;
                border-left: 5px solid #E65100;
                border-radius: 6px;
            }
            QGroupBox {
                font-weight: bold;
                border: 1px solid #BDBDBD;
                border-radius: 6px;
                margin-top: 8px;
                padding: 6px 6px 6px 6px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px; top: -5px;
            }
            QPushButton {
                padding: 5px 13px;
                border-radius: 5px;
                border: 1px solid #9E9E9E;
                background: #F5F5F5;
            }
            QPushButton:hover   { background: #E3F2FD; border-color: #1565C0; }
            QPushButton:pressed { background: #BBDEFB; }
            QPushButton:disabled{ color: #9E9E9E; background: #EEEEEE; }
            QPushButton#btn_primary {
                background: #1565C0; color: white;
                font-weight: bold; border-color: #0D47A1;
                font-size: 11pt;
            }
            QPushButton#btn_primary:hover   { background: #1976D2; }
            QPushButton#btn_primary:disabled{ background: #90CAF9; border-color: #90CAF9; }
            QTableWidget { border: 1px solid #E0E0E0; gridline-color: #E0E0E0; }
            QTableWidget::item:selected { background: #BBDEFB; color: black; }
            QHeaderView::section {
                background: #1565C0; color: white;
                font-weight: bold; padding: 5px; border: none;
            }
            QProgressBar {
                border: 1px solid #BDBDBD; border-radius: 4px; text-align: center;
            }
            QProgressBar::chunk { background: #1976D2; border-radius: 3px; }
            QTextEdit { border: 1px solid #E0E0E0; background: #FAFAFA; }
            QCheckBox { spacing: 6px; }
        """)

    def _show_db_stats(self):
        try:
            from core.database import db_session
            from core.services import get_dashboard_stats
            with db_session() as db:
                s = get_dashboard_stats(db)
            QMessageBox.information(
                self,
                "📊 Thống kê Hệ thống (Database)",
                f"Tổng nhân sự theo dõi: {s['total_employees']}\n"
                f"• MST đang hoạt động: {s['active_count']}\n"
                f"• MST đã đóng / Ngừng hoạt động: {s['inactive_count']}\n"
                f"• Chưa kiểm tra: {s['pending_count']}\n"
                f"• Tổng lượt tra cứu đã lưu: {s['total_lookups']}\n"
                f"• Cảnh báo biến động chưa đọc: {s['unread_alerts']}",
            )
        except Exception as e:
            QMessageBox.warning(self, "Lỗi DB", str(e))

    def _update_ocr_status(self):
        if self._ocr_ok:
            msg = "✅ OCR tự động: Sẵn sàng (ddddocr)"
        else:
            msg = "⚠️ OCR tự động: Không khả dụng (pip install ddddocr)"
        self.statusBar().showMessage(msg)

    # ── Import ────────────────────────────────────────────────

    def _on_import_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Chọn file dữ liệu",
            filter="Excel/CSV (*.xlsx *.xls *.csv);;Tất cả (*)",
        )
        if not path:
            return
        try:
            values = _read_file(path)
            if not values:
                QMessageBox.warning(self, "File trống", "Không tìm thấy dữ liệu trong file!")
                return
            self._add_items(values)
            self._log(f"📂 Nhập {len(values)} mã từ: {os.path.basename(path)}")
        except Exception as e:
            QMessageBox.critical(self, "Lỗi đọc file", str(e))

    def _on_add_manual(self):
        dlg = ManualInputDialog(self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            values = dlg.get_values()
            if values:
                self._add_items(values)
                self._log(f"✏️ Nhập thủ công {len(values)} mã")

    def _add_items(self, values: list[str]):
        mode_idx  = self.mode_combo.currentIndex()
        item_type = "both" if mode_idx == 0 else ("cccd" if mode_idx == 1 else "mst")
        start_idx = len(self._items)

        for i, v in enumerate(values):
            idx = start_idx + i
            self._items.append({"index": idx, "type": item_type, "value": v})
            self._results.append({
                "stt": idx + 1,
                "input_value": v,
                "result_status": "Chờ",
                "note": "",
            })
            self._append_table_row(idx, v)

        self._update_count()
        self.progress.setMaximum(len(self._items))

    def _append_table_row(self, idx: int, value: str):
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.table.setItem(row, 0, _cell(str(idx + 1), center=True))
        self.table.setItem(row, 1, _cell(value))
        for col in range(2, 8):
            self.table.setItem(row, col, _cell(""))
        self.table.setItem(row, 8, _cell("⏳ Chờ", center=True, color="#757575"))
        self.table.setItem(row, 9, _cell(""))

    def _on_delete_selected(self):
        if self._running:
            QMessageBox.warning(self, "Cảnh báo", "Không thể xóa dòng khi đang tra cứu!")
            return

        selected_rows = sorted(
            {index.row() for index in self.table.selectionModel().selectedRows()},
            reverse=True,
        )
        if not selected_rows:
            QMessageBox.information(
                self, "Chưa chọn dòng",
                "Vui lòng nhấp chọn ít nhất một dòng trong bảng để xóa!\n"
                "(Mẹo: Giữ phím Ctrl hoặc Shift để chọn nhiều dòng, hoặc bấm phím Delete)."
            )
            return

        removed_vals = []
        for row in selected_rows:
            if 0 <= row < len(self._items):
                removed_vals.append(self._items[row]["value"])
                self._items.pop(row)
                self._results.pop(row)
                self.table.removeRow(row)

        # Đánh lại số thứ tự (STT) và index cho các dòng còn lại
        for new_idx, (item, res) in enumerate(zip(self._items, self._results)):
            item["index"] = new_idx
            res["stt"] = new_idx + 1
            self.table.setItem(new_idx, 0, _cell(str(new_idx + 1), center=True))

        self._update_count()
        self.progress.setMaximum(max(len(self._items), 1))
        if not self._items:
            self.progress.setValue(0)
            self.progress.setFormat("Sẵn sàng  %p%")
            self.btn_export_xl.setEnabled(False)
            self.btn_export_csv.setEnabled(False)

        if len(removed_vals) == 1:
            self._log(f"🗑️ Đã xóa dòng: {removed_vals[0]}")
        else:
            self._log(f"🗑️ Đã xóa {len(removed_vals)} dòng đã chọn")

    def _on_table_context_menu(self, pos):
        if self._running or self.table.rowCount() == 0:
            return
        menu = QMenu(self)
        act_del = menu.addAction("🗑️  Xóa dòng đã chọn (Delete)")
        action = menu.exec(self.table.viewport().mapToGlobal(pos))
        if action == act_del:
            self._on_delete_selected()

    def _update_count(self):
        n = len(self._items)
        self.lbl_count.setText(f"{n} mã")

    # ── Worker / Tra cứu ──────────────────────────────────────

    def _on_start(self):
        if not self._items:
            QMessageBox.warning(self, "Chưa có dữ liệu",
                                "Vui lòng nhập danh sách CMND/CCCD hoặc MST trước!")
            return
        if self._running:
            return

        pending = [
            item for item, res in zip(self._items, self._results)
            if res.get("result_status") not in ("Thành công",)
        ]
        if not pending:
            QMessageBox.information(self, "Hoàn tất",
                                    "Tất cả mã đã được tra cứu thành công!")
            return

        self._running = True
        self._set_buttons_running(True)
        self.progress.setMaximum(len(pending))
        self.progress.setValue(0)
        self.progress.setFormat(f"Đang tra cứu... 0/{len(pending)}  %p%")
        self._log(f"🚀 Bắt đầu tra cứu {len(pending)} mã"
                  f"  [OCR: {'BẬT' if self.chk_ocr.isChecked() else 'TẮT'}]")

        threshold = self.ocr_threshold.value() / 100.0

        self._worker = LookupWorker(
            pending,
            auto_ocr=self.chk_ocr.isChecked(),
            ocr_threshold=threshold,
            delay_min=self.delay_min.value(),
            delay_max=self.delay_max.value(),
        )
        self._worker.result.connect(self._on_result)
        self._worker.error.connect(self._on_error)
        self._worker.need_captcha.connect(self._on_need_captcha)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished_all.connect(self._on_finished)
        self._worker.log_message.connect(self._log)
        self._worker.start()

    def _on_pause(self):
        if not self._worker:
            return
        if self._worker._paused:
            self._worker.resume()
            self.btn_pause.setText("⏸  Tạm dừng")
            self._log("▶️ Tiếp tục tra cứu")
        else:
            self._worker.pause()
            self.btn_pause.setText("▶  Tiếp tục")
            self._log("⏸ Đã tạm dừng")

    def _on_stop(self):
        if self._worker:
            self._worker.stop()
            self._log("⏹ Đang dừng… (hoàn tất mã hiện tại rồi dừng)")

    @pyqtSlot(int, str, float)
    def _on_need_captcha(self, idx: int, ocr_hint: str, ocr_confidence: float):
        """Worker yêu cầu xác nhận CAPTCHA — hiển thị dialog."""
        item = next((it for it in self._items if it["index"] == idx), None)
        item_info = item["value"] if item else f"#{idx+1}"

        captcha_img = self._worker.get_captcha_image() if self._worker else None

        dlg = CaptchaDialog(
            captcha_img, item_info,
            ocr_hint=ocr_hint,
            ocr_confidence=ocr_confidence,
            parent=self,
        )

        if dlg.exec() == QDialog.DialogCode.Accepted:
            text = dlg.get_text()
            if self._worker:
                self._worker.provide_captcha(text, skipped=False)
        else:
            if self._worker:
                self._worker.provide_captcha("", skipped=dlg.was_skipped())

    @pyqtSlot(int, dict)
    def _on_result(self, idx: int, data: dict):
        row = self._find_row(idx)
        if row < 0:
            return
        self._results[idx].update(data)
        self._results[idx]["result_status"] = "Thành công"

        updated_dt = data.get("last_updated") or data.get("issue_date", "")
        self._results[idx]["last_updated"] = updated_dt
        self._results[idx]["issue_date"] = updated_dt

        self.table.setItem(row, 2, _cell(data.get("mst", "")))
        self.table.setItem(row, 3, _cell(data.get("name", "")))
        self.table.setItem(row, 4, _cell(data.get("tax_authority", "")))
        self.table.setItem(row, 5, _cell(data.get("cccd", "")))
        self.table.setItem(row, 6, _cell(updated_dt, center=True))
        self.table.setItem(row, 7, _cell(data.get("status", "")))
        self.table.setItem(row, 8, _cell("✅ Thành công", center=True, color="#2E7D32"))
        self.table.scrollToItem(self.table.item(row, 0))

        try:
            from core.database import db_session
            from core.services import record_lookup_result
            with db_session() as db:
                sync_res = record_lookup_result(
                    db,
                    input_value=self._items[idx]["value"],
                    data=data,
                    result_status="Thành công",
                    checked_by=self._user_info.get("username", "desktop"),
                    sync_employee=True,
                )
                if sync_res.get("is_status_changed"):
                    self._log(
                        f"🔔 CẢNH BÁO BIẾN ĐỘNG [{self._items[idx]['value']}]: "
                        f"'{sync_res.get('previous_status')}' → '{data.get('status', '')}'"
                    )
        except Exception as db_err:
            self._log(f"⚠️ Lỗi lưu DB: {db_err}")

        log_dt = f" | Ngày cập nhật: {updated_dt}" if updated_dt else ""
        self._log(
            f"✅ [{self._items[idx]['value']}] → MST: {data.get('mst','')} "
            f"| {data.get('name','')}{log_dt}"
        )

    @pyqtSlot(int, str)
    def _on_error(self, idx: int, error_code: str):
        row = self._find_row(idx)
        if row < 0:
            return

        labels = {
            "CAPTCHA_WRONG":   ("⚠️ Sai CAPTCHA",         "#E65100"),
            "NOT_FOUND":       ("❌ Không tìm thấy",        "#C62828"),
            "NO_TABLE":        ("❌ Lỗi phân tích HTML",    "#C62828"),
            "CAPTCHA_TIMEOUT": ("⏰ Hết thời gian CAPTCHA", "#6A1B9A"),
            "USER_SKIPPED":    ("⏭ Bỏ qua",                "#757575"),
        }
        if error_code in labels:
            text, color = labels[error_code]
        elif error_code.startswith("CONNECTION:"):
            text, color = "🔌 Lỗi kết nối", "#C62828"
        else:
            text, color = f"❓ {error_code}", "#757575"

        self._results[idx]["result_status"] = text
        self._results[idx]["note"] = error_code
        self.table.setItem(row, 8, _cell(text, center=True, color=color))

        if error_code == "NOT_FOUND":
            # Chỉ tài khoản admin mới tự động chuyển người chưa có MST sang Chờ đăng ký
            is_admin = (self._user_info.get("role") == "admin")
            try:
                from core.database import db_session
                from core.services import record_lookup_result
                with db_session() as db:
                    record_lookup_result(
                        db,
                        input_value=self._items[idx]["value"],
                        data=None,
                        result_status="Không tìm thấy",
                        note="NOT_FOUND",
                        checked_by=self._user_info.get("username", "desktop"),
                        sync_employee=is_admin,
                    )
            except Exception:
                pass

        icon = "⚠️" if "CAPTCHA" in error_code else ("⏭" if "SKIP" in error_code else "❌")
        self._log(f"{icon} [{self._items[idx]['value']}] — {error_code}")

    @pyqtSlot(int, int)
    def _on_progress(self, done: int, total: int):
        self.progress.setValue(done)
        self.progress.setFormat(f"Đang tra cứu... {done}/{total}  %p%")
        self.statusBar().showMessage(f"Đang xử lý: {done}/{total} mã")

    @pyqtSlot()
    def _on_finished(self):
        self._running = False
        self._set_buttons_running(False)
        ok    = sum(1 for r in self._results if r.get("result_status") == "Thành công")
        total = len(self._results)
        self.progress.setValue(self.progress.maximum())
        self.progress.setFormat(f"Hoàn tất: {ok}/{total} thành công  ✓")
        self.statusBar().showMessage(
            f"Hoàn tất: {ok}/{total} thành công  |  "
            f"OCR: {'BẬT' if self.chk_ocr.isChecked() else 'TẮT'}"
        )
        self.btn_export_xl.setEnabled(True)
        self.btn_export_csv.setEnabled(True)
        self._log(f"🏁 Hoàn tất: {ok}/{total} thành công, {total-ok} thất bại")

        QMessageBox.information(
            self, "Hoàn tất tra cứu",
            f"Đã xử lý {total} mã:\n\n"
            f"  ✅  Thành công:  {ok}\n"
            f"  ❌  Thất bại:    {total - ok}\n\n"
            "Bạn có thể xuất kết quả bên dưới."
        )

    def _find_row(self, idx: int) -> int:
        for r in range(self.table.rowCount()):
            item = self.table.item(r, 0)
            if item and item.text() == str(idx + 1):
                return r
        return -1

    def _set_buttons_running(self, running: bool):
        self.btn_start.setEnabled(not running)
        self.btn_pause.setEnabled(running)
        self.btn_stop.setEnabled(running)
        self.btn_import.setEnabled(not running)
        self.btn_manual.setEnabled(not running)
        self.btn_clear.setEnabled(not running)
        self.mode_combo.setEnabled(not running)
        self.chk_ocr.setEnabled(not running and self._ocr_ok)

    # ── Export ────────────────────────────────────────────────

    def _on_export(self, fmt: str):
        if not self._results:
            QMessageBox.warning(self, "Chưa có dữ liệu", "Không có dữ liệu để xuất!")
            return
        if fmt == "excel":
            path, _ = QFileDialog.getSaveFileName(
                self, "Lưu file Excel", filter="Excel (*.xlsx)"
            )
            if not path:
                return
            if not path.endswith(".xlsx"):
                path += ".xlsx"
            try:
                export_to_excel(self._results, path)
                self._log(f"📊 Xuất Excel: {os.path.basename(path)}")
                QMessageBox.information(self, "Xuất thành công", f"Đã lưu:\n{path}")
            except Exception as e:
                QMessageBox.critical(self, "Lỗi", str(e))
        else:
            path, _ = QFileDialog.getSaveFileName(
                self, "Lưu file CSV", filter="CSV (*.csv)"
            )
            if not path:
                return
            if not path.endswith(".csv"):
                path += ".csv"
            try:
                export_to_csv(self._results, path)
                self._log(f"📄 Xuất CSV: {os.path.basename(path)}")
                QMessageBox.information(self, "Xuất thành công", f"Đã lưu:\n{path}")
            except Exception as e:
                QMessageBox.critical(self, "Lỗi", str(e))

    # ── Log ───────────────────────────────────────────────────

    @pyqtSlot(str)
    def _log(self, msg: str):
        ts = datetime.now().strftime("%H:%M:%S")
        self.log_text.append(f"[{ts}] {msg}")
        sb = self.log_text.verticalScrollBar()
        sb.setValue(sb.maximum())

    # ── Cleanup ───────────────────────────────────────────────

    def closeEvent(self, event):
        if self._running and self._worker:
            reply = QMessageBox.question(
                self, "Xác nhận thoát",
                "Đang có tác vụ tra cứu đang chạy.\nBạn có chắc muốn thoát không?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.No:
                event.ignore()
                return
            self._worker.stop()
            self._worker.wait(2000)
        event.accept()


# ── Helpers ───────────────────────────────────────────────────

def _resource_path(relative_path: str) -> str:
    """Lấy đường dẫn tài nguyên cho cả môi trường dev và PyInstaller (.exe)."""
    base_path = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base_path, relative_path)


def _cell(text: str, center: bool = False, color: str | None = None) -> QTableWidgetItem:
    item = QTableWidgetItem(text)
    if center:
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
    if color:
        item.setForeground(QColor(color))
    return item


def _vline() -> QFrame:
    line = QFrame()
    line.setFrameShape(QFrame.Shape.VLine)
    line.setFrameShadow(QFrame.Shadow.Sunken)
    return line


def _read_file(path: str) -> list[str]:
    ext = os.path.splitext(path)[1].lower()
    values = []
    skip_headers = {"cmnd", "cccd", "mst", "số cmnd", "số cccd", "mã số thuế",
                    "cmnd/cccd", "số cmnd/cccd"}
    if ext == ".csv":
        with open(path, encoding="utf-8-sig") as f:
            reader = csv.reader(f)
            for i, row in enumerate(reader):
                if row:
                    v = str(row[0]).strip()
                    if v and v.lower() not in skip_headers:
                        values.append(v)
    else:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        ws = wb.active
        for i, row in enumerate(ws.iter_rows(values_only=True)):
            if row and row[0] is not None:
                v = str(row[0]).strip()
                if i == 0 and v.lower() in skip_headers:
                    continue
                if v:
                    values.append(v)
        wb.close()
    return values
