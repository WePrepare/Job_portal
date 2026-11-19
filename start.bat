@echo off
setlocal
cd /d "%~dp0Backend"

REM  M22 Jobs, backend only, on its reserved port 8122.
if not exist ".venv\Scripts\python.exe" (
  echo.
  echo   No Backend\.venv found. See README.md for setup.
  echo.
  exit /b 1
)

".venv\Scripts\python.exe" -m uvicorn backend_M22_Jobs.app:app --reload --port 8122
exit /b %errorlevel%
