"""
portal_browser.py — Trình duyệt nhúng Cổng Dịch vụ công Thuế (PyQt6-WebEngine)
Hỗ trợ đăng nhập dichvucong.gdt.gov.vn / thuedientu.gdt.gov.vn và xuất nhanh XML 05-ĐK-TH-TCT ngay trên một giao diện.
"""

import json
from PyQt6.QtCore import QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLineEdit,
    QFileDialog, QMessageBox, QInputDialog
)
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWebEngineCore import QWebEnginePage

from core.database import db_session
from core.models import Employee
from core.registration_exporter import export_htkk_excel, export_05dk_xml


class _GDTWebPage(QWebEnginePage):
    """Cho phép bỏ qua cảnh báo chứng chỉ trung gian của một số cổng *.gdt.gov.vn."""

    def certificateError(self, error):
        url_host = error.url().host().lower()
        if url_host.endswith(("gdt.gov.vn", "dichvucong.gov.vn")):
            error.acceptCertificate()
            return True
        return super().certificateError(error)


class PortalBrowserWidget(QWidget):
    URL_DVC = "https://dichvucong.gov.vn/"
    URL_ETAX = "https://thuedientu.gdt.gov.vn/"

    def __init__(self, parent=None):
        super().__init__(parent)
        self._loaded_once = False
        self._build_ui()

    def _build_ui(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(6)

        # Thanh điều hướng & xuất hồ sơ nhanh
        bar = QHBoxLayout()
        bar.setSpacing(6)

        btn_back = QPushButton("⬅️")
        btn_back.setToolTip("Quay lại")
        btn_back.setFixedWidth(36)
        bar.addWidget(btn_back)

        btn_reload = QPushButton("🔄")
        btn_reload.setToolTip("Tải lại trang")
        btn_reload.setFixedWidth(36)
        bar.addWidget(btn_reload)

        btn_dvc = QPushButton("🏛️ Dịch vụ công Thuế")
        btn_dvc.clicked.connect(lambda: self.navigate(self.URL_DVC))
        bar.addWidget(btn_dvc)

        btn_etax = QPushButton("🧾 Thuế điện tử")
        btn_etax.clicked.connect(lambda: self.navigate(self.URL_ETAX))
        bar.addWidget(btn_etax)

        self.url_bar = QLineEdit(self.URL_DVC)
        self.url_bar.returnPressed.connect(lambda: self.navigate(self.url_bar.text()))
        bar.addWidget(self.url_bar, 1)

        btn_fill = QPushButton("⚡ Tự động điền Mẫu 05-ĐK")
        btn_fill.setStyleSheet("background:#E65100; color:white; font-weight:bold; padding:5px 10px;")
        btn_fill.setToolTip("Tự động điền danh sách nhân sự Chờ đăng ký vào bảng Mẫu 05-ĐK đang mở bên dưới")
        btn_fill.clicked.connect(self._auto_fill_05dk)
        bar.addWidget(btn_fill)

        btn_xml = QPushButton("📄 Xuất XML 05-ĐK")
        btn_xml.setStyleSheet("background:#1565C0; color:white; font-weight:bold; padding:5px 10px;")
        btn_xml.setToolTip("Xuất danh sách nhân sự Chờ đăng ký ra XML chuẩn 05-ĐK-TH-TCT để tải lên Cổng")
        btn_xml.clicked.connect(self._export_xml)
        bar.addWidget(btn_xml)

        btn_htkk = QPushButton("📊 Xuất Excel HTKK")
        btn_htkk.clicked.connect(self._export_htkk)
        bar.addWidget(btn_htkk)

        btn_ext = QPushButton("🌐 Mở Chrome/Edge")
        btn_ext.setToolTip("Mở địa chỉ hiện tại bằng trình duyệt ngoài (dùng khi ký USB Token cần Extension)")
        btn_ext.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(self.url_bar.text())))
        bar.addWidget(btn_ext)

        lay.addLayout(bar)

        self.web = QWebEngineView()
        self.web.setPage(_GDTWebPage(self.web))
        self.web.urlChanged.connect(lambda u: self.url_bar.setText(u.toString()))
        btn_back.clicked.connect(self.web.back)
        btn_reload.clicked.connect(self.web.reload)

        lay.addWidget(self.web, 1)

    def ensure_loaded(self):
        if not self._loaded_once:
            self._loaded_once = True
            self.navigate(self.URL_DVC)

    def navigate(self, url: str):
        u = url.strip()
        if not u.startswith(("http://", "https://")):
            u = "https://" + u
        self.web.setUrl(QUrl(u))

    def _get_pending_employees(self) -> list[dict]:
        with db_session() as db:
            rows = (
                db.query(Employee)
                .filter(
                    (Employee.tax_status == "Chưa có MST")
                    | (Employee.reg_status.in_(["Chờ đăng ký", "Đã nộp hồ sơ ĐK"]))
                )
                .order_by(Employee.id.desc())
                .all()
            )
            return [
                {
                    "employee_code": e.employee_code,
                    "full_name": e.full_name,
                    "cccd": e.cccd,
                    "department": e.department,
                    "date_of_birth": e.date_of_birth,
                    "gender": e.gender,
                    "nationality": e.nationality or "Việt Nam",
                    "id_issue_date": e.id_issue_date,
                    "id_issue_place": e.id_issue_place,
                    "address": e.address,
                }
                for e in rows
            ]

    def _export_xml(self):
        emps = self._get_pending_employees()
        if not emps:
            QMessageBox.information(
                self, "Chưa có hồ sơ",
                "Hiện chưa có nhân sự nào ở trạng thái 'Chưa có MST / Chờ đăng ký' trong Database."
            )
            return
        comp_mst, ok = QInputDialog.getText(self, "Thông tin Doanh nghiệp", "Nhập MST Công ty chi trả thu nhập:")
        if not ok:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Lưu file XML 05-ĐK-TH-TCT", "05_DK_TH_TCT_DVC_Thue.xml", "XML (*.xml)"
        )
        if not path:
            return
        export_05dk_xml({"company_mst": comp_mst.strip(), "company_name": "", "tax_office": ""}, emps, path)
        QMessageBox.information(
            self, "Xuất XML thành công",
            f"Đã xuất {len(emps)} nhân sự ra file:\n{path}\n\nBạn có thể tải file này trực tiếp lên Cổng Dịch vụ công bên dưới."
        )

    def _export_htkk(self):
        emps = self._get_pending_employees()
        if not emps:
            QMessageBox.information(
                self, "Chưa có hồ sơ",
                "Hiện chưa có nhân sự nào ở trạng thái 'Chưa có MST / Chờ đăng ký' trong Database."
            )
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Lưu file Excel HTKK", "Bang_ke_05_DK_TH_TCT_HTKK.xlsx", "Excel (*.xlsx)"
        )
        if not path:
            return
        export_htkk_excel(emps, path)
        QMessageBox.information(self, "Thành công", f"Đã xuất {len(emps)} nhân sự ra:\n{path}")

    def _auto_fill_05dk(self):
        emps = self._get_pending_employees()
        if not emps:
            QMessageBox.information(
                self, "Chưa có hồ sơ",
                "Hiện chưa có nhân sự nào ở trạng thái 'Chưa có MST / Chờ đăng ký' trong Database."
            )
            return

        payload_json = json.dumps(emps, ensure_ascii=False)
        js_code = f"""
        (function() {{
            const emps = {payload_json};
            const tables = Array.from(document.querySelectorAll('table'));
            const targetTable = tables.find(t =>
                t.innerText.includes('Họ và tên người nộp thuế') ||
                t.innerText.includes('Số định danh cá nhân')
            );
            if (!targetTable) {{
                return {{ ok: false, msg: 'Không tìm thấy bảng nhập Mẫu 05-ĐK trên trang hiện tại. Hãy mở đúng màn hình kê khai Mẫu 05!' }};
            }}

            function setInputVal(el, val) {{
                if (!el || val === undefined || val === null || val === '') return false;
                if (el.disabled || el.readOnly) return false;
                const proto = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value');
                if (proto && proto.set) {{
                    proto.set.call(el, val);
                }} else {{
                    el.value = val;
                }}
                el.dispatchEvent(new Event('input', {{ bubbles: true }}));
                el.dispatchEvent(new Event('change', {{ bubbles: true }}));
                el.dispatchEvent(new Event('blur', {{ bubbles: true }}));
                return true;
            }}

            function setSelectVal(el, text) {{
                if (!el || !text) return false;
                const tLower = text.toLowerCase().trim();
                const opts = Array.from(el.options || []);
                const match = opts.find(o => o.text.toLowerCase().includes(tLower) || o.value.toLowerCase() === tLower);
                if (match) {{
                    el.value = match.value;
                    el.dispatchEvent(new Event('change', {{ bubbles: true }}));
                    return true;
                }}
                return false;
            }}

            const tbody = targetTable.querySelector('tbody') || targetTable;
            const dataRows = Array.from(tbody.querySelectorAll('tr')).filter(tr => tr.querySelectorAll('td').length >= 8);
            if (!dataRows.length) {{
                return {{ ok: false, msg: 'Không tìm thấy dòng nhập liệu nào trong bảng!' }};
            }}

            let filled = 0;
            const count = Math.min(emps.length, dataRows.length);
            for (let i = 0; i < count; i++) {{
                const emp = emps[i];
                const tds = dataRows[i].querySelectorAll('td');
                // Map theo thứ tự cột trên màn hình Mẫu 05:
                // (3)=idx 2: Họ tên | (4)=idx 3: Ngày sinh | (5)=idx 4: Giới tính | (6)=idx 5: Quốc tịch
                // (8)=idx 7: Số định danh cá nhân/CCCD | (15)=idx 14: Số nhà TT | (18)=idx 17: Số nhà HT
                if (tds[2]) setInputVal(tds[2].querySelector('input'), emp.full_name || '');
                if (tds[3]) setInputVal(tds[3].querySelector('input'), emp.date_of_birth || '');
                if (tds[4]) {{
                    const sel = tds[4].querySelector('select');
                    if (sel) setSelectVal(sel, emp.gender || '');
                }}
                if (tds[5]) {{
                    const sel = tds[5].querySelector('select');
                    if (sel) setSelectVal(sel, emp.nationality || 'Việt Nam');
                }}
                if (tds[7]) setInputVal(tds[7].querySelector('input'), emp.cccd || '');
                if (tds[14]) setInputVal(tds[14].querySelector('input'), emp.address || '');
                if (tds[17]) setInputVal(tds[17].querySelector('input'), emp.address || '');
                filled++;
            }}
            return {{
                ok: true,
                filled: filled,
                totalPending: emps.length,
                availableRows: dataRows.length
            }};
        }})();
        """

        def _on_js_done(res):
            if not isinstance(res, dict) or not res.get("ok"):
                msg = res.get("msg") if isinstance(res, dict) else "Không thể chạy script điền form."
                QMessageBox.warning(self, "Chưa điền được", msg)
                return
            filled = res.get("filled", 0)
            total_p = res.get("totalPending", 0)
            avail = res.get("availableRows", 0)
            extra = ""
            if total_p > avail:
                extra = f"\n\nLưu ý: Có {total_p} nhân sự nhưng bảng đang có {avail} dòng — hãy bấm thêm dòng trên web rồi bấm 'Tự động điền' lại nếu cần."
            QMessageBox.information(
                self,
                "⚡ Đã điền dữ liệu Mẫu 05-ĐK",
                f"Đã tự động điền {filled} dòng vào bảng!\n"
                "Vui lòng chọn/kiểm tra lại các ô danh mục (Giới tính, Quốc tịch, Tỉnh/Phường nếu là dropdown động) trước khi bấm Hoàn tất."
                + extra
            )

        self.web.page().runJavaScript(js_code, _on_js_done)
