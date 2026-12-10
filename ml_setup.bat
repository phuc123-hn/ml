@echo off
title ML setup
cd /d "%~dp0"
if exist "%~dp0tools\ml_tools.ps1" (set "TOOL=%~dp0tools\ml_tools.ps1") else (set "TOOL=%~dp0ml_tools.ps1")
powershell -NoProfile -ExecutionPolicy Bypass -File "%TOOL%" -Action setup
echo.
pause
