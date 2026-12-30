@echo off
cd /d "%~dp0desktop"
py run_caregiver_app.py
if errorlevel 1 pause
