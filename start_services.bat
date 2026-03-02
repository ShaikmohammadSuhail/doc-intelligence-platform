@echo off
echo ==========================================
echo Doc Intelligence Platform - Start Script
echo ==========================================
echo.

:: Check if backend is already running
curl -s http://localhost:8000/v1/health >nul 2>&1
if %errorlevel% == 0 (
    echo Backend is already running on port 8000
) else (
    echo Starting FastAPI backend...
    start "Backend" cmd /k "cd /d D:\AI Document verification system\doc-intel && .\venv\Scripts\activate && python -m uvicorn app.main:app --reload --port 8000"
    echo Waiting for backend to start...
    timeout /t 5 /nobreak >nul
)

:: Check if frontend is already running
curl -s http://localhost:5173 >nul 2>&1
if %errorlevel% == 0 (
    echo Frontend is already running on port 5173
) else (
    echo Starting Vite frontend...
    start "Frontend" cmd /k "cd /d D:\AI Document verification system\doc-intel\DocVerify Web App Frontend && npm run dev"
)

echo.
echo ==========================================
echo Both services should be starting...
echo Backend:  http://localhost:8000
echo Frontend: http://localhost:5173
echo ==========================================
pause
