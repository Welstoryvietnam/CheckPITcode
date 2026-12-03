# Tra cứu MST TNCN hàng loạt

Ứng dụng desktop Python/PyQt6 để tra cứu hàng loạt mã số thuế thu nhập cá nhân (MST TNCN) từ cổng thông tin Tổng cục Thuế Việt Nam.

## Tính năng

- ✅ Tra cứu **CMND/CCCD → MST TNCN** (cá nhân)
- ✅ Tra cứu **MST → Thông tin** (doanh nghiệp)
- ✅ **Nhập hàng loạt** từ Excel (`.xlsx`) hoặc CSV
- ✅ **Nhập thủ công** từng mã
- ✅ Hiển thị **CAPTCHA** để người dùng xác nhận từng lần tra cứu
- ✅ **Xuất kết quả** ra Excel (có màu sắc, thống kê) hoặc CSV
- ✅ **Tạm dừng / Tiếp tục / Dừng** tác vụ tra cứu
- ✅ **Delay ngẫu nhiên** giữa các request tránh bị block IP

## Yêu cầu hệ thống

- Python 3.10+
- Kết nối Internet

## Cài đặt

```powershell
pip install -r requirements.txt
```

## Chạy ứng dụng

```powershell
python main.py
```

## Cấu trúc dự án

```
mst-lookup/
├── main.py              # Entry point
├── requirements.txt
├── core/
│   ├── scraper.py       # Module tra cứu (requests + BeautifulSoup)
│   ├── worker.py        # QThread worker (tra cứu nền)
│   └── exporter.py      # Xuất Excel / CSV
└── ui/
    └── main_window.py   # Giao diện chính (PyQt6)
```

## Định dạng file nhập liệu (Excel/CSV)

File Excel hoặc CSV chỉ cần **1 cột đầu tiên** chứa số CMND/CCCD hoặc MST, mỗi mã một dòng.

| CMND/CCCD       |
|-----------------|
| 012345678901    |
| 034567890123    |

## Lưu ý

> **Quan trọng:** Trang tracuunnt.gdt.gov.vn yêu cầu nhập CAPTCHA cho **mỗi lần** tra cứu. Người dùng cần nhìn ảnh và gõ mã xác nhận trước khi kết quả được lấy về. Không có cách tự động hoàn toàn mà không cần người dùng tham gia.

- Nên đặt delay 2–4 giây giữa các request để tránh bị chặn IP
- Nếu bị lỗi kết nối, chờ vài phút rồi tiếp tục
- Mỗi phiên CAPTCHA chỉ dùng được một lần
