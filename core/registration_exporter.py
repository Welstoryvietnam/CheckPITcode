"""
registration_exporter.py — Kết xuất hồ sơ đăng ký MST TNCN mới (Mẫu 05-ĐK-TH-TCT)
ra 2 định dạng:
1. File Excel bảng kê chuẩn để nạp trực tiếp vào phần mềm HTKK.
2. File XML chuẩn tờ khai 05-ĐK-TH-TCT để tải lên Cổng Dịch vụ công (dichvucong.gdt.gov.vn).
"""

from datetime import datetime
from xml.sax.saxutils import escape
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter


def export_htkk_excel(employees: list[dict], filepath: str) -> None:
    """Xuất file Excel bảng kê mẫu 05-ĐK-TH-TCT phục vụ import vào HTKK."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "05-DK-TH-TCT"

    headers = [
        "STT",
        "Họ và tên",
        "Ngày sinh",
        "Giới tính",
        "Quốc tịch",
        "Loại giấy tờ",
        "Số giấy tờ (CCCD/CMND)",
        "Ngày cấp",
        "Nơi cấp",
        "Địa chỉ đăng ký hộ khẩu thường trú",
        "Địa chỉ chỗ ở hiện tại",
        "Mã nhân viên",
        "Phòng ban",
    ]

    title_fill = PatternFill("solid", fgColor="1565C0")
    title_font = Font(bold=True, color="FFFFFF", size=11)
    thin_border = Border(
        left=Side(style="thin"), right=Side(style="thin"),
        top=Side(style="thin"), bottom=Side(style="thin"),
    )

    for col_idx, header in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.fill = title_fill
        cell.font = title_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = thin_border
    ws.row_dimensions[1].height = 30

    for idx, emp in enumerate(employees, start=1):
        row_idx = idx + 1
        vals = [
            idx,
            emp.get("full_name", ""),
            emp.get("date_of_birth", ""),
            emp.get("gender", ""),
            emp.get("nationality", "") or "Việt Nam",
            "CCCD",
            emp.get("cccd", ""),
            emp.get("id_issue_date", ""),
            emp.get("id_issue_place", ""),
            emp.get("address", ""),
            emp.get("address", ""),
            emp.get("employee_code", ""),
            emp.get("department", ""),
        ]
        for col_idx, val in enumerate(vals, start=1):
            c = ws.cell(row=row_idx, column=col_idx, value=val)
            c.border = thin_border
            c.alignment = Alignment(
                horizontal="center" if col_idx in (1, 3, 4, 6, 8) else "left",
                vertical="center",
            )

    widths = [6, 26, 14, 11, 14, 14, 20, 14, 24, 34, 34, 14, 18]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    wb.save(filepath)


def export_05dk_xml(company_info: dict, employees: list[dict], filepath: str) -> None:
    """
    Kết xuất file XML theo cấu trúc Tờ khai 05-ĐK-TH-TCT (TT105/2020/TT-BTC)
    để tải lên Cổng Dịch vụ công Thuế (dichvucong.gdt.gov.vn) hoặc HTKK.
    """
    comp_mst = escape(str(company_info.get("company_mst", "") or "").strip())
    comp_name = escape(str(company_info.get("company_name", "") or "").strip())
    tax_office = escape(str(company_info.get("tax_office", "") or "").strip())
    today_str = datetime.now().strftime("%d/%m/%Y")

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<HSoThueDTu xmlns="http://kekhaithue.gdt.gov.vn/TKhaiThue">',
        '  <HSoKhaiThue>',
        '    <TTinChung>',
        '      <TTinDVu>',
        '        <maDVu>MST_SYSTEM_V3</maDVu>',
        '        <tenDVu>He thong Quan ly MST TNCN v3.0</tenDVu>',
        '        <pbanDVu>3.0</pbanDVu>',
        '      </TTinDVu>',
        '      <TTinTKhaiThue>',
        '        <TKhaiThue>',
        '          <maTKhai>05-DK-TH-TCT</maTKhai>',
        '          <tenTKhai>To khai dang ky thue tong hop cho ca nhan co thu nhap tu tien luong, tien cong</tenTKhai>',
        '          <moTaBMau>TT105/2020/TT-BTC</moTaBMau>',
        '          <pbanTKhaiXML>2.1.2</pbanTKhaiXML>',
        '          <loaiTKhai>C</loaiTKhai>',
        f'          <ngayLapTKhai>{today_str}</ngayLapTKhai>',
        '        </TKhaiThue>',
        '        <NNT>',
        f'          <mst>{comp_mst}</mst>',
        f'          <tenNNT>{comp_name}</tenNNT>',
        f'          <tenCQT>{tax_office}</tenCQT>',
        '        </NNT>',
        '      </TTinTKhaiThue>',
        '    </TTinChung>',
        '    <CTieuTKhaiChinh>',
        '      <loaiDangKy>1</loaiDangKy>',
        f'      <tongSoCaNhan>{len(employees)}</tongSoCaNhan>',
        '      <DSachCaNhan>',
    ]

    for idx, emp in enumerate(employees, start=1):
        full_name = escape(str(emp.get("full_name", "") or "").strip())
        dob = escape(str(emp.get("date_of_birth", "") or "").strip())
        gender = escape(str(emp.get("gender", "") or "").strip())
        nationality = escape(str(emp.get("nationality", "") or "Việt Nam").strip())
        cccd = escape(str(emp.get("cccd", "") or "").strip())
        id_date = escape(str(emp.get("id_issue_date", "") or "").strip())
        id_place = escape(str(emp.get("id_issue_place", "") or "").strip())
        address = escape(str(emp.get("address", "") or "").strip())

        lines.extend([
            f'        <CaNhan stt="{idx}">',
            f'          <hoVaTen>{full_name}</hoVaTen>',
            f'          <ngaySinh>{dob}</ngaySinh>',
            f'          <gioiTinh>{gender}</gioiTinh>',
            f'          <quocTich>{nationality}</quocTich>',
            '          <loaiGiayTo>CCCD</loaiGiayTo>',
            f'          <soGiayTo>{cccd}</soGiayTo>',
            f'          <ngayCap>{id_date}</ngayCap>',
            f'          <noiCap>{id_place}</noiCap>',
            f'          <diaChiThuongTru>{address}</diaChiThuongTru>',
            f'          <diaChiHienTai>{address}</diaChiHienTai>',
            '        </CaNhan>',
        ])

    lines.extend([
        '      </DSachCaNhan>',
        '    </CTieuTKhaiChinh>',
        '  </HSoKhaiThue>',
        '</HSoThueDTu>',
    ])

    with open(filepath, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
