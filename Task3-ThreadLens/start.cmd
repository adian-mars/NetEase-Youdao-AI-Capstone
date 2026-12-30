@echo off
cd /d "%~dp0"
python local_key.py status | findstr /C:"True" >nul
if errorlevel 1 python local_key.py setup
python server.py
pause
