@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
title Video Rip Studio - Kaynaktan Baslat

if not exist "run_studio.py" (
    echo [HATA] run_studio.py bulunamadi.
    echo Bu BAT dosyasini Video Rip Studio kaynak klasorune koyun.
    pause
    exit /b 1
)

set "PYTHON=%~dp0Test\.venv\Scripts\python.exe"
if not exist "%PYTHON%" (
    echo [HATA] Test\.venv\Scripts\python.exe bulunamadi.
    echo Once test ortamini olusturun. Uygulama kaynaklari degistirilmedi.
    pause
    exit /b 1
)

echo Video Rip Studio kaynak koddan baslatiliyor...
"%PYTHON%" "%~dp0run_studio.py"
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" (
    echo.
    echo [HATA] Uygulama cikis kodu: %RC%
    echo Yukaridaki hata mesajini paylasabilirsiniz.
    pause
)
exit /b %RC%
