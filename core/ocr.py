"""
ocr.py — Tự động nhận dạng mã CAPTCHA từ ảnh cổng thuế GDT.

Dùng ddddocr (thư viện chuyên giải CAPTCHA) + xử lý kênh Alpha (nền trong suốt → nền trắng).
Fallback về chuỗi rỗng nếu thư viện không khả dụng.
"""

import io
import re
import logging
from PIL import Image

logger = logging.getLogger(__name__)

# Khởi tạo ddddocr một lần duy nhất
_ocr_instance = None
_ocr_available = False


def _init_ocr():
    global _ocr_instance, _ocr_available
    if _ocr_instance is not None:
        return
    try:
        import ddddocr
        _ocr_instance = ddddocr.DdddOcr(show_ad=False)
        _ocr_available = True
        logger.info("ddddocr đã khởi tạo thành công")
    except ImportError:
        logger.warning("ddddocr không được cài đặt — OCR tự động không khả dụng")
        _ocr_available = False
    except Exception as e:
        logger.warning(f"ddddocr khởi tạo thất bại: {e}")
        _ocr_available = False


def is_ocr_available() -> bool:
    """Kiểm tra OCR có sẵn sàng không."""
    _init_ocr()
    return _ocr_available


def ensure_white_background(image: Image.Image) -> Image.Image:
    """
    Ảnh CAPTCHA của GDT là PNG nền trong suốt (RGBA) với chữ đen.
    Nếu không trải lên nền trắng trước khi chuyển sang RGB/Grayscale,
    nền trong suốt (0,0,0,0) sẽ biến thành màu đen trùng màu chữ.
    """
    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (255, 255, 255))
        bg.paste(rgba, mask=rgba.split()[3])
        return bg
    return image.convert("RGB")


def solve_captcha(image: Image.Image) -> tuple[str, float]:
    """
    Giải CAPTCHA từ ảnh PIL Image.

    Returns:
        (text, confidence): text là chuỗi ký tự nhận dạng được (chữ thường),
                            confidence là độ tin cậy 0.0–1.0
    """
    _init_ocr()

    if not _ocr_available or _ocr_instance is None:
        return "", 0.0

    try:
        # Chuyển nền trong suốt sang nền trắng
        clean_img = ensure_white_background(image)

        buf = io.BytesIO()
        clean_img.save(buf, format="PNG")
        img_bytes = buf.getvalue()

        # Nhận dạng bằng ddddocr
        result: str = _ocr_instance.classification(img_bytes)

        # Lọc chỉ giữ alphanumeric và chuyển thành chữ thường (GDT dùng chữ thường + số)
        cleaned = re.sub(r"[^A-Za-z0-9]", "", result).lower()

        if not cleaned:
            return "", 0.1

        # CAPTCHA GDT chuẩn có đúng 5 ký tự
        expected_len = 5
        len_score = 1.0 - abs(len(cleaned) - expected_len) * 0.25
        confidence = max(0.2, min(0.95, len_score))

        logger.debug(f"OCR kết quả: '{cleaned}' (confidence={confidence:.2f})")
        return cleaned, confidence

    except Exception as e:
        logger.warning(f"OCR thất bại: {e}")
        return "", 0.0
