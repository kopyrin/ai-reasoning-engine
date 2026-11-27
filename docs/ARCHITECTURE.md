# Архитектура AI Reasoning Engine

## Общая схема

Система состоит из трёх основных компонентов: n8n Workflow, AI-сервер и Crawl4AI.

n8n Workflow — это оркестратор, который управляет цепочкой рассуждений.
AI-сервер — FastAPI-приложение на порту 8000, которое работает с 9 LLM-провайдерами.
Crawl4AI — веб-краулер на порту 11235 для поиска и извлечения текста.

Поток данных: YAML-файлы глав (000-025) → n8n workflow → AI-сервер → результат записывается обратно в YAML.

## Компоненты

### 1. n8n Workflow (core/n8n/master_workflow.json)

Оркестратор цепочки рассуждений. Состоит из узлов:

- Инициализация движка — читает project.json, сканирует каталог проекта, строит каталог разделов (state.catalog), загружает сценарий из input/*.txt, формирует очередь команд (state.queue).

- Препроцессор — раскрывает переменные {000_...}, {001_...} из YAML-файлов и глобальной памяти (state.content). Ленивая загрузка: раздел читается из файла только при первом обращении.

- Switch — маршрутизация по полю service: file_read, file_write, ai, web_search, crawl4ai, summary, clear_content, run_template, index_data.

- file_read — читает раздел из YAML-файла по пути project;catalog;file;section.

- file_write — записывает раздел в YAML-файл. Если раздел существует — заменяет, если нет — добавляет.

- ai — формирует запрос к AI-серверу (http://host.docker.internal:8000/v1/chat/completions), добавляет контекст из state.content.

- web_search — поиск URL через Crawl4AI (DuckDuckGo, Brave, Yahoo, Bing).

- crawl4ai — краулинг страниц по URL, извлечение текста.

- summary — суммаризация через Jina или Crawl4AI.

- index_data — сканирует каталог, строит индекс разделов (индекс_данных.json).

- clear_content — очищает state.content перед новым блоком.

- run_template — загружает шаблон из templates/*.template, раскрывает параметры {1}, {2}, добавляет команды в очередь.

### 2. AI-сервер (core/ai_server/)

FastAPI-приложение с двумя эндпоинтами:

- POST /generate — генерация текста по промпту. Параметры: provider, model, judges, prompt.

- POST /v1/chat/completions — OpenAI-совместимый API. Параметры: provider, model, judges, messages.

Поддерживаемые провайдеры:

- ollama — локальные модели
- openrouter — мультипровайдерный роутер
- groq — быстрые инференсы
- cloudflare — Workers AI
- alibaba — DashScope (Qwen)
- huggingface — HF Inference API
- sambanova — SambaNova Cloud
- kilo — Kilo AI
- tokenrouter — TokenRouter

Мультипровайдерный пул: при provider=all сервер автоматически выбирает доступную модель из пула с fallback.

### 3. Crawl4AI (docker-compose.yml)

Веб-краулер для поиска и извлечения текста со страниц.

- POST /crawl — краулинг URL, возврат HTML/markdown.
- POST /md — суммаризация страницы (fit-режим).

## Поток данных

### Инициализация

project.json → cfg.paths (templates, input, data)
Сканирование каталога → state.catalog = {раздел: путь}
Чтение input/*.txt → парсинг команд → state.queue

### Выполнение команды

Препроцессор берёт команду из state.queue
Раскрытие переменных {000_...} → чтение из YAML или state.content
Switch маршрутизирует по service
Сервис выполняет действие → результат в state.content
file_write записывает раздел в YAML
Следующая команда из очереди

### Ленивая загрузка переменных

Переменная {001_рамка_исследования}
Проверка state.content[0] → нет
Проверка state.catalog → есть: "КАТАЛОГ_СТРАТЕГИЯ:глава_001:001_рамка_исследования"
Чтение файла глава_001.yaml → извлечение раздела === 001_рамка_исследования ===
Кэш в state.content[0]["001_рамка_исследования"]
Возврат значения

## Формат данных

### YAML-файлы глав

=== 000_управленческая_проблема ===
Текст проблемы...
=== 000_управленческая_проблема_конец ===

=== 000_цель_бизнеса ===
Текст цели...
=== 000_цель_бизнеса_конец ===

### Индекс данных (индекс_данных.json)

Массив объектов, где ключ — имя раздела, значение — путь в формате "КАТАЛОГ:файл:раздел".

### State (глобальная память workflow)

state = {
  config: { paths: { templates, input, data } },
  catalog: { "раздел": "путь:файл:раздел" },
  queue: [ { service, command, content } ],
  content: [ { "001_рамка_исследования": "...", "web_search": [...] } ]
}

## Переменные окружения

- PROJECT_ROOT — корень проекта (для n8n: /home/node/.n8n-files)
- PROJECTS_ROOT — корень папки проектов (для n8n: /home/node/.n8n-files/projects)
- CRAWL4AI_API_TOKEN — токен для Crawl4AI
- OLLAMA_BASE_URL — URL Ollama (по умолчанию http://localhost:11434)
- OPENROUTER_API_KEY — ключ OpenRouter
- GROQ_API_KEY — ключ Groq
- CLOUDFLARE_ACCOUNT_ID — ID аккаунта Cloudflare
- CLOUDFLARE_API_TOKEN — токен Cloudflare
- DASHSCOPE_API_KEY — ключ Alibaba DashScope
- HF_API_TOKEN — токен HuggingFace
- SAMBANOVA_API_KEY — ключ SambaNova

## Масштабирование

### Добавление нового провайдера

1. Добавить провайдер в список PROVIDERS в узле Разбивка workflow.
2. Добавить обработку в facet_analyzer.py (AI-сервер).
3. Добавить переменные в .env.example.

### Добавление нового сервиса

1. Добавить условие в узел Switch workflow.
2. Создать узел обработки (Code node).
3. Добавить команду в сценарий: service:имя;параметры.

### Добавление нового сценария

1. Создать папку scenarios/отдел/сценарий/.
2. Написать scenario.txt по формату (см. SCENARIO_GUIDE.md).
3. Создать глава_000.yaml с входными данными.
4. Добавить шаблоны в templates/ (если нужны).