@echo off
setlocal
cd /d "%~dp0"
if exist "dist\v0.2.0\SpirePilot\SpirePilot.exe" (
    start "" "dist\v0.2.0\SpirePilot\SpirePilot.exe" %*
    exit /b 0
)
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -c "import PySide6.QtSvg" 2>nul
if errorlevel 1 (
    ".venv\Scripts\python.exe" -m pip install --no-cache-dir -r requirements.txt
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -X utf8 -m spirepilot %*
if errorlevel 1 goto failed
exit /b 0
:failed
echo Failed to launch SpirePilot. Check Python 3.11 and requirements.txt.
pause
exit /b 1
