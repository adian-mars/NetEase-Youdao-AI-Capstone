@echo off
cd /d "%~dp0"
if "%~1"=="" (
  ".venv\Scripts\python.exe" paired.py --generate --open
) else (
  ".venv\Scripts\python.exe" paired.py --grade "%~1"
)
pause
