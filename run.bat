@echo off
setlocal
cd /d "%~dp0"
title ZENO

rem ---- find Python 3.11+ ----
set "PY="
for %%V in (3.14 3.13 3.12 3.11) do (
    if not defined PY (
        py -%%V -c "import sys" >nul 2>&1 && set "PY=py -%%V"
    )
)
if not defined PY (
    python -c "import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)" >nul 2>&1 && set "PY=python"
)
if not defined PY (
    echo Python 3.11 or newer was not found. Install it from https://www.python.org/downloads/ and run this again.
    pause
    exit /b 1
)

rem ---- first run: create the virtual environment ----
if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment in .venv ...
    %PY% -m venv .venv
    if errorlevel 1 (
        echo Could not create the virtual environment.
        pause
        exit /b 1
    )
)

rem ---- install requirements on first run, or when requirements.txt changed ----
fc /b requirements.txt .venv\requirements.installed >nul 2>&1
if errorlevel 1 (
    echo.
    echo First-time setup: ZENO will install its dependencies into .venv ^(a few hundred MB: PyQt6, the Whisper
    echo speech engine, audio libraries^). Nothing is installed outside this folder.
    choice /m "Install now"
    if errorlevel 2 (
        echo Cancelled.
        exit /b 1
    )
    .venv\Scripts\python.exe -m pip install --upgrade pip >nul
    .venv\Scripts\python.exe -m pip install -r requirements.txt
    if errorlevel 1 (
        echo Install failed. See the messages above.
        pause
        exit /b 1
    )
    copy /y requirements.txt .venv\requirements.installed >nul
)

if not exist ".env" (
    copy .env.example .env >nul
    echo Created .env. Only needed if you switch brain.provider to claude in config.yaml: add your ANTHROPIC_API_KEY.
)

.venv\Scripts\python.exe main.py %*
set "CODE=%errorlevel%"
if not "%CODE%"=="0" pause
exit /b %CODE%
