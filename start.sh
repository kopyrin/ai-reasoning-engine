#!/bin/bash
set -e
cd "$(dirname "$0")"

echo ""
echo "============================================"
echo "  AI REASONING ENGINE - АВТОУСТАНОВКА"
echo "============================================"
echo ""

# [1/9] Docker
echo "[1/9] Проверяю Docker..."
if ! docker ps >/dev/null 2>&1; then
    echo "  [!] Docker не запущен. Запустите Docker Desktop и повторите."
    exit 1
fi
echo "  [+] Docker работает."

# [2/9] Python
echo ""
echo "[2/9] Проверяю Python..."
if ! command -v python3 >/dev/null 2>&1; then
    echo "  [!] Python3 не найден. Установите Python 3.11+."
    exit 1
fi
echo "  [+] $(python3 --version)"

# [3/9] .env
echo ""
echo "[3/9] Настраиваю окружение..."
if [ ! -f ".env" ]; then
    cp .env.example .env
    echo "  [+] Создан .env."
else
    echo "  [+] .env уже существует."
fi

# [4/9] pip
echo ""
echo "[4/9] Проверяю Python-зависимости..."
if ! python3 -c "import fastapi" 2>/dev/null; then
    pip3 install -r requirements.txt
    echo "  [+] Зависимости установлены."
else
    echo "  [+] Зависимости уже установлены."
fi

# [5/9] Ollama
echo ""
echo "[5/9] Проверяю Ollama..."
if command -v ollama >/dev/null 2>&1; then
    if ! curl -s http://localhost:11434/api/tags >/dev/null 2>&1; then
        ollama serve &
        sleep 3
    fi
    echo "  [+] Ollama работает."
else
    echo "  [!] Ollama не найден (не критично)."
fi

# [6/9] Docker stack
echo ""
echo "[6/9] Запускаю стек..."
docker compose up -d
echo "  [+] Контейнеры запущены."

# [7/9] Wait n8n
echo ""
echo "[7/9] Жду готовности n8n..."
WAITED=0
while [ $WAITED -lt 120 ]; do
    if curl -s -o /dev/null -w "%{http_code}" http://localhost:5678/healthz 2>/dev/null | grep -q "200"; then
        echo "  [+] n8n готов."
        break
    fi
    sleep 5
    WAITED=$((WAITED + 5))
    echo "  [~] n8n запускается... ($WAITED/120 сек)"
done

# [8/9] Readability + AI server
echo ""
echo "[8/9] Устанавливаю Readability..."
if docker exec -u root alles_n8n npm install --prefix /home/node/.n8n n8n-nodes-html-readability 2>/dev/null; then
    docker compose restart n8n
    sleep 10
    echo "  [+] Readability установлена."
else
    echo "  [!] Установите Readability вручную через UI."
fi

echo "  Запускаю AI-сервер..."
(cd core/ai_server && python3 ai_server.py) &
sleep 5
echo "  [+] AI-сервер запущен на http://localhost:8000"

# [9/9] Folders + files + browser
echo ""
echo "[9/9] Настраиваю проект..."
mkdir -p "n8n-files/projects/маркетинг/input"
mkdir -p "n8n-files/projects/маркетинг/КАТАЛОГ_СТРАТЕГИЯ"
cp scenarios/marketing/b2b_base/scenario.txt "n8n-files/projects/маркетинг/input/"
cp examples/furniture_factory/input/глава_000.yaml "n8n-files/projects/маркетинг/КАТАЛОГ_СТРАТЕГИЯ/"

if command -v xdg-open >/dev/null 2>&1; then xdg-open http://localhost:5678; fi
if command -v open >/dev/null 2>&1; then open http://localhost:5678; fi

echo ""
echo "============================================"
echo "  УСТАНОВКА ЗАВЕРШЕНА!"
echo "============================================"