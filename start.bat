cls
@echo off
chcp 1251 >nul
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"
set "SCRIPT_DIR=%~dp0"

REM === Режим: по умолчанию бережный запуск, --install/--restart = полное пересоздание ===
set "SETUP_ARGS=--no-recreate"
set "MODE_TITLE=ЗАПУСК (контейнеры не пересоздаются)"
if /i "%~1"=="--install" (
    set "SETUP_ARGS="
    set "MODE_TITLE=УСТАНОВКА (контейнеры будут пересозданы)"
)
if /i "%~1"=="--restart" (
    set "SETUP_ARGS=--restart"
    set "MODE_TITLE=ПЕРЕЗАПУСК (контейнеры будут пересозданы)"
)
title AI Reasoning Engine - %MODE_TITLE%

echo.
echo ==================================================
echo   AI REASONING ENGINE - %MODE_TITLE%
echo ==================================================
echo.

if not exist "setup.py" (
    echo   [!] В папке "%CD%" нет setup.py.
    echo       Запускай bat из папки проекта.
    pause
    exit /b 1
)

REM === 1. Python: найти или установить ===
echo [1/12] Ищу Python 3.11+...
call :FIND_PY
if defined PY goto PY_OK

echo   [!] Python 3.11+ не найден. Ставлю автоматически.
echo.

where winget >nul 2>&1
if errorlevel 1 goto PY_DOWNLOAD

echo   [~] Пробую winget (Python.Python.3.12, per-user)...
winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements --disable-interactivity
set "PATH=%LOCALAPPDATA%\Programs\Python\Python312;%LOCALAPPDATA%\Programs\Python\Python312\Scripts;%PATH%"
call :FIND_PY
if defined PY goto PY_OK
echo   [!] Через winget не вышло. Качаю инсталлятор с python.org.

:PY_DOWNLOAD
set "PY_VER=3.12.10"
set "PY_FILE=python-%PY_VER%-amd64.exe"
if /i "%PROCESSOR_ARCHITECTURE%"=="ARM64" set "PY_FILE=python-%PY_VER%-arm64.exe"
if /i "%PROCESSOR_ARCHITEW6432%"=="ARM64" set "PY_FILE=python-%PY_VER%-arm64.exe"
if /i "%PROCESSOR_ARCHITECTURE%"=="x86" if not defined PROCESSOR_ARCHITEW6432 set "PY_FILE=python-%PY_VER%.exe"
set "PY_URL=https://www.python.org/ftp/python/%PY_VER%/!PY_FILE!"
set "PY_EXE=%TEMP%\!PY_FILE!"

echo   [~] Скачиваю !PY_FILE! (~27 МБ)...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri '!PY_URL!' -OutFile '!PY_EXE!'"
if not exist "!PY_EXE!" goto PY_FAIL

echo   [~] Тихая установка (без прав администратора, 1-2 минуты)...
start /wait "" "!PY_EXE!" /quiet InstallAllUsers=0 PrependPath=1 Include_pip=1 Include_launcher=1 Include_test=0
set "PATH=%LOCALAPPDATA%\Programs\Python\Python312;%LOCALAPPDATA%\Programs\Python\Python312\Scripts;%PATH%"
call :FIND_PY
if defined PY goto PY_OK

:PY_FAIL
echo.
echo   [!] Не удалось поставить Python автоматически.
echo       Поставь вручную Python 3.11+ и отметь "Add python.exe to PATH":
echo       https://www.python.org/downloads/windows/
echo       Либо положи портативный Python в папку проекта: python\python.exe
start https://www.python.org/downloads/windows/
pause
exit /b 1

:PY_OK
for /f "tokens=*" %%v in ('%PY% -c "import sys;print(sys.version.split()[0])"') do set PYVER=%%v
echo   [+] Python !PYVER! : %PY%
goto CHECK_DOCKER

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
echo   Установи Docker Desktop (нужны права администратора):
echo       winget install -e --id Docker.DockerDesktop
echo   или https://www.docker.com/products/docker-desktop/
echo   После установки запусти Docker Desktop и повтори start.bat.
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
    echo   [!] Не нашёл Docker Desktop.exe. Запусти вручную.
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
echo   Открой Docker Desktop вручную и повтори start.bat.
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
echo       Установка: https://ollama.com/download

:RUN_SETUP
echo.
echo [4/12] Запускаю setup.py %SETUP_ARGS% ...
echo.
%PY% setup.py %SETUP_ARGS%
set EXITCODE=%ERRORLEVEL%

echo.
if %EXITCODE% NEQ 0 (
    echo ==================================================
    echo   ЗАВЕРШИЛОСЬ С ОШИБКОЙ ^(код %EXITCODE%^)
    echo ==================================================
    echo   Пришлите файл setup.log в Telegram @kopyrinigor
    echo.
    pause
) else (
    echo ==================================================
    echo   ГОТОВО
    echo ==================================================
)
exit /b %EXITCODE%


REM ================= ПОДПРОГРАММА: поиск Python =================
:FIND_PY
set "PY="
for %%C in ("py -3" "python" "python3") do (
    if not defined PY (
        %%~C -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
        if not errorlevel 1 set "PY=%%~C"
    )
)
for %%P in (
    "%SCRIPT_DIR%python\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
    "C:\Program Files\Python313\python.exe"
    "C:\Program Files\Python312\python.exe"
    "C:\Program Files\Python311\python.exe"
    "C:\Python312\python.exe"
    "C:\Python311\python.exe"
) do (
    if not defined PY if exist %%P (
        %%P -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
        if not errorlevel 1 set PY=%%P
    )
)
goto :eof