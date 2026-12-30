@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" desk.py
if errorlevel 1 pause
