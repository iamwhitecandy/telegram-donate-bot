@echo off
chcp 65001 >nul
title Donate Telegram Bot
cd /d "%~dp0"

if not exist ".env" copy .env.example .env >nul

if not exist "venv\Scripts\python.exe" (
    echo Creating Python venv...
    python -m venv venv
)

if exist "venv\Scripts\python.exe" goto :use_venv

python -m pip install -r requirements.txt --quiet
python main.py
goto :done

:use_venv
venv\Scripts\python.exe -m pip install -r requirements.txt --quiet
venv\Scripts\python.exe main.py

:done
echo.
pause
