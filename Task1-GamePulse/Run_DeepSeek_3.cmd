@echo off
cd /d "%~dp0"
set GP_PROVIDER=deepseek
".venv\Scripts\python.exe" -u live_expanded.py
if not errorlevel 1 start "" "exports\sources\dec27\DeepSeek\Live.html"
pause
