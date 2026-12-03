@echo off
chcp 65001 >nul
title Web App: Hệ thống Quản lý & Tra cứu MST TNCN v3.0 - thang88.tran
cd /d "C:\Users\WELV\.gemini\antigravity\scratch\mst-system"

start "" http://localhost:8001
"C:\Users\WELV\AppData\Local\Python\pythoncore-3.14-64\python.exe" web_app.py
pause
