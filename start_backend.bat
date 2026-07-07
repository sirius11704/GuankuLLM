@echo off
title GuankuLLM Backend
cd /d "%~dp0"
call .venv\Scripts\activate
set PYTHONPATH=%~dp0backend
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
pause
