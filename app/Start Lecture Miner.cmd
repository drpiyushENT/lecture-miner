@echo off
setlocal
title Lecture Miner
cd /d "%~dp0"
set "PY="
for %%V in (3.13 3.12 3.11 3.10) do if not defined PY (py -%%V -c "import venv" >nul 2>nul && set "PY=py -%%V")
if not defined PY (python -c "import sys,venv;sys.exit(not((3,10)<=sys.version_info[:2]<=(3,14)))" >nul 2>nul && set "PY=python")
for %%V in (313 312 311 310) do if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" set PY="%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe"
for %%V in (313 312 311 310) do if not defined PY if exist "%ProgramFiles%\Python%%V\python.exe" set PY="%ProgramFiles%\Python%%V\python.exe"
if defined PY goto run
echo.
echo   Lecture Miner needs Python 3.12, which was not found.
echo   Press a key to install it from Microsoft winget, or close this window.
pause >nul
winget install --id Python.Python.3.12 -e --source winget
set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not exist "%PY%" (echo   Python did not install. Install it from python.org, then start again.& pause & exit /b 1)
"%PY%" setup_and_run.py
goto end
:run
%PY% setup_and_run.py
:end
if errorlevel 1 pause
