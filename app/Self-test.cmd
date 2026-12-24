@echo off
setlocal
title Lecture Miner self-test
cd /d "%~dp0"
set "PY=%LOCALAPPDATA%\LectureMiner\env\Scripts\python.exe"
if not exist "%PY%" (
  echo.
  echo   The speech engine is not installed yet.
  echo   Start Lecture Miner once, let the first start finish, then run this again.
  echo.
  pause
  exit /b 1
)
echo.
echo   Checking this copy of Lecture Miner. This takes about a minute.
echo   Your lecture library is not opened or changed.
echo.
"%PY%" -B selftest.py
echo.
pause
