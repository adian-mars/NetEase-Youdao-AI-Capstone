@echo off
cd /d "%~dp0"
setlocal
set "GP_NET="
for /f "delims=" %%i in ('powershell.exe -NoProfile -Command "foreach($a in [Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces()){if($a.OperationalStatus -eq 'Up' -and $a.NetworkInterfaceType -eq 'Wireless80211' -and $a.GetIPProperties().GatewayAddresses.Count){foreach($u in $a.GetIPProperties().UnicastAddresses){if($u.Address.AddressFamily -eq 'InterNetwork'){Write-Output ($u.Address.ToString()+'/'+$u.PrefixLength);exit}}}}"') do set "GP_NET=%%i"
if not defined GP_NET (
 echo No active WLAN. Connect to private Wi-Fi and try again.
 pause
 exit /b 1
)
if exist ".venv\Scripts\python.exe" (
 ".venv\Scripts\python.exe" -I -S lan_demo.py "%GP_NET%"
) else (
 python -I -S lan_demo.py "%GP_NET%"
)
if errorlevel 1 pause
