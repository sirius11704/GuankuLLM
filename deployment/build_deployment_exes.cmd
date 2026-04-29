@echo off
chcp 65001 >nul
set "PS1=%~dp0build_deployment_exes.ps1"
powershell -NoProfile -ExecutionPolicy Bypass -File "%PS1%"
if errorlevel 1 ( pause & exit /b 1 )
echo.
pause
