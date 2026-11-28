@echo off
chcp 65001 >nul
title AI Reasoning Engine - Setup
color 0A
cd /d "%~dp0"

echo.
echo ============================================
echo   AI REASONING ENGINE - АВТОУСТАНОВКА
echo ============================================
echo.

:: ============================================================
:: [1/9] ПРОВЕРКА DOCKER
:: ============================================================
echo [1/9] Проверяю Docker Desktop...
docker ps >nul 2>&1
if errorlevel 1 (
    echo   [!] Docker Desktop не запущен. Открываю...
    start "" "C:\Program Files\Docker\Docker\Docker Desktop.exe" 2>nul
)

:wait_docker
timeout /t 10 /nobreak >nul
docker ps >nul 2>&1
if errorlevel 1 (
    echo   [~] Docker ещё не готов, жду...
    goto wait_docker
)
echo   [+] Docker готов.

:: ============================================================
:: [2/9] ПРОВЕРКА PYTHON
:: ============================================================
echo.
echo [2/9] Проверяю Python...
python --version >nul 2>&1
if errorlevel 1 (
    echo   [!] Python не найден! Установите Python 3.11+ с https://python.org
    echo   [!] И поставьте галочку "Add Python to PATH".
    pause
    exit /b 1
)
for /f "tokens=2" %%v in ('python --version') do echo   [+] Python %%v

:: ============================================================
:: [3/9] СОЗДАНИЕ .env
:: ============================================================
echo.
echo [3/9] Настраиваю окружение...
if not exist ".env" (
    if exist ".env.example" (
        copy .env.example .env >nul
        echo   [+] Создан .env из шаблона.
        echo   [!] Отредактируйте .env и укажите LLM-провайдер:
        echo       OLLAMA_MODEL=qwen2.5:7b
        echo       или OPENROUTER_API_KEY=ваш_ключ
    ) else (
        echo   [!] .env.example не найден!
        pause
        exit /b 1
    )
) else (
    echo   [+] .env уже существует.
)

:: ============================================================
:: [4/9] УСТАНОВКА PYTHON-ЗАВИСИМОСТЕЙ
:: ============================================================
echo.
echo [4/9] Проверяю Python-зависимости AI-сервера...
python -c "import fastapi" >nul 2>&1
if errorlevel 1 (
    echo   [~] Устанавливаю requirements.txt (это займёт 1-2 минуты)...
    pip install -r requirements.txt
    if errorlevel 1 (
        echo   [!] Ошибка установки зависимостей.
        pause
        exit /b 1
    )
    echo   [+] Зависимости установлены.
) else (
    echo   [+] Зависимости уже установлены.
)

:: ============================================================
:: [5/9] ЗАПУСК OLLAMA (опционально)
:: ============================================================
echo.
echo [5/9] Проверяю Ollama...
ollama --version >nul 2>&1
if errorlevel 1 (
    echo   [!] Ollama не найден. Это не критично - можно использовать
    echo       облачные провайдеры (OpenRouter, Groq, Cloudflare).
    echo       Для установки: https://ollama.com/download
) else (
    echo   [+] Ollama установлен.
    curl -s -o nul http://localhost:11434/api/tags 2>nul
    if errorlevel 1 (
        echo   [~] Запускаю Ollama в фоне...
        start "" /min "C:\Program Files\Ollama\Ollama.exe" 2>nul
        timeout /t 5 /nobreak >nul
        echo   [+] Ollama запущен на http://localhost:11434
    ) else (
        echo   [+] Ollama уже работает.
    )
)

:: ============================================================
:: [6/9] ЗАПУСК СТЕКА (n8n + Crawl4AI)
:: ============================================================
echo.
echo [6/9] Запускаю n8n и Crawl4AI в Docker...
docker compose up -d >nul 2>&1
if errorlevel 1 (
    echo   [!] Ошибка запуска docker compose:
    docker compose up -d
    pause
    exit /b 1
)
echo   [+] Контейнеры запущены.

:: ============================================================
:: [7/9] ОЖИДАНИЕ ГОТОВНОСТИ N8N
:: ============================================================
echo.
echo [7/9] Жду готовности n8n...
set MAX_WAIT=120
set WAITED=0
:wait_n8n
timeout /t 5 /nobreak >nul
set /a WAITED+=5
curl -s -o nul -w "%%{http_code}" http://localhost:5678/healthz 2>nul | findstr "200" >nul
if errorlevel 1 (
    if %WAITED% LSS %MAX_WAIT% (
        echo   [~] n8n запускается... (%WAITED%/%MAX_WAIT% сек)
        goto wait_n8n
    ) else (
        echo   [!] n8n не запустился за %MAX_WAIT% сек.
        echo   [!] Проверьте: docker compose logs n8n
        pause
        exit /b 1
    )
)
echo   [+] n8n готов.

:: ============================================================
:: [8/9] АВТОУСТАНОВКА READABILITY + ЗАПУСК AI-СЕРВЕРА
:: ============================================================
echo.
echo [8/9] Устанавливаю community-ноду Readability...
docker exec -u root alles_n8n npm install --prefix /home/node/.n8n n8n-nodes-html-readability >nul 2>&1
if errorlevel 1 (
    echo   [!] Не удалось установить Readability автоматически.
    echo   [!] Установите вручную: Settings - Community Nodes - Install
    echo       пакет: n8n-nodes-html-readability
) else (
    echo   [+] Readability установлена. Перезапускаю n8n...
    docker compose restart n8n >nul 2>&1
    timeout /t 10 /nobreak >nul
    echo   [+] n8n перезапущен.
)

echo.
echo [8/9] Запускаю AI-сервер локально (порт 8000)...
start "AI Server" cmd /k "cd /d "%~dp0core\ai_server" && python ai_server.py"
timeout /t 5 /nobreak >nul
curl -s -o nul -w "%%{http_code}" http://localhost:8000/health 2>nul | findstr "200" >nul
if errorlevel 1 (
    echo   [!] AI-сервер не отвечает. Проверьте окно "AI Server".
) else (
    echo   [+] AI-сервер готов на http://localhost:8000
)

:: ============================================================
:: [9/9] РАБОЧИЕ ПАПКИ + СЦЕНАРИЙ + БРАУЗЕР
:: ============================================================
echo.
echo [9/9] Настраиваю проект...
if not exist "n8n-files\projects\маркетинг\input" mkdir "n8n-files\projects\маркетинг\input"
if not exist "n8n-files\projects\маркетинг\КАТАЛОГ_СТРАТЕГИЯ" mkdir "n8n-files\projects\маркетинг\КАТАЛОГ_СТРАТЕГИЯ"

if exist "scenarios\marketing\b2b_base\scenario.txt" (
    copy /Y "scenarios\marketing\b2b_base\scenario.txt" "n8n-files\projects\маркетинг\input\" >nul
    echo   [+] scenario.txt скопирован.
)

if exist "examples\furniture_factory\input\глава_000.yaml" (
    copy /Y "examples\furniture_factory\input\глава_000.yaml" "n8n-files\projects\маркетинг\КАТАЛОГ_СТРАТЕГИЯ\" >nul
    echo   [+] глава_000.yaml скопирована.
)

start "" "http://localhost:5678"

echo.
echo ============================================
echo   УСТАНОВКА ЗАВЕРШЕНА!
echo ============================================
echo.
echo   n8n:         http://localhost:5678
echo   Логин:       admin
echo   Пароль:      admin
echo   AI-сервер:   http://localhost:8000
echo   Ollama:      http://localhost:11434
echo.
echo   СЛЕДУЮЩИЙ ШАГ:
echo   1. В n8n нажмите "+" (создать workflow)
echo   2. Перетащите core\n8n\master_workflow.json в окно
echo   3. Нажмите "Execute Workflow"
echo.
echo   Документация: docs\SCENARIO_GUIDE.md
echo ============================================
echo.
pause