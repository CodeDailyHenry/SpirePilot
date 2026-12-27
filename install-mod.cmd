@echo off
setlocal
cd /d "%~dp0"
if not exist build\SpirePilot.jar (
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File collector\build.ps1
    if errorlevel 1 goto failed
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File collector\install.ps1
if errorlevel 1 goto failed
pause
exit /b 0
:failed
echo Could not install SpirePilot. Please see README.md.
pause
exit /b 1
