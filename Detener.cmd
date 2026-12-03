@echo off
setlocal
chcp 65001 >nul
if not exist "%~dp0runtime\python\python.exe" (
    echo Extraiga el ZIP completo antes de iniciar el programa.
    pause
    exit /b 1
)
"%~dp0runtime\python\python.exe" -B -X utf8 "%~dp0inicio\local.py" detener
set "RESULTADO=%ERRORLEVEL%"
pause
exit /b %RESULTADO%
