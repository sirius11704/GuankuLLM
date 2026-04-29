@echo off
title GuankuLLM Launcher
color 0A

echo ==========================================
echo       GuankuLLM System Launcher
echo ==========================================
echo.

if not exist ".venv" (
    echo Error: Virtual environment not found at .venv
    echo Please run 'python -m venv .venv' and install dependencies first.
    pause
    exit /b
)

echo [1/2] Starting Backend Service...
start "GuankuLLM Backend" cmd /k "call .venv\Scripts\activate && set PYTHONPATH=%CD%\backend && uvicorn app.main:app --reload --host 0.0.0.0 --port 8000"

echo [2/2] Starting Frontend Service...
start "GuankuLLM Frontend" cmd /k "cd frontend && npm run dev"

echo.
echo ==========================================
echo System launched successfully!
echo - Backend API: http://localhost:8000/docs
echo - Frontend UI: http://localhost:5173
echo.
echo Opening browser in 3 seconds...
echo ==========================================
timeout /t 3 >nul
start http://localhost:5173
