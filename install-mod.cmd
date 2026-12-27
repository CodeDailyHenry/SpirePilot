@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File collector\install.ps1 -BuildIfNeeded
if errorlevel 1 goto failed
pause
exit /b 0
:failed
echo Could not install SpirePilot. Please see README.md.
pause
exit /b 1
