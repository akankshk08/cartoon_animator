@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Animora Studio is not installed yet. Open "Install (Windows).bat" first.
  pause
  exit /b 1
)
.venv\Scripts\python.exe -m animora %*
if errorlevel 1 pause
