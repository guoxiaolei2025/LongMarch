@echo off
REM ============================================================
REM  One-click launcher - Long March Digital Exhibition
REM    backend : FastAPI  http://127.0.0.1:8000  (/docs for API docs)
REM    frontend: Vite dev http://127.0.0.1:5173
REM
REM  This file is intentionally ASCII-only: cmd.exe parses a .bat in the
REM  console code page before any chcp takes effect, so non-ASCII text here
REM  can be mis-split and executed as commands. All Chinese messages live in
REM  start-all.ps1 (UTF-8 with BOM), which this wrapper invokes.
REM
REM  Usage (double-click, or from a terminal):
REM    start.bat                 start backend + frontend, then open browser
REM    start.bat -NoBrowser      do not open the browser
REM    start.bat -Stop           stop the services started by this script
REM ============================================================
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-all.ps1" %*
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" (
  echo.
  echo [ERROR] launcher exited with code %RC%
  pause
)
endlocal & exit /b %RC%
