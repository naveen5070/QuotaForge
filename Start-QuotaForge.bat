@echo off
title QuotaForge Launcher
echo Launching QuotaForge local development environment...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start-local.ps1"
if errorlevel 1 (
    echo.
    echo QuotaForge failed to start. See the error message above.
    pause
    exit /b 1
)
