@echo off
title Website Tracker
cd /d "%~dp0"

if not exist ".venv\Scripts\activate.bat" (
    echo Virtual environment not found, creating one...
    python -m venv .venv
)

call ".venv\Scripts\activate.bat"

echo Checking required packages...
pip install -r requirements.txt -q

echo Starting the app: http://127.0.0.1:5000
start "" cmd /c "timeout /t 3 >nul & start http://127.0.0.1:5000"

python app.py

echo.
echo The app has stopped.
pause
