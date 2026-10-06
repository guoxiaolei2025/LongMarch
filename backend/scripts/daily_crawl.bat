@echo off
REM ============================================================
REM Long March knowledge-base daily crawl (P3-11).
REM Called directly by Windows Task Scheduler.
REM   - switches to the backend\ directory
REM   - runs scripts\crawl_once.py with the project venv interpreter
REM   - passes arguments through: daily_crawl.bat --dry-run / --json
REM Note: keep this file ASCII-only; cmd.exe parses it in the console
REM       code page before chcp takes effect, so non-ASCII text here
REM       can be mis-split and executed as commands.
REM ============================================================
chcp 65001 >nul
cd /d %~dp0..
".\.venv\Scripts\python.exe" "scripts\crawl_once.py" %*
exit /b %ERRORLEVEL%
