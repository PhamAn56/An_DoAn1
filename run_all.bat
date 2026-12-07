@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Create .venv and install requirements.txt first.
    exit /b 1
)
".venv\Scripts\python.exe" -X utf8 run_all.py %*
exit /b %errorlevel%
