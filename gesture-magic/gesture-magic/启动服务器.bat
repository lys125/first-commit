@echo off
chcp 65001 >nul 2>&1
cd /d "%~dp0"

set URL=http://localhost:8000
set PY=C:\Users\admin\.workbuddy\binaries\python\versions\3.13.12\python.exe

if not exist "%PY%" (
    echo [ERROR] Python not found: %PY%
    echo Please check WorkBuddy binaries folder.
    pause
    exit /b 1
)

echo ============================================
echo   Gesture Magic - Local Server Launcher
echo ============================================
echo.

REM Check if port 8000 is already taken
netstat -ano | findstr ":8000 " >nul
if not errorlevel 1 (
    echo [TIP] Port 8000 already in use - server may be running.
    echo       Opening browser: %URL%
    start "" "%URL%"
    timeout /t 5 >nul
    exit /b 0
)

echo [Python] %PY%
echo [URL]    %URL%
echo [Stop]   Close this window to stop the server.
echo.

start "" "%URL%"
"%PY%" -m http.server 8000 --bind 127.0.0.1