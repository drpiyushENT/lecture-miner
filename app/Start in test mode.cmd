@echo off
setlocal
title Lecture Miner (test mode)
cd /d "%~dp0"
rem Test mode: a separate, empty library and a separate address, so the real library is never opened.
set "PY=%LOCALAPPDATA%\LectureMiner\env\Scripts\python.exe"
if not exist "%PY%" (
  echo.
  echo   The speech engine is not installed yet.
  echo   Start Lecture Miner once, let the first start finish, then run this again.
  echo.
  pause
  exit /b 1
)
set "LM_HOME=%USERPROFILE%\Lecture Miner TEST Library"
set "LM_PORT=8799"
echo.
echo   TEST MODE. Library: %LM_HOME%
echo.
"%PY%" -B -m miner.app
if errorlevel 1 pause
