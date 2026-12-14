@echo off
setlocal
cd /d "%~dp0"
title Kommunal momsscreening
if not exist ".venv\Scripts\python.exe" (
    echo Opretter lokalt Python-miljo...
    where py >nul 2>nul
    if errorlevel 1 (
        python -m venv .venv
    ) else (
        py -3 -m venv .venv
    )
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -c "import pandas, numpy, requests, matplotlib, statsmodels, streamlit, reportlab" >nul 2>nul
if errorlevel 1 (
    echo Installerer pakker. Internetforbindelse er nodvendig ved forste start.
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto failed
)
echo Starter den nye brugerflade paa http://localhost:8501
".venv\Scripts\python.exe" -m streamlit run app.py --server.port 8501
if errorlevel 1 goto failed
exit /b 0
:failed
echo.
echo Kunne ikke starte. Kontroller at Python er installeret, at port 8501 er ledig og at internet virker ved installation.
pause
exit /b 1
