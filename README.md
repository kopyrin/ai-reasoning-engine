# 🧠 AI Reasoning Engine

**Движок цепочек рассуждений для бизнеса.**

Цифры считает Excel. Смысл пишет ИИ. Один сценарий = один отдел.

![Python](https://img.shields.io/badge/python-3.11+-blue.svg)
![License](https://img.shields.io/badge/license-Apache%202.0-green.svg)
![n8n](https://img.shields.io/badge/n8n-1.x-orange.svg)

---

## 🎯 Что это

Это не «маркетинговый агент». Это **универсальный движок** для автоматизации цепочек текстовых рассуждений в любом отделе бизнеса:

- 📊 **Маркетинг** — стратегия роста, позиционирование, контент
- 👥 **HR** — онбординг, performance review, найм
- 💰 **Финансы** — P&L-анализ, cashflow, управленческий учёт
- 💼 **Инвестиции** — due diligence, оценка проектов
- 🛠 **IT** — architecture review, техдолг, roadmap
- 📈 **Продажи** — скрипты, квалификация лидов
- 🚚 **Логистика** — маршруты, запасы
- ⚖️ **Юристы** — контракты, риски

**Принцип:** вы меняете только входные данные (глава 000) — и тот же цикл работает для розницы, производства, HR-онбординга или due diligence.

---

## 🎯 Для кого этот проект

- **Собственники B2B-компаний** в России и СНГ, которые устали платить консультантам 300–500K ₽ за стратегию, которая не работает
- **Маркетологи**, которые хотят получить готовый маркетинговый плейбук за 90 минут вместо 4 недель
- **Фрилансеры и агентства**, которые хотят продавать AI-стратегии своим клиентам (маржа 5–10x)
- **Разработчики**, которые хотят понять, как устроены AI-агенты на базе n8n + FastAPI

---

## 🏗 Архитектура
┌─────────────────┐
│ n8n workflow    │ ← оркестратор (очередь команд, state, препроцессор)
└────────┬────────┘
         │
         ├──────────────┐
         ▼              ▼
┌────────────────┐ ┌──────────────────┐
│ AI-сервер      │ │ Crawl4AI         │
│ (FastAPI)      │ │ (веб-краулер)    │
│ порт 8000      │ │ порт 11235       │
└────────────────┘ └──────────────────┘
       │
       ▼
┌─────────────────────────────────────────┐
│ Мультипровайдерный пул LLM              │
│ Ollama · OpenRouter · Groq · Cloudflare │
│ Alibaba · HuggingFace · SambaNova       │
└─────────────────────────────────────────┘


**Ключевые компоненты:**

- **Препроцессор** — раскрывает переменные `{000_боль_текст}` из YAML-файлов
- **Очередь команд** — последовательное выполнение `service:ai → service:file_write → ...`
- **State** — глобальная память workflow между шагами
- **AI-сервер** — единый API для 9+ LLM-провайдеров с автоматическим fallback

---

## 🚀 Quick Start

### Одна команда — и всё работает

**Windows:**
```
git clone https://github.com/kopyrin/ai-reasoning-engine.git
cd ai-reasoning-engine
start.bat
```
**Linux/Mac:**
```
git clone https://github.com/kopyrin/ai-reasoning-engine.git
cd ai-reasoning-engine
./start.sh
```

Скрипт сам:
- Проверит, что Docker Desktop запущен (и запустит, если нет)
- Создаст `.env` из шаблона
- Проверит Python и установит зависимости
- Запустит Ollama (если установлен)
- Поднимет n8n + Crawl4AI в Docker
- Дождётся готовности сервисов
- Установит community-ноду Readability
- Запустит AI-сервер локально (Python, порт 8000)
- Создаст рабочие папки
- Скопирует демо-сценарий `b2b_base` и входные данные
- Откроет n8n в браузере

### После запуска

1. В n8n нажмите **+** (создать workflow)
2. Перетащите файл `core/n8n/master_workflow.json` в окно
3. Нажмите **Execute Workflow**

Через 90 минут в `n8n-files/projects/маркетинг/КАТАЛОГ_СТРАТЕГИЯ/` появятся `глава_001.yaml` … `глава_025.yaml`.

### Предварительные требования

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (для n8n и Crawl4AI)
- Python 3.11+ (для AI-сервера)
- [Ollama](https://ollama.com/) (опционально — для локальных LLM)
- Git

### Troubleshooting

| Ошибка | Решение |
|--------|---------|
| `Docker не запущен` | Скрипт сам откроет Docker Desktop и подождёт |
| `Python не найден` | Установите Python 3.11+ с https://python.org |
| `AI-сервер не отвечает` | Проверьте окно "AI Server" — возможно, ошибка Python |
| `n8n не запустился` | Проверьте: `docker compose logs n8n` |
| `ollama: command not found` | Установите Ollama или используйте облачный провайдер |
| Нода Readability не установлена | Установите вручную: Settings → Community Nodes → Install → `n8n-nodes-html-readability` |

### Локальный запуск AI-сервера (вручную)

```bash
cd core/ai_server
pip install -r ../../requirements.txt
python ai_server.py
```

Сервер запустится на `http://localhost:8000`.

---

## 📊 Сравнение с традиционным подходом

| Что | Консультант | AI Reasoning Engine |
| --- | --- | --- |
| Срок | 4–8 недель | 90 минут |
| Стоимость | 300 000–1 000 000 ₽ | 0 ₽ (ядро) + 14 900 ₽ (сценарий) |
| Повторный запуск | Платить снова | Поменять input → запустить |
| Галлюцинации | Да | Нет (жёсткие промпты «копируй дословно») |
| Масштабирование | Нанять команду | Скопировать сценарий |

---

## 📁 Структура репозитория

```
ai-reasoning-engine/
├── core/                        # 🟢 OPEN-SOURCE (ядро)
│   ├── ai_server/               # FastAPI-сервер для LLM
│   └── n8n/                     # Workflow + templates
│
├── scenarios/                   # 🟡 FREE + 🔴 PAID
│   └── marketing/
│       ├── b2b_base/            # Бесплатный сценарий B2B
│       ├── b2b_checkout/        # Платный (14 900 ₽)
│       └── b2b_leads/           # Платный (14 900 ₽)
│
├── examples/                    # Демо-кейсы с готовыми отчётами
│   ├── furniture_factory/       # Фабрика мебели (B2B)
│   ├── bakery/                  # Булочная (B2C)
│   └── business_consultant/     # Консультант (услуги)
│
├── docs/                        # Документация
│   ├── ARCHITECTURE.md
│   └── SCENARIO_GUIDE.md
│
├── start.bat                    # Автоустановка (Windows)
├── start.sh                     # Автоустановка (Linux/Mac)
├── docker-compose.yml           # Запуск стека одной командой
├── requirements.txt             # Python-зависимости
├── .env.example                 # Шаблон переменных
├── LICENSE
└── README.md                    # Вы здесь
```

---

## 🛒 Платные сценарии

- `b2b_checkout` — рост конверсии на этапе оформления заказа — **14 900 ₽**
- `b2b_leads` — привлечение новых лидов — **14 900 ₽**
- **Пакет «Маркетинг B2B»** (3 сценария) — **29 900 ₽**

👉 [Купить на Boosty](https://boosty.to/)

---

## 🎓 Сценарии

### Бесплатные (open-source)

- `marketing/b2b_base` — стратегия роста на постоянной базе клиентов (25 глав)

### Платные (через Boosty)

- `marketing/b2b_checkout` — рост конверсии на этапе оформления заказа
- `marketing/b2b_leads` — привлечение новых лидов
- `marketing/b2b_new_clients` — привлечение новых B2B-клиентов
- `marketing/b2c_retail` — розничная торговля
- `marketing/manufacturing` — производство
- `hr/onboarding` — онбординг сотрудников
- `hr/performance_review` — оценка эффективности
- `finance/pnl_analysis` — анализ P&L
- `investments/due_diligence` — комплексная проверка
- **Пак «Все отделы»** — 12 сценариев за **99 000 ₽**

---

## 🤝 Нужен сценарий под ваш бизнес?

Ядро открыто — пользуйтесь сами, если сможете.

**Со сложными цепочками рассуждений — ко мне.**

Соберу сценарий под ваш отдел за 2–4 недели. От 150 000 ₽.

📧 **Связь:** [Telegram @kopyrinigor](https://t.me/kopyrinigor)

---

## 📄 Лицензия

Ядро — **Apache 2.0** (можно использовать в коммерции).

Сценарии из `scenarios/` — проприетарные (см. `premium/`).

---

## 🙏 Благодарности

- [n8n](https://n8n.io/) — оркестратор workflow
- [FastAPI](https://fastapi.tiangolo.com/) — AI-сервер
- [Crawl4AI](https://github.com/unclecode/crawl4ai) — веб-краулер
- Все LLM-провайдеры: Ollama, OpenRouter, Groq, Cloudflare, Alibaba, HuggingFace, SambaNova

---

**⭐ Если проект полезен — поставьте звезду на GitHub!**
```
