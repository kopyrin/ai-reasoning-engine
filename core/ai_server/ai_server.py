import os, sys, time, logging, threading
os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import Optional, List
from facet_analyzer import FacetAnalyzer
from pathlib import Path
import subprocess

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
log = logging.getLogger("ai_bridge")

app = FastAPI(title="AI Bridge & Report Server")

# ── Пути ──
ROOT_DIR = Path(__file__).parent.parent.parent.resolve()

def load_env():
    env_path = ROOT_DIR / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ[k.strip()] = v.strip()

load_env()
ACTIVE_PROJECT = os.environ.get("ACTIVE_PROJECT", "marketing")
OUTPUT_DIR = ROOT_DIR / "projects" / ACTIVE_PROJECT / "output"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Раздаем папку с отчетами по адресу /files
app.mount("/files", StaticFiles(directory=str(OUTPUT_DIR)), name="files")

_instances = {}
_instances_lock = threading.Lock()

def report(msg):
    log.info(msg)

def get_instance(provider, model):
    key = (provider, model)
    with _instances_lock:
        instance = _instances.get(key)
        if instance is not None:
            return instance
        if provider == "all":
            cached_all = _instances.get(("all", None))
            if cached_all is not None:
                _instances[key] = cached_all
                return cached_all
        log.info(f"Создаю новый инстанс: provider={provider}, model={model}")
        instance = FacetAnalyzer(report=report, provider=provider, model=model)
        _instances[key] = instance
        return instance

class GenerateRequest(BaseModel):
    provider: Optional[str] = None
    model: Optional[str] = None
    judges: int = 1
    prompt: str

class Answer(BaseModel):
    model: str
    answer: str

class GenerateResponse(BaseModel):
    answers: List[Answer]

class ChatMessage(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    model: Optional[str] = None
    provider: Optional[str] = None
    judges: int = 1
    messages: List[ChatMessage]

@app.get("/health")
def health():
    # Ищем инстанс "all"
    with _instances_lock:
        analyzer = _instances.get(("all", None))
    
    # Если инстанс еще не создан (сервер только поднялся) или пул пуст
    if not analyzer or analyzer.no_models:
        return {"status": "error", "message": "Нет доступных моделей", "models_count": 0}
        
    # Достаем список активных моделей
    models = [m for _, m in getattr(analyzer, "active_models", [])]
    
    return {
        "status": "ok", 
        "project": ACTIVE_PROJECT,
        "models_count": len(models),
        "models": models
    }

# ── РОУТЫ ДЛЯ ГЕНЕРАЦИИ ОТЧЕТОВ ──
@app.post("/api/generate-report/4")
def generate_report_4():
    script_path = ROOT_DIR / "core" / "ai_server" / "report_4_chapter.py"
    if not script_path.exists():
        raise HTTPException(404, "report_4_chapter.py не найден")
    
    try:
        # Запускаем скрипт БЕЗ захвата вывода (чтобы не было проблем с кодировкой Windows)
        subprocess.run(
            [sys.executable, str(script_path)],
            cwd=str(script_path.parent),
            check=False
        )
        
        # Проверяем, есть ли свежие файлы в OUTPUT_DIR
        recent_files = []
        if OUTPUT_DIR.exists():
            now = time.time()
            for f in OUTPUT_DIR.glob("*.docx"):
                if now - f.stat().st_mtime < 120:
                    recent_files.append(f.name)
        
        if recent_files:
            return {"status": "success", "message": f"Созданы файлы: {recent_files}"}
        raise HTTPException(500, "Скрипт отработал, но файлы не найдены.")
    except Exception as e:
        log.error(f"Ошибка при вызове скрипта: {e}")
        raise HTTPException(500, str(e))

@app.post("/api/generate-report/12")
def generate_report_12():
    script_path = ROOT_DIR / "core" / "ai_server" / "report_12_chapter.py"
    if not script_path.exists():
        raise HTTPException(404, "report_12_chapter.py не найден")
    
    try:
        subprocess.run(
            [sys.executable, str(script_path)],
            cwd=str(script_path.parent),
            check=False
        )
        
        recent_files = []
        if OUTPUT_DIR.exists():
            now = time.time()
            for f in OUTPUT_DIR.glob("*.docx"):
                if now - f.stat().st_mtime < 120:
                    recent_files.append(f.name)
        
        if recent_files:
            return {"status": "success", "message": f"Созданы файлы: {recent_files}"}
        raise HTTPException(500, "Скрипт отработал, но файлы не найдены.")
    except Exception as e:
        log.error(f"Ошибка при вызове скрипта: {e}")
        raise HTTPException(500, str(e))

# ── ОСНОВНЫЕ РОУТЫ ИИ ──
@app.post("/generate", response_model=GenerateResponse)
def generate(req: GenerateRequest):
    if not req.prompt or not req.prompt.strip():
        raise HTTPException(400, "prompt пуст")
    if req.judges < 1:
        raise HTTPException(400, "judges должен быть >= 1")
    analyzer = get_instance(req.provider, req.model)
    if analyzer.no_models:
        raise HTTPException(503, "нет доступных моделей")
    result = analyzer.ask(req.prompt, judges=req.judges)
    if result is None:
        raise HTTPException(502, "Нет ответа от модели")
    return GenerateResponse(answers=[Answer(**a) for a in result])

@app.post("/v1/chat/completions")
def chat_completions(req: ChatRequest):
    prompt = ""
    for m in req.messages:
        if m.role == "user":
            prompt = m.content
    if not prompt and req.messages:
        prompt = req.messages[-1].content

    if not prompt or not prompt.strip():
        raise HTTPException(400, "пустой запрос")

    provider = (req.provider or "").strip() or "all"
    model = (req.model or "").strip() or None

    analyzer = get_instance(provider, model)
    if analyzer.no_models:
        raise HTTPException(503, "нет доступных моделей в пуле")

    result = analyzer.ask(prompt, judges=req.judges)

    if result is None:
        raise HTTPException(502, "Ошибка генерации")

    if len(result) == 1:
        content = result[0]["answer"]
    else:
        content = "\n\n".join(f"=== {a['model']} ===\n{a['answer']}" for a in result)

    return {
        "id": "ai-bridge",
        "object": "chat.completion",
        "choices": [{
            "index": 0,
            "message": {"role": "assistant", "content": content},
            "finish_reason": "stop",
        }],
    }

if __name__ == "__main__":
    import uvicorn
    log.info("=== Предварительная сборка пула моделей ===")
    t0 = time.perf_counter()
    warmup = FacetAnalyzer(report=report, provider=os.getenv("AI_PROVIDER", "ollama"), model=os.getenv("AI_MODEL"))
    warmup._ensure_model()
    elapsed = time.perf_counter() - t0
    if warmup.no_models:
        log.warning("НЕ НАЙДЕНО НИ ОДНОЙ РАБОЧЕЙ МОДЕЛИ!")
    else:
        models_list = [m for _, m in warmup.active_models]
        log.info(f"Пул «all» собран за {elapsed:.1f} сек. Моделей: {len(warmup.active_models)}")
        log.info(f"Активные модели: {models_list}")
    with _instances_lock:
        _instances[("all", None)] = warmup
    log.info("=== Сервер запущен на порту 8000 ===")
    uvicorn.run(app, host="0.0.0.0", port=8000, access_log=False, log_level="warning")