cls
@echo off
chcp 1251 >nul
setlocal EnableDelayedExpansion
cd /d "%~dp0"

title AI Reasoning Engine - Установка

echo.
echo ==================================================
echo   AI REASONING ENGINE - УСТАНОВКА (Windows)
echo ==================================================
echo.

REM === 1. Проверка Python ===
echo [1/12] Проверяю Python 3.11+...
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
if errorlevel 1 goto PYTHON_PROBLEM

for /f "tokens=*" %%v in ('python -c "import sys;print(sys.version.split()[0])"') do set PYVER=%%v
echo   [+] Python !PYVER! найден.
goto CHECK_DOCKER
exit
:PYTHON_PROBLEM
REM Проверим, есть ли python вообще (может быть старая версия)
python --version >nul 2>&1
if errorlevel 1 goto NO_PYTHON
REM Python есть, но версия < 3.11
for /f "tokens=*" %%v in ('python -c "import sys;print(sys.version.split()[0])"') do set PYVER=%%v
echo   [!] Найден Python !PYVER!, нужен 3.11+.
echo   Обновите Python: https://www.python.org/downloads/windows/
start https://www.python.org/downloads/windows/
pause
exit /b 1

:NO_PYTHON
echo   [!] Python не найден.
echo.
echo   Установите Python 3.11+ с https://www.python.org/downloads/windows/
echo   ВАЖНО: при установке отметьте галочку "Add python.exe to PATH".
echo.
start https://www.python.org/downloads/windows/
pause
exit /b 1

:CHECK_DOCKER
echo.
echo [2/12] Проверяю Docker...
where docker >nul 2>&1
if errorlevel 1 goto NO_DOCKER

docker info >nul 2>&1
if errorlevel 1 goto DOCKER_NOT_RUNNING
echo   [+] Docker запущен.
goto CHECK_OLLAMA

:NO_DOCKER
echo   [!] Docker не найден.
echo.
echo   Установите Docker Desktop: https://www.docker.com/products/docker-desktop/
echo   После установки запустите Docker Desktop и повторите install.bat.
echo.
start https://www.docker.com/products/docker-desktop/
pause
exit /b 1

:DOCKER_NOT_RUNNING
echo   [!] Docker установлен, но не запущен.
echo   Запускаю Docker Desktop...
if exist "C:\Program Files\Docker\Docker\Docker Desktop.exe" (
    start "" "C:\Program Files\Docker\Docker\Docker Desktop.exe"
) else (
    echo   [!] Не нашёл Docker Desktop.exe. Запустите вручную.
    pause
    exit /b 1
)
echo   [~] Жду запуска Docker (до 3 минут)...
set /a TRY=0
:WAIT_DOCKER
timeout /t 5 /nobreak >nul
docker info >nul 2>&1
if not errorlevel 1 goto DOCKER_READY
set /a TRY+=1
if !TRY! GEQ 36 goto DOCKER_TIMEOUT
echo   [~] Жду... (!TRY! x 5 сек)
goto WAIT_DOCKER

:DOCKER_READY
echo   [+] Docker готов.
goto CHECK_OLLAMA

:DOCKER_TIMEOUT
echo   [!] Docker не запустился за 3 минуты.
echo   Откройте Docker Desktop вручную и повторите install.bat.
pause
exit /b 1

:CHECK_OLLAMA
echo.
echo [3/12] Проверяю Ollama (опционально)...
where ollama >nul 2>&1
if errorlevel 1 goto NO_OLLAMA

echo   [+] Ollama найден.
goto RUN_SETUP

:NO_OLLAMA
echo   [!] Ollama не найден. Не критично.
echo       Будет использован облачный режим ^(ключи в .env^).
echo       Установка Ollama: https://ollama.com/download

:RUN_SETUP
echo.
echo [4/12] Запускаю setup.py...
echo.
python setup.py
set EXITCODE=%ERRORLEVEL%

echo.
if %EXITCODE% NEQ 0 (
    echo ==================================================
    echo   УСТАНОВКА ЗАВЕРШИЛАСЬ С ОШИБКОЙ ^(код %EXITCODE%^)
    echo ==================================================
    echo   Пришлите файл setup.log в Telegram @kopyrinigor
    echo.
) else (
    echo ==================================================
    echo   ГОТОВО
    echo ==================================================
)

pause
exit /b %EXITCODE%