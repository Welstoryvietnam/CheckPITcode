# QUY TRÌNH CHUẨN (SOP)
## HƯỚNG DẪN SỬ DỤNG WEB APP QUẢN LÝ & TRA CỨU MST TNCN (v3.0)

**Mã tài liệu:** SOP-HR-TAX-03  
**Phiên bản:** 3.0  
**Đơn vị áp dụng:** Bộ phận Nhân sự (HR), Kế toán (Payroll) & Quản trị hệ thống — Welstory Vietnam  
**Người biên soạn:** `thang88.tran`  

---

## 1. Mục đích & Phạm vi áp dụng
Tài liệu này hướng dẫn quy trình chuẩn để vận hành **Web App Quản lý & Tra cứu Mã số thuế TNCN v3.0** nhằm:
- Tra cứu hàng loạt tình trạng hoạt động MST TNCN của người lao động qua Cổng thông tin Tổng cục Thuế (`tracuunnt.gdt.gov.vn`).
- Quản lý tập trung hồ sơ thuế nhân sự, lưu lịch sử tra cứu và tự động cảnh báo khi có biến động trạng thái MST.
- Chuẩn hóa dữ liệu đăng ký MST mới (**Mẫu `05-ĐK-TH-TCT`**) để kết xuất lên HTKK / Cổng Dịch vụ công (`https://dichvucong.gov.vn/`).

---

## 2. Phân quyền người dùng trong hệ thống

| Vai trò | Quyền hạn chính |
| :--- | :--- |
| **Admin (Quản trị)** | Toàn quyền: Tra cứu, quản lý nhân sự, làm hồ sơ `05-ĐK`, tạo/khóa/xóa tài khoản và cấu hình lịch quét tự động. |
| **HR (Nhân sự)** | Thêm/sửa/import nhân sự, chạy tra cứu đối chiếu, xử lý danh sách chờ đăng ký `05-ĐK`, xuất báo cáo & chạy quét ngay. |
| **Accountant (Kế toán)** | Xem Dashboard tổng quan, lọc danh sách nhân sự, tra cứu lịch sử và xuất file báo cáo Excel/CSV *(không sửa/xóa dữ liệu nhân sự)*. |

---

## 3. Khởi động & Đăng nhập hệ thống

### 3.1. Khởi động máy chủ Web App (dành cho máy chủ / máy cài đặt)
1. Mở thư mục dự án `mst-system` và **click đúp vào file `Chay_WebApp.bat`**.
2. Giữ nguyên cửa sổ terminal màu đen đang chạy trong suốt thời gian làm việc.
3. Địa chỉ truy cập:
   - Trên máy chủ: `http://localhost:8001`
   - Từ các máy khác trong mạng LAN công ty: `http://<IP-máy-chủ>:8001` *(địa chỉ IP hiển thị ngay trên cửa sổ terminal khi khởi động)*.

### 3.2. Đăng nhập
1. Mở trình duyệt Chrome hoặc Edge, truy cập địa chỉ Web App.
2. Nhập tên đăng nhập và mật khẩu được cấp *(tài khoản mặc định ban đầu: **`admin`** / **`admin123`** — Admin cần tạo tài khoản riêng cho từng nhân viên và đổi mật khẩu mặc định)*.
3. Bấm **🔐 Đăng nhập**.

---

## 4. Hướng dẫn thao tác theo từng phân hệ (6 Tab)

### Tab 1: `📊 Dashboard` (Tổng quan & Cảnh báo)
- Theo dõi nhanh 4 chỉ số KPI: **Tổng nhân sự theo dõi**, **MST đang hoạt động**, **MST đã đóng / Ngừng hoạt động**, **Chưa kiểm tra / Cảnh báo mới**.
- Kiểm tra bảng **Thống kê theo Phòng ban** để biết tỷ lệ hoàn thành hồ sơ thuế của từng bộ phận.
- Theo dõi mục **Cảnh báo biến động trạng thái MST**: Khi hệ thống phát hiện nhân sự đổi trạng thái (VD: từ *Đang hoạt động* sang *Ngừng hoạt động*), thông báo mới sẽ hiện màu vàng nổi bật. Sau khi xử lý xong, bấm **✅ Đánh dấu đã đọc**.

---

### Tab 2: `🔍 Tra cứu hàng loạt`
1. **Cấu hình tra cứu:**
   - **Chế độ:**
     - `🔄 Tự động cả 2 cổng (mstdn.jsp + mstcn.jsp)` *(Mặc định — Khuyên dùng)*: Hệ thống tra trước ở `mstdn.jsp` (phát hiện trường hợp ngừng hoạt động `03`), nếu không thấy sẽ **tự động kiểm tra tiếp sang `mstcn.jsp` (Cá nhân)** rồi mới kết luận.
     - `Thông tin NNT TNCN (mstcn.jsp - Cá nhân)`: Chỉ tra cứu trên cổng cá nhân.
     - `Thông tin NNT (mstdn.jsp - Chung / HKD / DN)`: Tra cứu cổng chung / HKD / DN (vẫn tự động đối chiếu sang `mstcn.jsp` nếu không thấy).
   - **Tự động giải CAPTCHA (OCR):** Tick chọn để AI tự giải mã xác nhận. Ngưỡng mặc định `50%` (nếu AI không chắc chắn, popup sẽ hiện ảnh để bạn nhập tay).
   - **Lưu tự động vào Danh sách nhân sự:** Tick chọn để đồng bộ kết quả vào Database ngay khi tra cứu.
2. **Nhập danh sách cần tra cứu:**
   - **Cách 1:** Bấm **📂 Nhập Excel / CSV** và chọn file theo mẫu `Mau_Import_Tra_Cuu_Hang_Loat.xlsx` *(cột A chứa số CCCD/MST, định dạng Text)*.
   - **Cách 2:** Bấm **✏️ Nhập thủ công**, dán danh sách mỗi mã một dòng rồi bấm **Thêm vào danh sách**.
   - Nếu cần bỏ bớt dòng nhập nhầm: tick chọn dòng rồi bấm **🗑️ Xóa dòng đã chọn** (hoặc phím `Delete`).
3. **Chạy tra cứu & Xuất kết quả:**
   - Bấm **▶ Bắt đầu tra cứu** (có thể bấm **⏸ Tạm dừng** hoặc **⏹ Dừng** bất kỳ lúc nào).
   - Sau khi hoàn tất, bấm **📊 Xuất Excel (.xlsx)** hoặc **📄 Xuất CSV (.csv)** để tải báo cáo về máy.

---

### Tab 3: `👥 Quản lý nhân sự`
- **Import danh sách nhân sự chuẩn:** Bấm **📂 Import Nhân sự (Excel/CSV)** và chọn file theo mẫu `Mau_Import_Nhan_Su_v3.xlsx` (`Mã NV | Họ và tên | Số CCCD | Phòng ban`).
- **Tìm kiếm & Lọc:** Nhập CCCD/MST/Tên/Mã NV hoặc lọc theo trạng thái (`Đang hoạt động`, `Đã đóng / Ngừng hoạt động`, `Chưa kiểm tra`).
- **Đối chiếu hàng loạt:** Bấm **🔄 Đối chiếu MST ngay** để đẩy toàn bộ danh sách đang lọc sang Tab `Tra cứu hàng loạt` và kiểm tra lại trạng thái mới nhất trên Tổng cục Thuế.
- **Xuất báo cáo nhân sự:** Bấm **📊 Xuất Excel** để tải danh sách nhân sự kèm trạng thái MST hiện tại.

---

### Tab 4: `📝 Đăng ký MST mới (05-ĐK)`
Những nhân sự tra cứu ra kết quả **`Không tìm thấy (Chưa có MST)`** sẽ tự động xuất hiện tại đây.
1. **Điền thông tin Doanh nghiệp chi trả thu nhập** ở hàng trên cùng (`MST Doanh nghiệp`, `Tên công ty`, `Cơ quan thuế quản lý`).
2. **Bổ sung hồ sơ nhân sự:** Bấm nút **✏️** ở cuối mỗi dòng để nhập đầy đủ *Họ tên, Ngày sinh, Giới tính, Quốc tịch, Ngày cấp CCCD, Nơi cấp CCCD, Địa chỉ*.
3. **Kết xuất & Nộp hồ sơ lên `https://dichvucong.gov.vn/`:**
   - Tick chọn các nhân sự cần đăng ký.
   - Bấm **📊 Xuất Excel chuẩn HTKK** (để nạp bảng kê vào phần mềm HTKK) hoặc **📄 Xuất XML (05-ĐK-TH-TCT)** (để tải trực tiếp lên Cổng Dịch vụ công).
   - Bấm **🌐 Mở trên Chrome/Edge** để mở `https://dichvucong.gov.vn/`, đăng nhập tài khoản doanh nghiệp và cắm USB Token ký nộp *(nếu thao tác trực tiếp trên máy chủ Windows có cài Desktop, có thể bấm **🖥️ Mở Cửa sổ Nộp 05-ĐK (Tự động điền)**)*.
4. **Cập nhật trạng thái sau nộp:**
   - Bấm **✅ Đánh dấu Đã nộp hồ sơ** để chuyển trạng thái nhân sự sang `Đã nộp hồ sơ ĐK`.
   - Sau 1–2 ngày làm việc, bấm **🔄 Kiểm tra lại MST đã cấp** để hệ thống tra cứu lại và tự động cập nhật MST mới vào hồ sơ.

---

### Tab 5: `📜 Lịch sử tra cứu`
- Lưu vết toàn bộ lịch sử tra cứu của tất cả người dùng và tiến trình quét tự động.
- Có thể tìm theo CCCD, MST hoặc Họ tên; cột **Biến động** sẽ hiển thị nhãn **⚠️ Thay đổi** nếu trạng thái MST khác với lần tra cứu trước đó.

---

### Tab 6: `⚙️ Quản trị & Lịch tự động`
- **Cấu hình quét tự động (Admin):** Tick **Bật tự động quét định kỳ**, nhập chu kỳ lặp lại (VD: `24` giờ hoặc `168` giờ/tuần) rồi bấm **💾 Lưu cấu hình**.
- **Quét thủ công toàn bộ (Admin / HR):** Bấm **▶ Chạy quét ngay** để hệ thống tự động rà soát lại toàn bộ nhân sự trong Database.
- **Quản lý tài khoản (Admin):** Tạo tài khoản mới (`hr`, `accountant`, `admin`), khóa/mở khóa hoặc xóa tài khoản.

---

## 5. Xử lý sự cố thường gặp

| Tình huống | Nguyên nhân | Cách khắc phục |
| :--- | :--- | :--- |
| **Excel bị mất số `0` ở đầu số CCCD** | Excel tự hiểu dãy số là kiểu Number | Định dạng cột CCCD sang **Text (`@`)** trước khi dán, hoặc dùng 2 file mẫu có sẵn trong `templates/`. |
| **Không mở được `http://localhost:8001`** | Máy chủ Web App chưa được bật | Click đúp chạy file `Chay_WebApp.bat` trong thư mục `mst-system`. |
| **Popup hỏi nhập tay CAPTCHA** | Ảnh CAPTCHA nhiễu nên AI dưới ngưỡng tin cậy (`50%`) | Gõ 5 ký tự trong ảnh (chữ thường/số) rồi nhấn **Enter**. |
| **Hết phiên đăng nhập (văng ra màn hình Login)** | Token JWT hết hạn sau 24 giờ | Đăng nhập lại bằng tài khoản của bạn. |
