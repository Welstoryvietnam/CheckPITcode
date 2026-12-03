"""
db_tabs.py — Các tab Quản lý Nhân sự & Lịch sử tra cứu (Database) cho Desktop App v3.0.
"""

from datetime import datetime
import csv
import openpyxl
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLineEdit, QComboBox,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
    QMessageBox, QFileDialog, QDialog, QFormLayout, QInputDialog
)
from sqlalchemy import or_

from core.database import db_session
from core.models import Employee, LookupHistory
from core.registration_exporter import export_htkk_excel, export_05dk_xml


class AddEmployeeDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("➕ Thêm / Cập nhật Nhân sự")
        self.setMinimumWidth(420)
        lay = QFormLayout(self)

        self.txt_code = QLineEdit()
        self.txt_name = QLineEdit()
        self.txt_cccd = QLineEdit()
        self.txt_dept = QLineEdit()
        self.txt_dob = QLineEdit()
        self.txt_dob.setPlaceholderText("dd/mm/yyyy")
        self.cmb_gender = QComboBox()
        self.cmb_gender.addItems(["", "Nam", "Nữ"])
        self.txt_id_date = QLineEdit()
        self.txt_id_date.setPlaceholderText("dd/mm/yyyy")
        self.txt_id_place = QLineEdit()
        self.txt_addr = QLineEdit()

        lay.addRow("Mã nhân viên:", self.txt_code)
        lay.addRow("Họ và tên:", self.txt_name)
        lay.addRow("Số CCCD *:", self.txt_cccd)
        lay.addRow("Phòng ban:", self.txt_dept)
        lay.addRow("Ngày sinh:", self.txt_dob)
        lay.addRow("Giới tính:", self.cmb_gender)
        lay.addRow("Ngày cấp CCCD:", self.txt_id_date)
        lay.addRow("Nơi cấp CCCD:", self.txt_id_place)
        lay.addRow("Địa chỉ:", self.txt_addr)

        btns = QHBoxLayout()
        btn_ok = QPushButton("💾 Lưu")
        btn_ok.setStyleSheet("background:#1565C0; color:white; font-weight:bold; padding:6px 14px;")
        btn_ok.clicked.connect(self._on_save)
        btn_cancel = QPushButton("Hủy")
        btn_cancel.clicked.connect(self.reject)
        btns.addStretch()
        btns.addWidget(btn_ok)
        btns.addWidget(btn_cancel)
        lay.addRow(btns)

    def _on_save(self):
        cccd = self.txt_cccd.text().strip()
        if not cccd:
            QMessageBox.warning(self, "Thiếu thông tin", "Số CCCD không được để trống!")
            return
        with db_session() as db:
            emp = db.query(Employee).filter(Employee.cccd == cccd).first()
            if not emp:
                emp = Employee(cccd=cccd, tax_status="Chưa kiểm tra")
                db.add(emp)
            if self.txt_code.text().strip():
                emp.employee_code = self.txt_code.text().strip()
            if self.txt_name.text().strip():
                emp.full_name = self.txt_name.text().strip()
            if self.txt_dept.text().strip():
                emp.department = self.txt_dept.text().strip()
            if self.txt_dob.text().strip():
                emp.date_of_birth = self.txt_dob.text().strip()
            if self.cmb_gender.currentText():
                emp.gender = self.cmb_gender.currentText()
            if self.txt_id_date.text().strip():
                emp.id_issue_date = self.txt_id_date.text().strip()
            if self.txt_id_place.text().strip():
                emp.id_issue_place = self.txt_id_place.text().strip()
            if self.txt_addr.text().strip():
                emp.address = self.txt_addr.text().strip()
        self.accept()


class EmployeesTab(QWidget):
    send_to_lookup = pyqtSignal(list)

    HEADERS = [
        "ID", "Mã NV", "Họ tên", "Số CCCD", "Mã số thuế",
        "Phòng ban", "Cơ quan thuế", "Trạng thái MST", "Trạng thái ĐK (05-ĐK)", "Kiểm tra lúc"
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self._rows_cache: list[dict] = []
        self._build_ui()

    def _build_ui(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(6)

        bar = QHBoxLayout()
        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("🔍 Tìm CCCD, MST, Họ tên, Mã NV...")
        self.txt_search.returnPressed.connect(self.refresh)
        bar.addWidget(self.txt_search, 1)

        self.cmb_status = QComboBox()
        self.cmb_status.addItems([
            "Tất cả trạng thái",
            "Đang hoạt động",
            "Đã đóng / Ngừng HĐ",
            "Chưa có MST / Chờ ĐK",
        ])
        self.cmb_status.currentIndexChanged.connect(self.refresh)
        bar.addWidget(self.cmb_status)

        btn_refresh = QPushButton("🔄 Tải lại")
        btn_refresh.clicked.connect(self.refresh)
        bar.addWidget(btn_refresh)

        btn_add = QPushButton("➕ Thêm")
        btn_add.clicked.connect(self._on_add)
        bar.addWidget(btn_add)

        btn_imp = QPushButton("📂 Import Excel/CSV")
        btn_imp.clicked.connect(self._on_import)
        bar.addWidget(btn_imp)

        btn_recheck = QPushButton("🔍 Nạp sang Tra cứu")
        btn_recheck.setStyleSheet("background:#1565C0; color:white; font-weight:bold;")
        btn_recheck.clicked.connect(self._on_send_lookup)
        bar.addWidget(btn_recheck)

        btn_xml = QPushButton("📄 Xuất XML 05-ĐK")
        btn_xml.clicked.connect(self._on_export_xml)
        bar.addWidget(btn_xml)

        btn_htkk = QPushButton("📊 Excel HTKK")
        btn_htkk.clicked.connect(self._on_export_htkk)
        bar.addWidget(btn_htkk)

        btn_del = QPushButton("🗑️ Xóa")
        btn_del.clicked.connect(self._on_delete)
        bar.addWidget(btn_del)

        lay.addLayout(bar)

        self.table = QTableWidget()
        self.table.setColumnCount(len(self.HEADERS))
        self.table.setHorizontalHeaderLabels(self.HEADERS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        for i, w in enumerate([45, 80, 175, 125, 120, 110, 175, 190, 130, 130]):
            self.table.setColumnWidth(i, w)
        lay.addWidget(self.table, 1)

    def refresh(self):
        q = self.txt_search.text().strip()
        st_idx = self.cmb_status.currentIndex()
        with db_session() as db:
            query = db.query(Employee)
            if q:
                like = f"%{q}%"
                query = query.filter(
                    or_(
                        Employee.cccd.ilike(like),
                        Employee.mst.ilike(like),
                        Employee.full_name.ilike(like),
                        Employee.employee_code.ilike(like),
                    )
                )
            if st_idx == 1:
                query = query.filter(Employee.tax_status.ilike("%đang hoạt động%"))
            elif st_idx == 2:
                query = query.filter(
                    ~Employee.tax_status.ilike("%đang hoạt động%"),
                    ~Employee.tax_status.in_(["Chưa kiểm tra", "Chưa có MST"]),
                )
            elif st_idx == 3:
                query = query.filter(
                    or_(
                        Employee.tax_status == "Chưa có MST",
                        Employee.reg_status.in_(["Chờ đăng ký", "Đã nộp hồ sơ ĐK"]),
                    )
                )
            rows = query.order_by(Employee.id.desc()).all()
            self._rows_cache = [
                {
                    "id": e.id,
                    "employee_code": e.employee_code,
                    "full_name": e.full_name,
                    "cccd": e.cccd,
                    "mst": e.mst,
                    "department": e.department,
                    "tax_authority": e.tax_authority,
                    "tax_status": e.tax_status,
                    "reg_status": e.reg_status,
                    "last_checked_at": e.last_checked_at.strftime("%d/%m/%Y %H:%M") if e.last_checked_at else "",
                    "date_of_birth": e.date_of_birth,
                    "gender": e.gender,
                    "nationality": e.nationality or "Việt Nam",
                    "id_issue_date": e.id_issue_date,
                    "id_issue_place": e.id_issue_place,
                    "address": e.address,
                }
                for e in rows
            ]

        self.table.setRowCount(len(self._rows_cache))
        for r_idx, r in enumerate(self._rows_cache):
            vals = [
                str(r["id"]), r["employee_code"], r["full_name"], r["cccd"], r["mst"],
                r["department"], r["tax_authority"], r["tax_status"], r["reg_status"], r["last_checked_at"]
            ]
            for c_idx, val in enumerate(vals):
                item = QTableWidgetItem(val or "")
                if c_idx == 0:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if c_idx == 7:
                    if "đang hoạt động" in (val or "").lower():
                        item.setForeground(QColor("#2E7D32"))
                    elif val not in ("Chưa kiểm tra", ""):
                        item.setForeground(QColor("#C62828"))
                self.table.setItem(r_idx, c_idx, item)

    def _on_add(self):
        dlg = AddEmployeeDialog(self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.refresh()

    def _on_import(self):
        path, _ = QFileDialog.getOpenFileName(self, "Chọn file Nhân sự", filter="Excel/CSV (*.xlsx *.csv)")
        if not path:
            return
        rows_raw = []
        if path.lower().endswith(".csv"):
            with open(path, encoding="utf-8-sig", errors="replace") as f:
                rows_raw = list(csv.reader(f))
        else:
            wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
            rows_raw = [list(r) for r in wb.active.iter_rows(values_only=True)]
            wb.close()

        added = 0
        skip = {"stt", "cccd", "cmnd", "cmnd/cccd", "mã nv", "họ tên"}
        with db_session() as db:
            for idx, row in enumerate(rows_raw):
                cells = [str(c).strip() if c is not None else "" for c in row]
                if not any(cells) or (idx == 0 and any(c.lower() in skip for c in cells[:3])):
                    continue
                if len(cells) >= 3 and cells[2]:
                    code, name, cccd = cells[0], cells[1], cells[2]
                    dept = cells[3] if len(cells) > 3 else ""
                else:
                    code, name, cccd, dept = "", "", cells[0], ""
                if not cccd:
                    continue
                emp = db.query(Employee).filter(Employee.cccd == cccd).first()
                if not emp:
                    db.add(Employee(employee_code=code, full_name=name, cccd=cccd, department=dept, tax_status="Chưa kiểm tra"))
                    added += 1
        QMessageBox.information(self, "Import thành công", f"Đã thêm {added} nhân sự mới vào Database!")
        self.refresh()

    def _selected_rows(self) -> list[dict]:
        idxs = sorted({i.row() for i in self.table.selectionModel().selectedRows()})
        if not idxs:
            return self._rows_cache
        return [self._rows_cache[i] for i in idxs if i < len(self._rows_cache)]

    def _on_send_lookup(self):
        rows = self._selected_rows()
        if not rows:
            QMessageBox.information(self, "Trống", "Chưa có nhân sự nào trong danh sách!")
            return
        self.send_to_lookup.emit([r["cccd"] for r in rows])

    def _on_export_xml(self):
        rows = self._selected_rows()
        if not rows:
            return
        comp_mst, ok = QInputDialog.getText(self, "Thông tin Doanh nghiệp", "Nhập MST Công ty chi trả thu nhập:")
        if not ok:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Lưu XML 05-ĐK-TH-TCT", "05_DK_TH_TCT_DVC_Thue.xml", "XML (*.xml)")
        if path:
            export_05dk_xml({"company_mst": comp_mst.strip(), "company_name": "", "tax_office": ""}, rows, path)
            QMessageBox.information(self, "Thành công", f"Đã xuất {len(rows)} hồ sơ ra:\n{path}")

    def _on_export_htkk(self):
        rows = self._selected_rows()
        if not rows:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Lưu Excel HTKK", "Bang_ke_05_DK_TH_TCT_HTKK.xlsx", "Excel (*.xlsx)")
        if path:
            export_htkk_excel(rows, path)
            QMessageBox.information(self, "Thành công", f"Đã xuất {len(rows)} hồ sơ ra:\n{path}")

    def _on_delete(self):
        idxs = sorted({i.row() for i in self.table.selectionModel().selectedRows()})
        if not idxs:
            QMessageBox.information(self, "Chưa chọn dòng", "Vui lòng chọn dòng cần xóa!")
            return
        if QMessageBox.question(self, "Xác nhận", f"Xóa {len(idxs)} nhân sự khỏi Database?") != QMessageBox.StandardButton.Yes:
            return
        ids = [self._rows_cache[i]["id"] for i in idxs]
        with db_session() as db:
            db.query(Employee).filter(Employee.id.in_(ids)).delete(synchronize_session=False)
        self.refresh()


class HistoryTab(QWidget):
    HEADERS = [
        "Thời gian", "CCCD / MST vào", "Mã số thuế", "Họ tên",
        "Trạng thái MST", "Biến động", "Kết quả", "Người tra"
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(6)

        bar = QHBoxLayout()
        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("🔍 Tìm CCCD, MST, Họ tên trong lịch sử...")
        self.txt_search.returnPressed.connect(self.refresh)
        bar.addWidget(self.txt_search, 1)

        btn_refresh = QPushButton("🔄 Tải lại")
        btn_refresh.clicked.connect(self.refresh)
        bar.addWidget(btn_refresh)
        lay.addLayout(bar)

        self.table = QTableWidget()
        self.table.setColumnCount(len(self.HEADERS))
        self.table.setHorizontalHeaderLabels(self.HEADERS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        for i, w in enumerate([140, 130, 120, 190, 230, 110, 110, 100]):
            self.table.setColumnWidth(i, w)
        lay.addWidget(self.table, 1)

    def refresh(self):
        q = self.txt_search.text().strip()
        with db_session() as db:
            query = db.query(LookupHistory)
            if q:
                like = f"%{q}%"
                query = query.filter(
                    or_(
                        LookupHistory.input_value.ilike(like),
                        LookupHistory.mst.ilike(like),
                        LookupHistory.name.ilike(like),
                    )
                )
            rows = query.order_by(LookupHistory.checked_at.desc()).limit(300).all()
            data = [
                [
                    h.checked_at.strftime("%d/%m/%Y %H:%M:%S"),
                    h.input_value,
                    h.mst,
                    h.name,
                    h.status,
                    "⚠️ Thay đổi" if h.is_status_changed else "-",
                    h.result_status,
                    h.checked_by,
                ]
                for h in rows
            ]

        self.table.setRowCount(len(data))
        for r_idx, row in enumerate(data):
            for c_idx, val in enumerate(row):
                item = QTableWidgetItem(val or "")
                if c_idx in (5, 6):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if c_idx == 5 and "Thay đổi" in (val or ""):
                    item.setForeground(QColor("#E65100"))
                self.table.setItem(r_idx, c_idx, item)


class EditRegistrationDialog(QDialog):
    def __init__(self, emp_id: int, parent=None):
        super().__init__(parent)
        self.emp_id = emp_id
        self.setWindowTitle("✏️ Cập nhật Hồ sơ Đăng ký MST (Mẫu 05-ĐK)")
        self.setMinimumWidth(430)
        lay = QFormLayout(self)

        with db_session() as db:
            emp = db.query(Employee).filter(Employee.id == emp_id).first()
            self.txt_name = QLineEdit(emp.full_name if emp else "")
            self.txt_cccd = QLineEdit(emp.cccd if emp else "")
            self.txt_cccd.setReadOnly(True)
            self.txt_dob = QLineEdit(emp.date_of_birth if emp else "")
            self.txt_dob.setPlaceholderText("DD/MM/YYYY")
            self.cmb_gender = QComboBox()
            self.cmb_gender.addItems(["", "Nam", "Nữ"])
            if emp and emp.gender in ("Nam", "Nữ"):
                self.cmb_gender.setCurrentText(emp.gender)
            self.txt_nat = QLineEdit((emp.nationality or "Việt Nam") if emp else "Việt Nam")
            self.txt_id_date = QLineEdit(emp.id_issue_date if emp else "")
            self.txt_id_date.setPlaceholderText("DD/MM/YYYY")
            self.txt_id_place = QLineEdit(emp.id_issue_place if emp else "")
            self.txt_addr = QLineEdit(emp.address if emp else "")

        lay.addRow("Số CCCD:", self.txt_cccd)
        lay.addRow("Họ và tên *:", self.txt_name)
        lay.addRow("Ngày sinh:", self.txt_dob)
        lay.addRow("Giới tính:", self.cmb_gender)
        lay.addRow("Quốc tịch:", self.txt_nat)
        lay.addRow("Ngày cấp CCCD:", self.txt_id_date)
        lay.addRow("Nơi cấp CCCD:", self.txt_id_place)
        lay.addRow("Địa chỉ (Số nhà/đường):", self.txt_addr)

        btns = QHBoxLayout()
        btn_ok = QPushButton("💾 Lưu hồ sơ")
        btn_ok.setStyleSheet("background:#1565C0; color:white; font-weight:bold; padding:6px 14px;")
        btn_ok.clicked.connect(self._on_save)
        btn_cancel = QPushButton("Hủy")
        btn_cancel.clicked.connect(self.reject)
        btns.addStretch()
        btns.addWidget(btn_ok)
        btns.addWidget(btn_cancel)
        lay.addRow(btns)

    def _on_save(self):
        with db_session() as db:
            emp = db.query(Employee).filter(Employee.id == self.emp_id).first()
            if emp:
                emp.full_name = self.txt_name.text().strip()
                emp.date_of_birth = self.txt_dob.text().strip()
                emp.gender = self.cmb_gender.currentText()
                emp.nationality = self.txt_nat.text().strip() or "Việt Nam"
                emp.id_issue_date = self.txt_id_date.text().strip()
                emp.id_issue_place = self.txt_id_place.text().strip()
                emp.address = self.txt_addr.text().strip()
        self.accept()


class RegistrationQueueTab(QWidget):
    """Tab riêng quản lý danh sách nhân viên Chờ đăng ký MST mới (Mẫu 05-ĐK-TH-TCT)."""
    go_to_portal = pyqtSignal()
    send_to_lookup = pyqtSignal(list)

    HEADERS = [
        "ID", "Họ tên", "Số CCCD", "Ngày sinh", "Giới tính",
        "Ngày cấp CCCD", "Nơi cấp", "Địa chỉ", "Trạng thái ĐK", "Ngày nộp"
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self._rows_cache: list[dict] = []
        self._build_ui()

    def _build_ui(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(6)

        bar = QHBoxLayout()
        btn_refresh = QPushButton("🔄 Tải lại")
        btn_refresh.clicked.connect(self.refresh)
        bar.addWidget(btn_refresh)

        btn_edit = QPushButton("✏️ Sửa hồ sơ")
        btn_edit.clicked.connect(self._on_edit)
        bar.addWidget(btn_edit)

        btn_mark = QPushButton("✅ Đánh dấu Đã nộp")
        btn_mark.clicked.connect(self._on_mark_submitted)
        bar.addWidget(btn_mark)

        btn_xml = QPushButton("📄 Xuất XML 05-ĐK")
        btn_xml.clicked.connect(self._on_export_xml)
        bar.addWidget(btn_xml)

        btn_htkk = QPushButton("📊 Excel HTKK")
        btn_htkk.clicked.connect(self._on_export_htkk)
        bar.addWidget(btn_htkk)

        btn_recheck = QPushButton("🔍 Kiểm tra lại MST")
        btn_recheck.clicked.connect(self._on_recheck)
        bar.addWidget(btn_recheck)

        btn_portal = QPushButton("🏛️ Mở Cổng DVC điền 05-ĐK")
        btn_portal.setStyleSheet("background:#E65100; color:white; font-weight:bold; padding:5px 12px;")
        btn_portal.clicked.connect(self.go_to_portal.emit)
        bar.addWidget(btn_portal)

        btn_remove = QPushButton("🗑️ Gỡ khỏi DS chờ")
        btn_remove.clicked.connect(self._on_remove)
        bar.addWidget(btn_remove)

        bar.addStretch()
        lay.addLayout(bar)

        self.table = QTableWidget()
        self.table.setColumnCount(len(self.HEADERS))
        self.table.setHorizontalHeaderLabels(self.HEADERS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.doubleClicked.connect(self._on_edit)
        for i, w in enumerate([45, 170, 125, 100, 75, 105, 145, 190, 130, 120]):
            self.table.setColumnWidth(i, w)
        lay.addWidget(self.table, 1)

    def refresh(self):
        with db_session() as db:
            rows = (
                db.query(Employee)
                .filter(
                    or_(
                        Employee.tax_status == "Chưa có MST",
                        Employee.reg_status.in_(["Chờ đăng ký", "Đã nộp hồ sơ ĐK"]),
                    )
                )
                .order_by(Employee.id.desc())
                .all()
            )
            self._rows_cache = [
                {
                    "id": e.id,
                    "full_name": e.full_name,
                    "cccd": e.cccd,
                    "date_of_birth": e.date_of_birth,
                    "gender": e.gender,
                    "nationality": e.nationality or "Việt Nam",
                    "id_issue_date": e.id_issue_date,
                    "id_issue_place": e.id_issue_place,
                    "address": e.address,
                    "employee_code": e.employee_code,
                    "department": e.department,
                    "reg_status": e.reg_status or "Chờ đăng ký",
                    "reg_submitted_at": e.reg_submitted_at.strftime("%d/%m/%Y %H:%M") if e.reg_submitted_at else "",
                }
                for e in rows
            ]

        self.table.setRowCount(len(self._rows_cache))
        for r_idx, r in enumerate(self._rows_cache):
            vals = [
                str(r["id"]), r["full_name"], r["cccd"], r["date_of_birth"], r["gender"],
                r["id_issue_date"], r["id_issue_place"], r["address"], r["reg_status"], r["reg_submitted_at"]
            ]
            for c_idx, val in enumerate(vals):
                item = QTableWidgetItem(val or "")
                if c_idx in (0, 3, 4, 5):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if c_idx == 8:
                    item.setForeground(QColor("#E65100" if val == "Chờ đăng ký" else "#1565C0"))
                self.table.setItem(r_idx, c_idx, item)

    def _selected_rows(self) -> list[dict]:
        idxs = sorted({i.row() for i in self.table.selectionModel().selectedRows()})
        if not idxs:
            return self._rows_cache
        return [self._rows_cache[i] for i in idxs if i < len(self._rows_cache)]

    def _on_edit(self):
        idxs = sorted({i.row() for i in self.table.selectionModel().selectedRows()})
        if not idxs:
            QMessageBox.information(self, "Chưa chọn dòng", "Vui lòng chọn 1 nhân sự để sửa hồ sơ!")
            return
        emp_id = self._rows_cache[idxs[0]]["id"]
        if EditRegistrationDialog(emp_id, self).exec() == QDialog.DialogCode.Accepted:
            self.refresh()

    def _on_mark_submitted(self):
        rows = self._selected_rows()
        if not rows:
            return
        ids = [r["id"] for r in rows]
        now = datetime.now()
        with db_session() as db:
            for e in db.query(Employee).filter(Employee.id.in_(ids)).all():
                e.reg_status = "Đã nộp hồ sơ ĐK"
                e.reg_submitted_at = now
        self.refresh()

    def _on_export_xml(self):
        rows = self._selected_rows()
        if not rows:
            QMessageBox.information(self, "Trống", "Chưa có nhân sự nào trong danh sách chờ!")
            return
        comp_mst, ok = QInputDialog.getText(self, "Thông tin Doanh nghiệp", "Nhập MST Công ty chi trả thu nhập:")
        if not ok:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Lưu XML 05-ĐK-TH-TCT", "05_DK_TH_TCT_DVC_Thue.xml", "XML (*.xml)")
        if path:
            export_05dk_xml({"company_mst": comp_mst.strip(), "company_name": "", "tax_office": ""}, rows, path)
            QMessageBox.information(self, "Thành công", f"Đã xuất {len(rows)} hồ sơ ra:\n{path}")

    def _on_export_htkk(self):
        rows = self._selected_rows()
        if not rows:
            QMessageBox.information(self, "Trống", "Chưa có nhân sự nào trong danh sách chờ!")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Lưu Excel HTKK", "Bang_ke_05_DK_TH_TCT_HTKK.xlsx", "Excel (*.xlsx)")
        if path:
            export_htkk_excel(rows, path)
            QMessageBox.information(self, "Thành công", f"Đã xuất {len(rows)} hồ sơ ra:\n{path}")

    def _on_recheck(self):
        rows = self._selected_rows()
        if rows:
            self.send_to_lookup.emit([r["cccd"] for r in rows])

    def _on_remove(self):
        idxs = sorted({i.row() for i in self.table.selectionModel().selectedRows()})
        if not idxs:
            QMessageBox.information(self, "Chưa chọn dòng", "Vui lòng chọn dòng cần gỡ khỏi danh sách chờ!")
            return
        ids = [self._rows_cache[i]["id"] for i in idxs]
        with db_session() as db:
            for e in db.query(Employee).filter(Employee.id.in_(ids)).all():
                e.reg_status = ""
                if e.tax_status == "Chưa có MST":
                    e.tax_status = "Chưa kiểm tra"
        self.refresh()
