@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv
  if errorlevel 1 goto :failed
)
".venv\Scripts\python.exe" -c "import dash, pandas, plotly" >nul 2>&1
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto :failed
)
".venv\Scripts\python.exe" -X utf8 start_local.py
if errorlevel 1 goto :failed
exit /b 0
:failed
echo Could not start. See README.md. Python 3.12 is recommended.
pause
exit /b 1
