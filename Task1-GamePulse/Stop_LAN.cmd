@echo off
cd /d "%~dp0"
if not exist exports mkdir exports
echo stop>exports\lan.stop
echo Stop requested.
