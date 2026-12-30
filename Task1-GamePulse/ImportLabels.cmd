@echo off
cd /d "%~dp0"
if "%~1"=="" (
  echo Drag a GP-*.json answer file onto this launcher.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" mobile_labels.py "%~1"
if errorlevel 1 goto end
choice /c YN /n /m "Save verified labels to PostgreSQL and refresh dashboards? [Y/N] "
if errorlevel 2 goto end
if errorlevel 1 ".venv\Scripts\python.exe" mobile_labels.py "%~1" --commit
:end
pause
