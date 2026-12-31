@echo off
setlocal DisableDelayedExpansion
set "py=%~dp0python\python.exe"
if not exist "%py%" set "py=python"
if "%~1"=="" (
    echo Usage: model.cmd prepare ^| verify ^| start ^| check ^| check-capabilities ^| measure-start
    exit /b 2
)
"%py%" -B "%~dp0model.py" "%~1"
exit /b %errorlevel%
