@echo off
REM One-time installer
cd /d "%~dp0"
echo Installing Python dependencies...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if errorlevel 1 (
    echo.
    echo Install failed. Check the messages above.
    pause
    exit /b 1
)
echo.
echo Done. Double-click run.bat to start Biddut Monitor.
pause
