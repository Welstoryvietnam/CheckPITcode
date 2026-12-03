@echo off
chcp 65001 >nul
title Cài đặt Tra cứu MST TNCN hàng loạt v2.0

echo ========================================================
echo   CÀI ĐẶT: TRA CỨU MST TNCN HÀNG LOẠT v2.0
echo ========================================================
echo.

set "SRC_DIR=%~dp0"
set "DEST_DIR=%LOCALAPPDATA%\Programs\MSTLookup"

echo [1/3] Đang sao chép tập tin vào hệ thống...
taskkill /F /IM MSTLookup.exe >nul 2>&1
if exist "%DEST_DIR%" rmdir /S /Q "%DEST_DIR%"
xcopy "%SRC_DIR%*" "%DEST_DIR%\" /E /I /H /Y >nul

echo [2/3] Đang tạo biểu tượng ngoài Desktop và Start Menu...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$WshShell = New-Object -ComObject WScript.Shell; " ^
  "$desktop = [Environment]::GetFolderPath('Desktop'); " ^
  "$s1 = $WshShell.CreateShortcut(\"$desktop\Tra cuu MST TNCN.lnk\"); " ^
  "$s1.TargetPath = \"$env:LOCALAPPDATA\Programs\MSTLookup\MSTLookup.exe\"; " ^
  "$s1.IconLocation = \"$env:LOCALAPPDATA\Programs\MSTLookup\_internal\assets\app.ico\"; " ^
  "$s1.WorkingDirectory = \"$env:LOCALAPPDATA\Programs\MSTLookup\"; " ^
  "$s1.Save(); " ^
  "$startMenu = [Environment]::GetFolderPath('Programs'); " ^
  "$s2 = $WshShell.CreateShortcut(\"$startMenu\Tra cuu MST TNCN.lnk\"); " ^
  "$s2.TargetPath = \"$env:LOCALAPPDATA\Programs\MSTLookup\MSTLookup.exe\"; " ^
  "$s2.IconLocation = \"$env:LOCALAPPDATA\Programs\MSTLookup\_internal\assets\app.ico\"; " ^
  "$s2.WorkingDirectory = \"$env:LOCALAPPDATA\Programs\MSTLookup\"; " ^
  "$s2.Save()"

echo [3/3] Đang khởi động ứng dụng...
start "" "%DEST_DIR%\MSTLookup.exe"

echo.
echo ========================================================
echo   CÀI ĐẶT HOÀN TẤT!
echo   Biểu tượng 'Tra cuu MST TNCN' đã được tạo trên Desktop.
echo ========================================================
timeout /t 4
