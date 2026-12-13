@echo off
setlocal
cd /d "%~dp0"
title TDT - ArcaneMP Server Updater
powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "%~dp0updater\bootstrap.ps1"
if errorlevel 1 goto failed
set "PY=%~dp0updater\python-3.14.11-amd64\python.exe"
if /i "%~1"=="--check" goto check
if /i "%~1"=="--rollback" goto rollback
if /i "%~1"=="--update-only" goto update
"%PY%" "%~dp0updater\update.py" --launch -- %*
exit /b %errorlevel%
:check
"%PY%" "%~dp0updater\update.py" --check
exit /b %errorlevel%
:rollback
"%PY%" "%~dp0updater\update.py" --rollback
exit /b %errorlevel%
:update
"%PY%" "%~dp0updater\update.py"
exit /b %errorlevel%
:failed
echo [TDT] Falha ao preparar as dependencias. Verifique o erro acima.
pause
exit /b 1
