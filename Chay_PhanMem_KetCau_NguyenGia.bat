@echo off
chcp 65001 >nul
title Phan mem Thiet ke Ket cau & BOQ Nha pho - Nguyen Gia
cd /d "%~dp0"

echo ========================================================================
echo   CTY TNHH THIET KE VA THI CONG XAY DUNG NGUYEN GIA
echo   Phan mem Thiet ke Ket cau & BOQ Nha pho (TCVN 5574:2018 / 2737:2023)
echo ========================================================================
echo.

set "PY_EXE="
if exist "%~dp0venv\Scripts\python.exe" set "PY_EXE=%~dp0venv\Scripts\python.exe"
if "%PY_EXE%"=="" if exist "%~dp0.venv\Scripts\python.exe" set "PY_EXE=%~dp0.venv\Scripts\python.exe"
if "%PY_EXE%"=="" set "PY_EXE=python"

echo [1/2] Dang kiem tra moi truong Python: %PY_EXE%
"%PY_EXE%" -c "import streamlit" >nul 2>&1
if errorlevel 1 (
    echo.
    echo [LOI] Khong tim thay thu vien Streamlit trong moi truong Python.
    echo Hay kiem tra lai thu muc venv hoac cai dat requirements.txt.
    pause
    exit /b 1
)

echo [2/2] Dang khoi dong ung dung tai http://localhost:8501 ...
echo       (Giu cua so nay mo khi dang lam viec; dong cua so de tat phan mem)
echo.
"%PY_EXE%" -m streamlit run app.py --server.port 8501 --server.headless false --browser.gatherUsageStats false

if errorlevel 1 (
    echo.
    echo [CANH BAO] Ung dung da dung voi ma loi. Nhan phim bat ky de dong...
    pause
)