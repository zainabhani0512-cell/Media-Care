@echo off
chcp 65001 >nul
cd /d "%~dp0backend"
echo MediCare server: http://127.0.0.1:8000   (keep this window open)
py main.py
pause
