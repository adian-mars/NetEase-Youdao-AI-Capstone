@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" cross_platform.py %*
if errorlevel 1 (
  pause
  exit /b 1
)
start "" "exports\sources\CrossPlatform.html"
