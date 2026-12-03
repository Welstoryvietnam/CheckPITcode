@echo off
chcp 65001 >nul
title Cai dat He thong Quan ly & Tra cuu MST TNCN v3.0 - Welstory Vietnam
echo ============================================================
echo   CAI DAT HE THONG QUAN LY & TRA CUU MST TNCN v3.0
echo   Phat trien: thang88.tran  ^|  Welstory Vietnam
echo ============================================================
echo.

set "SRC_DIR=%~dp0MSTSystem_v3"
set "DEST_DIR=%LOCALAPPDATA%\Programs\MSTSystem_v3"

if not exist "%SRC_DIR%\MSTSystem_v3.exe" (
    echo [LOI] Khong tim thay thu muc MSTSystem_v3!
    echo Vui long giai nen toan bo file ZIP truoc khi chay Cai_Dat_v3.bat.
    pause
    exit /b 1
)

echo [1/3] Dang tat phien ban cu (neu dang chay)...
taskkill /F /IM MSTSystem_v3.exe >nul 2>&1

echo [2/3] Dang cai dat phan mem vao: %DEST_DIR% ...
if not exist "%DEST_DIR%" mkdir "%DEST_DIR%"
xcopy "%SRC_DIR%\*" "%DEST_DIR%\" /E /I /Y /Q >nul

echo [3/3] Dang tao bieu tuong tren Desktop va Start Menu...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ws = New-Object -ComObject WScript.Shell; " ^
  "$s1 = $ws.CreateShortcut([Environment]::GetFolderPath('Desktop') + '\He thong MST TNCN v3.0.lnk'); " ^
  "$s1.TargetPath = '%DEST_DIR%\MSTSystem_v3.exe'; " ^
  "$s1.WorkingDirectory = '%DEST_DIR%'; " ^
  "$s1.IconLocation = '%DEST_DIR%\_internal\assets\app.ico'; " ^
  "$s1.Description = 'He thong Quan ly & Tra cuu MST TNCN v3.0'; " ^
  "$s1.Save(); " ^
  "$sm = [Environment]::GetFolderPath('Programs') + '\He thong MST TNCN v3.0.lnk'; " ^
  "$s2 = $ws.CreateShortcut($sm); " ^
  "$s2.TargetPath = '%DEST_DIR%\MSTSystem_v3.exe'; " ^
  "$s2.WorkingDirectory = '%DEST_DIR%'; " ^
  "$s2.IconLocation = '%DEST_DIR%\_internal\assets\app.ico'; " ^
  "$s2.Save()"

echo.
echo ============================================================
echo   CAI DAT THANH CONG!
echo   Tai khoan mac dinh: admin / admin123
echo ============================================================
echo.
start "" "%DEST_DIR%\MSTSystem_v3.exe"
pause
