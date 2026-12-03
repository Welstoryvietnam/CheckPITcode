"""
worker.py — QThread worker để tra cứu hàng loạt không block UI.
"""

from PyQt6.QtCore import QThread, pyqtSignal
from core.scraper import GDTScraper
from core.ocr import solve_captcha, is_ocr_available


class LookupWorker(QThread):
    """
    Worker thread thực hiện tra cứu tuần tự từng mã.

    Signals:
      result(index, data_dict)         — tra cứu thành công
      error(index, error_code)         — lỗi (CAPTCHA_WRONG, NOT_FOUND, CONNECTION,...)
      need_captcha(index, ocr_text,    — cần người dùng xác nhận/nhập CAPTCHA
                   ocr_confidence)
      progress(done, total)            — cập nhật tiến trình
      finished_all()                   — hoàn tất tất cả
      log_message(msg)                 — gửi log về UI
    """

    result       = pyqtSignal(int, dict)
    error        = pyqtSignal(int, str)
    need_captcha = pyqtSignal(int, str, float)
    progress     = pyqtSignal(int, int)
    finished_all = pyqtSignal()
    log_message  = pyqtSignal(str)

    # Số lần thử tự động bằng OCR trước khi hỏi người dùng
    MAX_AUTO_ATTEMPTS = 4

    def __init__(
        self,
        items: list[dict],
        auto_ocr: bool = True,
        ocr_threshold: float = 0.5,
        delay_min: float = 1.5,
        delay_max: float = 3.5,
        parent=None,
    ):
        super().__init__(parent)
        self.items         = items
        self.auto_ocr      = auto_ocr and is_ocr_available()
        self.ocr_threshold = ocr_threshold
        self.delay_min     = delay_min
        self.delay_max     = delay_max
        self.scraper       = GDTScraper()

        self._paused        = False
        self._stopped       = False
        self._captcha_text: str | None = None
        self._captcha_ready = False
        self._user_skipped  = False

    # ── Điều khiển từ UI ──────────────────────────────────────

    def stop(self):
        self._stopped = True

    def pause(self):
        self._paused = True

    def resume(self):
        self._paused = False

    def provide_captcha(self, text: str, skipped: bool = False):
        """UI thread gọi sau khi người dùng nhập/xác nhận CAPTCHA."""
        self._captcha_text  = text
        self._user_skipped  = skipped
        self._captcha_ready = True

    def get_captcha_image(self):
        return self.scraper.get_captcha_image()

    # ── Main loop ─────────────────────────────────────────────

    def run(self):
        total = len(self.items)
        i     = 0

        while i < total and not self._stopped:
            while self._paused and not self._stopped:
                self.msleep(200)
            if self._stopped:
                break

            item = self.items[i]
            idx  = item["index"]
            typ  = item["type"]
            val  = item["value"]
            fallback_to_personal = (typ in ("both", "mst"))
            mode = "personal" if typ == "cccd" else "business"

            auto_attempts = 0
            while not self._stopped:
                # 1. Tải ảnh CAPTCHA mới
                try:
                    self.scraper.init_session(mode=mode)
                except ConnectionError as e:
                    self.error.emit(idx, f"CONNECTION:{e}")
                    break

                captcha_img  = self.scraper.get_captcha_image()
                captcha_text = ""

                # 2. Giải CAPTCHA bằng OCR hoặc hỏi người dùng
                if self.auto_ocr and auto_attempts < self.MAX_AUTO_ATTEMPTS and captcha_img is not None:
                    auto_attempts += 1
                    ocr_text, confidence = solve_captcha(captcha_img)
                    label = "🤖 OCR" if auto_attempts == 1 else f"🤖 OCR lại (lần {auto_attempts})"
                    self.log_message.emit(
                        f"{label} [{val}]: '{ocr_text}' (confidence={confidence:.0%})"
                    )
                    if ocr_text and confidence >= self.ocr_threshold:
                        captcha_text = ocr_text
                    else:
                        # Dưới ngưỡng tin cậy → hỏi người dùng kèm gợi ý
                        self._request_captcha_from_user(idx, ocr_text, confidence)
                        if self._stopped:
                            break
                        if self._user_skipped:
                            self.error.emit(idx, "USER_SKIPPED")
                            break
                        captcha_text = self._captcha_text or ""
                else:
                    # Tắt OCR hoặc đã hết lượt tự động → hỏi người dùng
                    hint_txt, hint_conf = solve_captcha(captcha_img) if (self.auto_ocr and captcha_img) else ("", 0.0)
                    self._request_captcha_from_user(idx, hint_txt, hint_conf)
                    if self._stopped:
                        break
                    if self._user_skipped:
                        self.error.emit(idx, "USER_SKIPPED")
                        break
                    captcha_text = self._captcha_text or ""

                # 3. Gửi yêu cầu tra cứu (GDTScraper tự chờ đủ 2.3s từ lúc lấy CAPTCHA)
                try:
                    data = self._do_lookup(typ, val, captcha_text)
                    if isinstance(data, list):
                        data = data[0]
                    self.result.emit(idx, data)
                    break

                except ValueError as e:
                    code = str(e)
                    if code == "CAPTCHA_WRONG":
                        if self.auto_ocr and auto_attempts < self.MAX_AUTO_ATTEMPTS:
                            self.log_message.emit(
                                f"⚠️ [{val}] Sai CAPTCHA (lần {auto_attempts}), đang tải ảnh mới..."
                            )
                        else:
                            self.error.emit(idx, "CAPTCHA_WRONG")
                        self.msleep(2000)
                        continue
                    elif code == "NOT_FOUND" and fallback_to_personal:
                        fallback_to_personal = False
                        typ = "cccd"
                        mode = "personal"
                        auto_attempts = 0
                        self.log_message.emit(
                            f"🔄 [{val}] Không thấy trên mstdn.jsp, đang kiểm tra tiếp trên mstcn.jsp (Cá nhân)..."
                        )
                        self.msleep(1000)
                        continue
                    else:
                        self.error.emit(idx, code)
                        break

                except ConnectionError as e:
                    self.error.emit(idx, f"CONNECTION:{e}")
                    break

            i += 1
            self.progress.emit(i, total)
            if i < total and not self._stopped:
                self.scraper.random_delay(self.delay_min, self.delay_max)

        self.finished_all.emit()

    # ── Helpers ───────────────────────────────────────────────

    def _request_captcha_from_user(self, idx: int, hint: str, confidence: float):
        """Yêu cầu UI hiển thị dialog CAPTCHA."""
        self._captcha_ready = False
        self._user_skipped  = False
        self.need_captcha.emit(idx, hint, confidence)

        waited = 0
        while not self._captcha_ready and not self._stopped:
            self.msleep(200)
            waited += 200
            if waited > 120_000:
                self._user_skipped = True
                break

    def _do_lookup(self, typ: str, val: str, captcha: str) -> dict:
        if typ == "cccd":
            return self.scraper.lookup_by_cccd(val, captcha)
        else:
            return self.scraper.lookup_by_mst(val, captcha)
