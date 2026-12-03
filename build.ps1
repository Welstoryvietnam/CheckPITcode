#!/usr/bin/env pwsh
<#
.SYNOPSIS
    Build script — Tạo file .exe cho ứng dụng Tra cứu MST TNCN.

.USAGE
    # Mở PowerShell trong thư mục mst-lookup, chạy:
    .\build.ps1

    # Kết quả sẽ nằm ở:
    #   dist\MSTLookup\MSTLookup.exe
#>

$ErrorActionPreference = "Stop"
$ROOT = $PSScriptRoot

Write-Host ""
Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "  BUILD: Tra cứu MST TNCN hàng loạt" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan
Write-Host ""

# ── Kiểm tra Python ──
Write-Host "[1/5] Kiểm tra Python..." -ForegroundColor Yellow
$pyver = python --version 2>&1
Write-Host "      $pyver" -ForegroundColor Gray

# ── Cài/cập nhật dependencies ──
Write-Host "[2/5] Cài đặt/cập nhật dependencies..." -ForegroundColor Yellow
python -m pip install -r "$ROOT\requirements.txt" --quiet
if ($LASTEXITCODE -ne 0) { throw "Lỗi cài đặt dependencies!" }
Write-Host "      OK" -ForegroundColor Green

# ── Xóa build cũ ──
Write-Host "[3/5] Dọn build cũ..." -ForegroundColor Yellow
if (Test-Path "$ROOT\dist") { Remove-Item "$ROOT\dist" -Recurse -Force }
if (Test-Path "$ROOT\build") { Remove-Item "$ROOT\build" -Recurse -Force }
Write-Host "      OK" -ForegroundColor Green

# ── Chạy PyInstaller ──
Write-Host "[4/5] Đang build exe (có thể mất 2-5 phút)..." -ForegroundColor Yellow
$pyinstallerExe = python -c "import sys, os; print(os.path.join(os.path.dirname(sys.executable), 'Scripts', 'pyinstaller.exe'))"
if (-not (Test-Path $pyinstallerExe)) {
    $pyinstallerExe = "pyinstaller"   # Fallback nếu đã có trong PATH
}

& $pyinstallerExe "$ROOT\mst_lookup.spec" --noconfirm --clean
if ($LASTEXITCODE -ne 0) { throw "Lỗi build PyInstaller!" }

# ── Thêm file hướng dẫn ──
Write-Host "[5/5] Tạo file hướng dẫn kèm exe..." -ForegroundColor Yellow
$readme = @"
==============================================
  Tra cứu MST TNCN hàng loạt  v2.0
  © Tổng cục Thuế Việt Nam (tracuunnt.gdt.gov.vn)
==============================================

CÁCH DÙNG:
  1. Chạy file MSTLookup.exe
  2. Nhập danh sách CMND/CCCD từ file Excel/CSV
     hoặc nhập thủ công từng mã
  3. Nhấn "Bắt đầu tra cứu"
  4. OCR sẽ tự động giải CAPTCHA khi có thể;
     nếu không chắc sẽ hiện hộp thoại để bạn xác nhận
  5. Sau khi xong, xuất kết quả ra Excel hoặc CSV

YÊU CẦU:
  - Kết nối Internet
  - Windows 10/11 64-bit
  - KHÔNG cần cài Python

LƯU Ý:
  - Lần đầu chạy có thể chậm hơn do giải nén
  - Nên đặt delay 1.5–3.5 giây để tránh bị block IP
  - Nếu bị block IP: chờ 5–10 phút rồi thử lại

HỖ TRỢ:
  Nếu gặp lỗi, kiểm tra:
  - Có kết nối Internet không?
  - Trang tracuunnt.gdt.gov.vn có hoạt động không?
"@
$readme | Out-File -FilePath "$ROOT\dist\MSTLookup\HƯỚNG_DẪN.txt" -Encoding UTF8

# ── Kết quả ──
Write-Host ""
Write-Host "==========================================" -ForegroundColor Green
Write-Host "  BUILD THÀNH CÔNG!" -ForegroundColor Green
Write-Host "==========================================" -ForegroundColor Green
Write-Host ""
Write-Host "  File exe:  dist\MSTLookup\MSTLookup.exe" -ForegroundColor White
$size = (Get-ChildItem "$ROOT\dist\MSTLookup" -Recurse | Measure-Object -Property Length -Sum).Sum
$sizeMB = [math]::Round($size / 1MB, 1)
Write-Host "  Kích thước thư mục: ~$sizeMB MB" -ForegroundColor Gray
Write-Host ""
Write-Host "  Để phân phối: nén toàn bộ thư mục dist\MSTLookup\ thành ZIP" -ForegroundColor Yellow
Write-Host ""
