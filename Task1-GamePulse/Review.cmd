@echo off
cd /d "%~dp0"
echo GamePulse - http://127.0.0.1:8765/cases
".venv\Scripts\python.exe" review_app.py
if errorlevel 1 pause
