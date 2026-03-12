@echo off
setlocal

echo === YT-Downloader Installer ===
echo.

:: Check for Python
where python >nul 2>nul
if %ERRORLEVEL% neq 0 (
    echo [ERROR] Python is not installed or not in PATH.
    echo   Download it from: https://www.python.org/downloads/
    echo   Make sure to check "Add Python to PATH" during installation.
    exit /b 1
)

:: Check for ffmpeg
where ffmpeg >nul 2>nul
if %ERRORLEVEL% neq 0 (
    echo [WARNING] ffmpeg is not installed. It is required for MP3 conversion and best quality MP4.
    echo   Download it from: https://ffmpeg.org/download.html
    echo.
)

:: Create virtual environment
echo [*] Creating virtual environment...
python -m venv venv

:: Activate and install dependencies
echo [*] Installing dependencies...
call venv\Scripts\activate.bat
python -m pip install --upgrade pip -q
pip install -r requirements.txt -q

echo.
echo [OK] Installation complete!
echo.
echo Usage:
echo   venv\Scripts\activate.bat
echo   python downloader.py
echo.
echo Or simply run:
echo   run.bat
