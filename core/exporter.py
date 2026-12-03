"""
exporter.py — Xuất kết quả ra Excel/CSV.
"""

import csv
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from datetime import datetime

COLUMNS = [
    ("STT",                      "stt"),
    ("CMND/CCCD",                "input_value"),
    ("Mã số thuế",               "mst"),
    ("Họ tên",                   "name"),
    ("Cơ quan thuế",             "tax_authority"),
    ("Số CMND (KQ)",             "cccd"),
    ("Ngày cập nhật gần nhất",   "last_updated"),
    ("Trạng thái",               "status"),
    ("Kết quả",                  "result_status"),
    ("Ghi chú",                  "note"),
]


def export_to_excel(rows: list[dict], filepath: str) -> None:
    """Xuất danh sách kết quả ra file Excel có định dạng đẹp."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Kết quả tra cứu MST"

    # --- Tiêu đề ---
    title_fill   = PatternFill("solid", fgColor="1565C0")
    title_font   = Font(bold=True, color="FFFFFF", size=11)
    center_align = Alignment(horizontal="center", vertical="center", wrap_text=True)

    for col_idx, (header, _) in enumerate(COLUMNS, start=1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.fill   = title_fill
        cell.font   = title_font
        cell.alignment = center_align

    ws.row_dimensions[1].height = 30

    # --- Dữ liệu ---
    ok_fill   = PatternFill("solid", fgColor="E8F5E9")   # xanh nhạt — OK
    err_fill  = PatternFill("solid", fgColor="FFEBEE")   # đỏ nhạt — lỗi
    thin_border = Border(
        left=Side(style="thin"), right=Side(style="thin"),
        top=Side(style="thin"),  bottom=Side(style="thin"),
    )

    for row_idx, row_data in enumerate(rows, start=2):
        is_ok = row_data.get("result_status", "") == "Thành công"
        fill  = ok_fill if is_ok else err_fill

        for col_idx, (_, field) in enumerate(COLUMNS, start=1):
            value = row_data.get(field, "")
            if not value and field in ("last_updated", "issue_date"):
                value = row_data.get("issue_date") or row_data.get("last_updated", "")
            cell  = ws.cell(row=row_idx, column=col_idx, value=value)
            cell.fill      = fill
            cell.border    = thin_border
            cell.alignment = Alignment(vertical="center", wrap_text=True)
            if col_idx == 1:
                cell.alignment = Alignment(horizontal="center", vertical="center")

        ws.row_dimensions[row_idx].height = 20

    # --- Độ rộng cột ---
    col_widths = [6, 18, 14, 30, 28, 18, 20, 28, 12, 25]
    for i, width in enumerate(col_widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = width

    # --- Freeze header ---
    ws.freeze_panes = "A2"

    # --- Sheet thống kê ---
    ws2 = wb.create_sheet("Thống kê")
    total  = len(rows)
    ok_cnt = sum(1 for r in rows if r.get("result_status") == "Thành công")
    err_cnt = total - ok_cnt
    stats = [
        ("Tổng số mã tra cứu",   total),
        ("Tra cứu thành công",   ok_cnt),
        ("Tra cứu thất bại",     err_cnt),
        ("Tỷ lệ thành công",     f"{ok_cnt/total*100:.1f}%" if total else "0%"),
        ("Thời điểm xuất",       datetime.now().strftime("%d/%m/%Y %H:%M:%S")),
    ]
    for r_idx, (label, val) in enumerate(stats, start=1):
        ws2.cell(row=r_idx, column=1, value=label).font = Font(bold=True)
        ws2.cell(row=r_idx, column=2, value=val)
    ws2.column_dimensions["A"].width = 25
    ws2.column_dimensions["B"].width = 20

    wb.save(filepath)


def export_to_csv(rows: list[dict], filepath: str) -> None:
    """Xuất danh sách kết quả ra file CSV."""
    headers = [col[0] for col in COLUMNS]
    fields  = [col[1] for col in COLUMNS]

    with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        writer.writeheader()
        for row in rows:
            writer.writerow({
                header: (row.get("last_updated") or row.get("issue_date", ""))
                if field == "last_updated" else row.get(field, "")
                for header, field in COLUMNS
            })
