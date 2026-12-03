# HANDOFF — Khởi tạo hệ thống mới từ nền tảng Tra cứu MST TNCN

Thư mục này được nhân bản sạch (không gồm `build/`, `dist/`, `__pycache__/`) từ dự án gốc `mst-lookup` để làm nền tảng phát triển hệ thống mới.

## 1. Cấu trúc mã nguồn hiện tại
- `main.py` — Điểm khởi chạy Desktop App (PyQt6).
- `ui/main_window.py` — Giao diện chính Desktop App (bảng kết quả, nhập Excel/CSV/thủ công, xóa dòng đã chọn, dialog CAPTCHA, xuất file, banner logo Welstory Vietnam).
- `web_app.py` & `web/index.html` — Phiên bản Web App (FastAPI + Uvicorn, giao diện HTML/JS tương đương Desktop App).
- `core/scraper.py` — Kết nối Cổng thông tin Tổng cục Thuế (`https://tracuunnt.gdt.gov.vn/tcnnt/mstcn.jsp` và `mstdn.jsp`).
- `core/ocr.py` — Giải mã CAPTCHA tự động bằng `ddddocr` (kèm xử lý nền trong suốt RGBA → nền trắng RGB).
- `core/worker.py` — Luồng xử lý nền (`QThread`) cho Desktop App.
- `core/exporter.py` — Xuất kết quả ra Excel (`.xlsx`) và CSV (`.csv`).
- `assets/` — Chứa `logo_banner.png`, `icon.png`, `app.ico`.
- `mst_lookup.spec` / `build.ps1` / `Cai_Dat.bat` / `Chay_WebApp.bat` / `Dockerfile` — Cấu hình đóng gói `.exe` và chạy Web App.

## 2. Lưu ý kỹ thuật quan trọng (Cổng Tổng cục Thuế `tracuunnt.gdt.gov.vn`)
1. **SSL:** Cổng Thuế thiếu Intermediate CA → `requests` cần `verify=False`.
2. **Form `mstcn.jsp`:** Ô `cmt` bị ẩn (`display:none`); số CCCD/MST cá nhân được gửi qua trường `mst` kèm `cm="cm"`.
3. **CAPTCHA & F5 BIG-IP:**
   - Ảnh `captcha.png?uid=` có nền trong suốt RGBA → phải ghép lên nền trắng RGB `(255, 255, 255)` trước khi đưa vào `ddddocr`.
   - Không gọi `GET mstcn.jsp` thừa trước khi lấy CAPTCHA để tránh F5 đổi node `JSESSIONID` hoặc rate-limit; giữ độ trễ tối thiểu `2.3s` (`MIN_CAPTCHA_SOLVE_SECONDS`) trước khi `POST`.
4. **Nhiều bản ghi cho cùng 1 CCCD:** Nếu Cổng Thuế trả về nhiều dòng (VD: có MST cũ đã đóng và MST mới đang hoạt động), `scraper.py` ưu tiên dòng có trạng thái `đang hoạt động`.
5. **Cột `Ngày cập nhật gần nhất`:** Lấy từ `mstdn.jsp` (doanh nghiệp/hộ kinh doanh) nếu có; với cá nhân `mstcn.jsp` không trả về trường ngày nên để trống.

## 3. Môi trường Python & Chạy thử
- Python hiện tại trên máy: `C:\Users\WELV\AppData\Local\Python\pythoncore-3.14-64\python.exe`
- Chạy Desktop App: `python main.py`
- Chạy Web App: `python web_app.py` (mở `http://127.0.0.1:8000`)
