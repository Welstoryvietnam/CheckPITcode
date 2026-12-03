# -*- mode: python ; coding: utf-8 -*-
"""
mst_lookup.spec — PyInstaller spec để build file .exe

Build bằng lệnh:
    pyinstaller mst_lookup.spec --noconfirm
"""

import os
from pathlib import Path
import ddddocr

# ── Đường dẫn gốc project ──
ROOT = Path(SPECPATH)

# ── Thu thập tài nguyên của ddddocr (chỉ có .onnx và logo.png) ──
DDDDOCR_DIR = Path(ddddocr.__file__).parent

datas_ddddocr = []
# Thêm từng file tài nguyên ddddocr tồn tại
for pattern, ext in [
    ("*.onnx", ".onnx"),
    ("*.png",  ".png"),
    ("charsets.py", ".py"),
]:
    for f in DDDDOCR_DIR.glob(pattern):
        datas_ddddocr.append((str(f), "ddddocr"))

# Thêm toàn bộ subpackage ddddocr (dưới dạng datas để giữ cấu trúc)
datas_ddddocr.append((str(DDDDOCR_DIR), "ddddocr"))
# Thêm thư mục assets (logo + icon)
datas_ddddocr.append((str(ROOT / "assets"), "assets"))

# ── Hidden imports ──
hiddenimports = [
    # PyQt6 + WebEngine
    "PyQt6.QtCore",
    "PyQt6.QtGui",
    "PyQt6.QtWidgets",
    "PyQt6.QtWebEngineWidgets",
    "PyQt6.QtWebEngineCore",
    # Database & Auth & Scheduler
    "sqlalchemy",
    "sqlalchemy.dialects.sqlite",
    "bcrypt",
    "jwt",
    "apscheduler",
    # requests / networking
    "requests",
    "urllib3",
    "charset_normalizer",
    "certifi",
    "idna",
    # HTML parsing
    "bs4",
    "soupsieve",
    # Excel
    "openpyxl",
    "openpyxl.styles",
    "openpyxl.utils",
    "et_xmlfile",
    # Image
    "PIL",
    "PIL.Image",
    "PIL.ImageFilter",
    "PIL.ImageEnhance",
    "PIL.ImageOps",
    # OCR
    "ddddocr",
    "ddddocr.core",
    "ddddocr.core.ocr_engine",
    "ddddocr.core.detection_engine",
    "ddddocr.models",
    "ddddocr.models.model_loader",
    "ddddocr.models.charset_manager",
    "ddddocr.preprocessing",
    "ddddocr.utils",
    "ddddocr.compat",
    "ddddocr.compat.v1",
    # ONNX Runtime
    "onnxruntime",
    "onnxruntime.capi._pydll_init",
    # OpenCV
    "cv2",
    # Numpy
    "numpy",
    "numpy.core",
    "numpy.lib",
]

a = Analysis(
    [str(ROOT / "desktop_main.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas_ddddocr,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter", "_tkinter",
        "matplotlib", "scipy", "pandas",
        "jupyter", "IPython",
        "test", "unittest",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=None,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=None)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="MSTSystem_v3",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,          # Không hiện cửa sổ console đen
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ROOT / "assets" / "app.ico"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="MSTSystem_v3",
)
