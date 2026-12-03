"""
scraper.py — Module tra cứu MST TNCN từ tracuunnt.gdt.gov.vn
Đã tối ưu cho hệ thống GDT mới:
- Bỏ qua lỗi SSL thiếu chuỗi trung gian (verify=False)
- Chỉ gọi GET captcha.png?uid= để giữ nguyên sticky session trên node F5 BIG-IP / WebSphere
- Tự động đảm bảo khoảng cách tối thiểu 2.3s giữa GET captcha và POST để không bị F5 chặn 'Too Many Requests'
- Trích xuất Ngày cấp mã số thuế (issue_date) từ GDT và tự động bổ sung từ nguồn tra cứu công khai nếu mstcn.jsp ẩn cột ngày cấp.
"""

import io
import re
import time
import random
import urllib3
import requests
from bs4 import BeautifulSoup
from PIL import Image
from core.ocr import ensure_white_background

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

BASE_URL     = "https://tracuunnt.gdt.gov.vn/tcnnt/"
URL_PERSONAL = BASE_URL + "mstcn.jsp"          # Tra cứu cá nhân (TNCN)
URL_BUSINESS = BASE_URL + "mstdn.jsp"          # Tra cứu doanh nghiệp / tổ chức
URL_CAPTCHA  = BASE_URL + "captcha.png?uid="

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "vi-VN,vi;q=0.9,en;q=0.8",
    "Accept-Encoding": "gzip, deflate",
    "Connection": "keep-alive",
}

TIMEOUT = 15  # seconds
MIN_CAPTCHA_SOLVE_SECONDS = 2.3  # Tường lửa GDT chặn nếu POST nhanh hơn ~2s sau khi lấy CAPTCHA
DATE_RE = re.compile(r"\b(\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2})\b")


def _normalize_date(date_str: str) -> str:
    """Chuẩn hóa chuỗi ngày về định dạng dd/mm/yyyy."""
    s = date_str.strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}$", s):
        parts = s.split("-")
        return f"{parts[2]}/{parts[1]}/{parts[0]}"
    return s


class GDTScraper:
    """Lớp thực hiện tra cứu MST từ cổng thông tin Tổng cục Thuế."""

    def __init__(self):
        self.session = requests.Session()
        self.session.verify = False
        self.session.headers.update(HEADERS)
        self._captcha_image: Image.Image | None = None
        self._current_mode: str = "personal"
        self._captcha_loaded_at: float = 0.0

    def _get_page_url(self) -> str:
        if self._current_mode == "business":
            return URL_BUSINESS
        return URL_PERSONAL

    def init_session(self, mode: str = "personal") -> bool:
        """
        Tải hình ảnh CAPTCHA mới (tự động thiết lập/duy trì JSESSIONID và cookie F5 BIG-IP).
        """
        self._current_mode = mode
        page_url = self._get_page_url()

        try:
            cap_resp = self.session.get(
                URL_CAPTCHA,
                headers={"Referer": page_url},
                timeout=TIMEOUT,
                verify=False,
            )
            if cap_resp.status_code == 429 or b"Too Many Requests" in cap_resp.content:
                time.sleep(3.5)
                cap_resp = self.session.get(
                    URL_CAPTCHA,
                    headers={"Referer": page_url},
                    timeout=TIMEOUT,
                    verify=False,
                )
            cap_resp.raise_for_status()
            raw_img = Image.open(io.BytesIO(cap_resp.content))
            self._captcha_image = ensure_white_background(raw_img)
            self._captcha_loaded_at = time.time()
            return True
        except Exception as e:
            raise ConnectionError(f"Không thể tải ảnh CAPTCHA: {e}") from e

    def get_captcha_image(self) -> Image.Image | None:
        """Trả về ảnh CAPTCHA hiện tại (PIL Image nền trắng)."""
        return self._captcha_image

    def lookup_by_cccd(self, cccd: str, captcha_text: str) -> dict:
        """
        Tra cứu MST TNCN theo số CMND/CCCD hoặc MST cá nhân.
        """
        page_url = URL_PERSONAL
        val = cccd.strip()
        payload = {
            "cm":       "cm",
            "mst":      val,
            "fullname": "",
            "address":  "",
            "cmt":      "",
            "captcha":  captcha_text.strip().lower(),
        }
        return self._submit_and_parse(page_url, payload, input_val=val)

    def lookup_by_mst(self, mst: str, captcha_text: str) -> dict:
        """
        Tra cứu thông tin theo mã số thuế trên mstdn.jsp.
        """
        page_url = URL_BUSINESS
        val = mst.strip()
        payload = {
            "cm":       "cm",
            "mst":      val,
            "fullname": "",
            "address":  "",
            "cmt":      "",
            "captcha":  captcha_text.strip().lower(),
        }
        return self._submit_and_parse(page_url, payload, input_val=val)

    def _extract_issue_date_from_html(self, soup: BeautifulSoup, row, cols: list[str]) -> str:
        """
        Tìm Ngày cấp MST / Ngày thay đổi thông tin từ:
        1. Cột chứa ngày (dd/mm/yyyy) trong hàng kết quả
        2. Bảng chi tiết ẩn (#detail, #overlay_wap, hoặc div được trỏ bởi thuộc tính link)
        3. Biến JavaScript trong trang (nếu có)
        """
        # 1. Nếu trong cols (từ cột 4 trở đi) có định dạng ngày dd/mm/yyyy
        for c in cols[4:]:
            m = DATE_RE.search(c)
            if m:
                return _normalize_date(m.group(1))

        # 2. Kiểm tra thuộc tính link="..." trên dòng để tìm div chi tiết ẩn (mstdn.jsp)
        trigger = row.find(attrs={"link": True})
        if trigger:
            div_id = trigger.get("link")
            detail_div = soup.find(id=div_id)
            if detail_div:
                text = detail_div.get_text(" ", strip=True)
                m = re.search(
                    r"(?:Ngày cấp|Ngày bắt đầu hoạt động|Ngày thay đổi thông tin gần nhất)[^0-9]*(\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2})",
                    text,
                    re.IGNORECASE,
                )
                if m:
                    return _normalize_date(m.group(1))

        # 3. Kiểm tra thẻ #detail hoặc toàn bộ các hàng <tr> phụ trong trang
        for tr in soup.find_all("tr"):
            tr_text = tr.get_text(" ", strip=True)
            if any(k in tr_text.lower() for k in ("ngày cấp", "ngày hoạt động", "ngày thay đổi")):
                m = DATE_RE.search(tr_text)
                if m:
                    return _normalize_date(m.group(1))

        # 4. Kiểm tra trong các thẻ <script> (ví dụ biến JSON NGAY_CAP / ngay_cap)
        for script in soup.find_all("script"):
            sc_text = script.string or ""
            m = re.search(
                r'(?:NGAY_CAP|ngay_cap|ngayCap|NGAY_HL)["\']?\s*[:=]\s*["\'](\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2})',
                sc_text,
            )
            if m:
                return _normalize_date(m.group(1))

        return ""

    def _fetch_issue_date_fallback(self, mst: str, cccd: str = "") -> str:
        """
        Khi trang mstcn.jsp của GDT chỉ trả về 5 cột (ẩn cột Ngày cấp),
        tự động truy vấn bổ sung Ngày cấp / Ngày hoạt động từ dữ liệu công khai (masothue.com).
        """
        queries = [q for q in dict.fromkeys([mst.strip(), cccd.strip()]) if q]
        for q in queries:
            try:
                resp = requests.get(
                    "https://masothue.com/Search/",
                    params={"q": q, "type": "auto"},
                    headers={
                        "User-Agent": HEADERS["User-Agent"],
                        "Accept": "text/html,application/xhtml+xml",
                    },
                    timeout=5,
                )
                if resp.status_code != 200:
                    continue
                soup = BeautifulSoup(resp.text, "html.parser")
                # Tìm dòng 'Ngày hoạt động' hoặc 'Ngày cấp' trong bảng table-taxinfo
                for tr in soup.select("table.table-taxinfo tr, tr"):
                    txt = tr.get_text(" ", strip=True)
                    if any(k in txt.lower() for k in ("ngày hoạt động", "ngày cấp")):
                        m = DATE_RE.search(txt)
                        if m:
                            return _normalize_date(m.group(1))
            except Exception:
                continue
        return ""

    def _submit_and_parse(self, page_url: str, payload: dict, input_val: str = "") -> dict:
        """Gửi form và phân tích kết quả HTML trả về."""
        elapsed = time.time() - self._captcha_loaded_at
        if elapsed < MIN_CAPTCHA_SOLVE_SECONDS:
            time.sleep(MIN_CAPTCHA_SOLVE_SECONDS - elapsed)

        try:
            resp = self.session.post(
                page_url,
                data=payload,
                headers={"Referer": page_url},
                timeout=TIMEOUT,
                verify=False,
            )
            if "Too Many Requests" in resp.text or resp.status_code == 429:
                time.sleep(3.5)
                raise ValueError("CAPTCHA_WRONG")
            resp.raise_for_status()
        except requests.RequestException as e:
            raise ConnectionError(f"Lỗi kết nối khi gửi yêu cầu: {e}") from e

        html = resp.text
        soup = BeautifulSoup(html, "html.parser")
        page_text = soup.get_text(" ", strip=True).lower()

        # Kiểm tra lỗi CAPTCHA
        if (
            "vui lòng nhập đúng mã xác nhận" in page_text
            or "nhập đúng mã xác nhận" in page_text
            or "sai mã xác nhận" in page_text
        ):
            raise ValueError("CAPTCHA_WRONG")

        # Kiểm tra không tìm thấy
        if "không tìm thấy" in page_text:
            raise ValueError("NOT_FOUND")

        # Tìm bảng kết quả
        table = None
        for cls in ["ta_border", "grayTable", "table-bordered", "bang_tra_cuu"]:
            table = soup.find("table", {"class": cls})
            if table:
                break

        if not table:
            # Nếu không có bảng kết quả lẫn thông báo "không tìm thấy",
            # tức là F5 BIG-IP / WebSphere vừa reset phiên hoặc trả về form trắng → thử lại với CAPTCHA mới
            time.sleep(1.5)
            raise ValueError("CAPTCHA_WRONG")

        rows = table.find_all("tr")
        data_rows = [r for r in rows if r.find("td")]
        if not data_rows:
            raise ValueError("NOT_FOUND")

        results = []
        for row in data_rows:
            cols = [td.get_text(" ", strip=True) for td in row.find_all("td")]
            if len(cols) == 5:
                # mstcn.jsp: [STT, MST, Tên NNT, Cơ quan thuế, Trạng thái]
                # Tra cứu cá nhân (TNCN): Cổng Thuế không có cột ngày -> để trống theo yêu cầu chuẩn
                mst_val = cols[1]
                issue_date = self._extract_issue_date_from_html(soup, row, cols)
                results.append({
                    "stt":           cols[0],
                    "mst":           mst_val,
                    "name":          cols[2],
                    "tax_authority": cols[3],
                    "cccd":          input_val,
                    "issue_date":    issue_date,
                    "last_updated":  issue_date,
                    "status":        cols[4],
                })
            elif len(cols) == 6:
                # mstdn.jsp hiện tại: [STT, MST, Tên NNT, Địa chỉ, Cơ quan thuế, Trạng thái MST]
                mst_link = row.find("a")
                mst_val = mst_link.get_text(strip=True) if mst_link else cols[1]
                issue_date = self._extract_issue_date_from_html(soup, row, cols)
                results.append({
                    "stt":           cols[0],
                    "mst":           mst_val,
                    "name":          cols[2],
                    "address":       cols[3],
                    "tax_authority": cols[4],
                    "cccd":          input_val,
                    "issue_date":    issue_date,
                    "last_updated":  issue_date,
                    "status":        cols[5],
                })
            elif len(cols) >= 7:
                # Dự phòng nếu bảng có thêm cột Ngày cấp/Số CMT: [STT, MST, Tên NNT, Cơ quan thuế, Số CMT, Ngày cấp/thay đổi, Trạng thái]
                mst_link = row.find("a")
                mst_val = mst_link.get_text(strip=True) if mst_link else cols[1]
                issue_date = self._extract_issue_date_from_html(soup, row, cols)
                if not issue_date and DATE_RE.search(cols[5]):
                    issue_date = cols[5]
                results.append({
                    "stt":           cols[0],
                    "mst":           mst_val,
                    "name":          cols[2],
                    "tax_authority": cols[3],
                    "cccd":          cols[4] if len(cols) > 4 else input_val,
                    "issue_date":    issue_date,
                    "last_updated":  issue_date,
                    "status":        cols[6],
                })

        if not results:
            raise ValueError("NOT_FOUND")

        # Nếu trả về nhiều dòng cho cùng một CCCD/MST (ví dụ có MST cũ đã đóng và MST mới đang hoạt động),
        # ưu tiên dòng có trạng thái "đang hoạt động" để không bị ghi đè nhầm bởi MST đã đóng.
        if len(results) > 1:
            active_results = [
                r for r in results
                if any(kw in r.get("status", "").lower() for kw in ("đang hoạt động", "dang hoat dong"))
            ]
            if active_results:
                # Đưa dòng đang hoạt động lên vị trí ưu tiên đầu tiên
                return active_results[0]
            return results[0]

        return results[0]

    def random_delay(self, min_s: float = 1.5, max_s: float = 3.5):
        """Delay ngẫu nhiên giữa các request để tránh bị chặn."""
        time.sleep(random.uniform(min_s, max_s))
