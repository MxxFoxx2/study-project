@echo off
setlocal enabledelayedexpansion
rem ==========================================================
rem  Запускатор веб-версии системы психологической диагностики
rem  Запуск: двойной клик по run_web.bat
rem          или: run_web.bat --port 8080 --no-browser
rem  Все аргументы передаются в run_web.py
rem ==========================================================

cd /d "%~dp0"
chcp 65001 >nul

rem --- Ищем Python 3 ---
set "PY="

where py >nul 2>&1
if %errorlevel% equ 0 (
    set "PY=py -3"
    goto :found
)

where python >nul 2>&1
if %errorlevel% equ 0 (
    set "PY=python"
    goto :found
)

where python3 >nul 2>&1
if %errorlevel% equ 0 (
    set "PY=python3"
    goto :found
)

echo.
echo [ОШИБКА] Python не найден в PATH.
echo Установите Python 3.8+ и убедитесь, что команда "python" доступна:
echo   https://www.python.org/downloads/
echo.
pause
exit /b 1

:found
echo.
echo ==========================================================
echo   Веб-версия системы психологической диагностики
echo   Интерпретатор: %PY%
echo ==========================================================
echo.

%PY% run_web.py %*
set "EXITCODE=!errorlevel!"

if not "!EXITCODE!"=="0" (
    echo.
    echo [ОШИБКА] Запускатор завершился с кодом !EXITCODE!.
    echo Инструкция: webapp\README.md
    pause
)

endlocal & exit /b %EXITCODE%
