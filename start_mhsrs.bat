@echo off
title MHSRS - Mental Health Severity Routing System

echo ============================================
echo   MHSRS - Mental Health Support System
echo ============================================
echo.

cd /d "%~dp0"

:: Check if node_modules exists for frontend
if not exist "web\frontend\node_modules" (
    echo [SETUP] Installing frontend dependencies...
    cd web\frontend
    call npm install
    cd ..\..
    echo.
)

echo [INFO] Starting Backend API on http://127.0.0.1:8000
echo [INFO] Starting Frontend on http://localhost:5173
echo.
echo [TIP] API Docs: http://127.0.0.1:8000/docs
echo [TIP] Press Ctrl+C in each window to stop
echo.

:: Start Backend in new window (simplified: main.py at web/backend root)
start "MHSRS Backend" cmd /k "cd /d "%~dp0web\backend" && ..\..\.venv\Scripts\uvicorn.exe main:app --host 127.0.0.1 --port 8000"

:: Wait a moment for backend to start
timeout /t 3 /nobreak > nul

:: Start Frontend in new window
start "MHSRS Frontend" cmd /k "cd /d "%~dp0web\frontend" && npm run dev"

:: Wait and open browser
timeout /t 5 /nobreak > nul
start http://localhost:5173

echo.
echo [SUCCESS] Both servers are starting...
echo [INFO] Browser will open automatically
echo.
echo Close this window or press any key to exit this launcher.
echo The servers will continue running in their own windows.
pause > nul
