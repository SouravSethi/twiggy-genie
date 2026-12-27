@echo off
setlocal
cd /d "%~dp0"
py -3.12 -V >nul 2>&1
if errorlevel 1 (
    python run_local.py
) else (
    py -3.12 run_local.py
)
exit /b %errorlevel%
