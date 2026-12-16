@echo off
chcp 65001 >nul
cd /d "%~dp0"
title EDDIE Assistant v5 - Tao Bo Cai Dat Windows (Setup.exe)

echo ============================================================
echo   EDDIE ASSISTANT v5 - DONG GOI BO CAI DAT WINDOWS CHUYEN NGHIEP
echo ============================================================
echo.

set "PY_CMD="
where python >nul 2>nul
if %errorlevel%==0 set "PY_CMD=python"
if not defined PY_CMD (
    where py >nul 2>nul
    if %errorlevel%==0 set "PY_CMD=py -3"
)

if not defined PY_CMD (
    echo [LOI] May tinh chua cai Python 3.11!
    echo Hay tai tai https://www.python.org/downloads/ (nho tich Add python.exe to PATH).
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/5] Dang tao moi truong Python (.venv)...
    %PY_CMD% -m venv .venv
)

echo [2/5] Dang tai thu vien va font chu Montserrat...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul 2>nul
".venv\Scripts\pip.exe" install -r requirements_core.txt pyinstaller
".venv\Scripts\pip.exe" install PyAudio >nul 2>nul

if not exist "assets\fonts" mkdir "assets\fonts"
powershell -NoProfile -Command "try { Invoke-WebRequest -Uri 'https://raw.githubusercontent.com/google/fonts/main/ofl/montserrat/Montserrat%5Bwght%5D.ttf' -OutFile 'assets\fonts\Montserrat-Regular.ttf' -UseBasicParsing } catch {}" >nul 2>nul

echo [3/5] Dang bien dich EDDIEAssistant.exe...
".venv\Scripts\pyinstaller.exe" --noconfirm --clean --onefile --windowed --name "EDDIEAssistant" --collect-all customtkinter --collect-all edge_tts --add-data "assets;assets" --hidden-import=pystray --hidden-import=PIL._tkinter_finder --hidden-import=pyttsx3.drivers --hidden-import=pyttsx3.drivers.sapi5 main.py
if errorlevel 1 (
    echo [LOI] Bien dich .EXE that bai.
    pause
    exit /b 1
)

copy /Y "dist\EDDIEAssistant.exe" "EDDIEAssistant.exe" >nul

echo [4/5] Dang tim trinh tao bo cai dat Inno Setup (ISCC.exe)...
set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LocalAppData%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LocalAppData%\Programs\Inno Setup 6\ISCC.exe"

if not defined ISCC (
    echo Dang tu dong cai Inno Setup 6 qua winget...
    winget install -e --id JRSoftware.InnoSetup --silent --accept-package-agreements --accept-source-agreements >nul 2>nul
    if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
    if exist "%LocalAppData%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LocalAppData%\Programs\Inno Setup 6\ISCC.exe"
)

if defined ISCC (
    echo [5/5] Dang dong goi bo cai dat EDDIEAssistant_Setup.exe...
    "%ISCC%" installer.iss
    if exist "installer_out\EDDIEAssistant_Setup.exe" (
        copy /Y "installer_out\EDDIEAssistant_Setup.exe" "EDDIEAssistant_Setup.exe" >nul
        echo.
        echo ============================================================
        echo   THANH CONG! Da tao xong bo cai dat: EDDIEAssistant_Setup.exe
        echo   Hay nhap dup EDDIEAssistant_Setup.exe de cai vao Windows!
        echo ============================================================
    )
) else (
    echo [Thong bao] Chua co Inno Setup tren may nen chi tao file EDDIEAssistant.exe.
    echo Ban co the tai len GitHub Actions de tu dong xuat EDDIEAssistant_Setup.exe!
)
echo.
pause
