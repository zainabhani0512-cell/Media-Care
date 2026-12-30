@echo off
chcp 65001 >nul
cd /d "%~dp0backend"
echo This deletes backend\database.db and creates demo data.
set /p ok=Continue? (y/n): 
if /i not "%ok%"=="y" exit /b
py seed_demo.py
pause
