@echo off
setlocal enabledelayedexpansion
rem ==========================================================
rem  Survey Engine launcher (Python)
rem  Usage:  run.bat
rem  NOTE: set the console code page to UTF-8 before displaying
rem        Cyrillic text.
rem ==========================================================

rem Always run from the project directory
cd /d "%~dp0"

chcp 65001 >nul

rem --- Locate a Python interpreter ---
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
echo   Система психологической диагностики
echo   Интерпретатор: %PY%
echo ==========================================================
echo.

rem --- Install dependencies if declared ---
if exist "survey_engine\requirements.txt" (
    %PY% -m pip install -r survey_engine\requirements.txt --quiet --disable-pip-version-check
    if !errorlevel! neq 0 (
        echo [WARNING] Failed to install dependencies, continuing anyway.
        echo.
    )
)

rem --- Run ---
%PY% main.py %*
set "EXITCODE=!errorlevel!"

if not "!EXITCODE!"=="0" (
    echo.
    echo [ERROR] Program exited with code !EXITCODE!.
)

endlocal & exit /b %EXITCODE%


