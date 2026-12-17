@echo off
chcp 65001 >nul
cd /d "%~dp0"
title EDDIE Assistant v7.0

if exist "EDDIEAssistant.exe" (
    start "" "EDDIEAssistant.exe"
    exit /b 0
)

set "PY_CMD="
where python >nul 2>nul
if %errorlevel%==0 set "PY_CMD=python"
if not defined PY_CMD (
    where py >nul 2>nul
    if %errorlevel%==0 set "PY_CMD=py -3"
)

if not defined PY_CMD (
    echo [LOI] Chua cai Python. Hay cai Python 3.11 (tich Add python.exe to PATH).
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    %PY_CMD% -m venv .venv
    ".venv\Scripts\pip.exe" install -r requirements_core.txt
    ".venv\Scripts\pip.exe" install PyAudio >nul 2>nul
)

".venv\Scripts\python.exe" main.py
if errorlevel 1 pause
