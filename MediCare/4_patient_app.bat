@echo off
cd /d "%~dp0desktop"
py run_patient_app.py
if errorlevel 1 pause
