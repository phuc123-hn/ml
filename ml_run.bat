@echo off
title ML local test UI
cd /d "%~dp0"
if exist "%~dp0tools\ml_tools.ps1" (set "TOOL=%~dp0tools\ml_tools.ps1") else (set "TOOL=%~dp0ml_tools.ps1")
powershell -NoProfile -ExecutionPolicy Bypass -File "%TOOL%" -Action run
echo.
pause
