@echo off
cd /d "%~dp0"
chcp 65001 >nul
".venv\Scripts\python.exe" -E -s -S -X utf8 -u steam_watch.py
pause
