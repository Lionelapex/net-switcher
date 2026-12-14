@echo off
REM One-click setup for anyone cloning NetSwitcher from GitHub:
REM 1. Installs Python dependencies
REM 2. Builds standalone NetSwitcher.exe
REM 3. Creates Desktop and Start Menu shortcuts
cd /d "%~dp0"
echo Installing Python requirements...
python -m pip install -r requirements.txt
if errorlevel 1 (
    echo Failed to install requirements. Make sure Python 3.10+ is installed and on PATH.
    pause
    exit /b 1
)
echo Building NetSwitcher.exe...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build_exe.ps1"
if errorlevel 1 (
    echo Build failed.
    pause
    exit /b 1
)
echo Creating Desktop and Start Menu shortcuts...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install_shortcuts.ps1"
echo.
echo Done! You can now launch NetSwitcher from your Desktop shortcut.
pause
