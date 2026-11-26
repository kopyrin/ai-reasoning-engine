import os, sys, time, logging, threading
os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Optional, List
from facet_analyzer import FacetAnalyzer

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
log = logging.getLogger("ai_bridge")

app = FastAPI(title="AI Bridge")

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
            
        # Для "all" пробуем использовать закэшированный инстанс без модели
        if provider == "all":
            cached_all = _instances.get(("all", None))
            if cached_all is not None:
                _instances[key] = cached_all
                return cached_all
                
        # Создаём новый инстанс (без вложенных блокировок!)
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
    return {"status": "ok"}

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
        err = getattr(analyzer, "last_error", "") or ""
        err_type = getattr(analyzer, "last_error_type", "") or "NO_ANSWER"
        raise HTTPException(
            502,
            f"{err_type}: {err} | provider={provider} model={model} prompt_len={len(prompt)}"
        )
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
    if req.judges < 1:
        raise HTTPException(400, "judges должен быть >= 1")

    provider = (req.provider or "").strip() or "all"
    model = (req.model or "").strip() or None
    # log.info(
        # "chat_completions: provider='%s' model='%s' prompt_len=%s",
        # provider,
        # model,
        # len(prompt),
    # )

    analyzer = get_instance(provider, model)
    # log.info(
        # "запрос | provider=%s model=%s judges=%s prompt_len=%s пул=%s no_models=%s",
        # provider,
        # model,
        # req.judges,
        # len(prompt),
        # [m for _, m in getattr(analyzer, "active_models", [])],
        # analyzer.no_models,
    # )

    if analyzer.no_models:
        raise HTTPException(503, "нет доступных моделей в пуле")

    result = analyzer.ask(prompt, judges=req.judges)

    if result is None:
        err = getattr(analyzer, "last_error", "") or ""
        err_type = getattr(analyzer, "last_error_type", "") or "NO_ANSWER"
        pool = [m for _, m in getattr(analyzer, "active_models", [])]
        detail = (
            f"{err_type}: {err} | provider={provider} "
            f"model={model} prompt_len={len(prompt)} pool={pool}"
        )
        log.error("502 | %s", detail)
        raise HTTPException(502, detail)

    if len(result) == 1:
        content = result[0]["answer"]
    else:
        content = "\n\n".join(
            f"=== {a['model']} ===\n{a['answer']}" for a in result
        )

    # log.info(
        # "ответ | models=%s chars=%s",
        # [a["model"] for a in result],
        # len(content or ""),
    # )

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
    warmup = FacetAnalyzer(report=report, provider="all", model=None)
    warmup._ensure_model()
    elapsed = time.perf_counter() - t0
    
    if warmup.no_models:
        log.warning("НЕ НАЙДЕНО НИ ОДНОЙ РАБОЧЕЙ МОДЕЛИ!")
    else:
        log.info(f"Пул «all» собран за {elapsed:.1f} сек. Моделей: {len(warmup.active_models)}")
        
    with _instances_lock:
        _instances[("all", None)] = warmup
        
    log.info("=== Сервер запущен на порту 8000 ===")
    uvicorn.run(app, host="0.0.0.0", port=8000,
    access_log=False,      
    log_level="warning", 
    )