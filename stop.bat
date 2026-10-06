@echo off
REM ============================================================
REM  Stop the backend (8000) and frontend (5173) started by start.bat
REM  ASCII-only by design - see the note in start.bat.
REM    stop.bat            stop services listening on 8000 / 5173
REM    stop.bat -DryRun    only list what would be stopped
REM ============================================================
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-all.ps1" -Stop %*
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" (
  echo.
  echo [ERROR] stop exited with code %RC%
  pause
)
endlocal & exit /b %RC%
