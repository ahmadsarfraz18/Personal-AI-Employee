@echo off
REM AI Employee Scheduler - Windows Launcher
REM Place this file in the project root

echo Starting AI Employee Scheduler...
echo.

cd /d "%~dp0"

REM Check if virtual environment exists
if exist "venv\Scripts\activate.bat" (
    call venv\Scripts\activate.bat
)

REM Run scheduler
python scripts\run_ai_employee.py --mode once %*

if errorlevel 1 (
    echo.
    echo Error occurred! Check Logs\ for details.
    pause
    exit /b 1
)

echo.
echo Done!
