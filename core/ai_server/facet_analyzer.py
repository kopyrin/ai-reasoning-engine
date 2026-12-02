import os
import re
import requests
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
import time
import json
from datetime import datetime
from pathlib import Path
import atexit
from dotenv import load_dotenv

load_dotenv()

# ============================================================
# ВНЕШНЯЯ КОНФИГУРАЦИЯ (из .env)
# ============================================================
# Провайдер по умолчанию
AI_PROVIDER = os.getenv("AI_PROVIDER", "ollama").lower()

# Ключи API: сначала ищем ключ для конкретного провайдера,
# затем fallback на общий AI_API_KEY.
def _get_api_key(provider: str) -> str:
    provider_key = os.getenv(f"{provider.upper()}_API_KEY", "")
    if provider_key:
        return provider_key
    return os.getenv("AI_API_KEY", "")

# Базовый URL (опционально переопределяет дефолтный URL провайдера)
AI_BASE_URL = os.getenv("AI_BASE_URL", "").strip()

# Модель (опционально переопределяет фильтр моделей провайдера)
AI_MODEL = os.getenv("AI_MODEL", "").strip()

# Температура
AI_TEMPERATURE = float(os.getenv("AI_TEMPERATURE", "0"))

# Параметры Ollama
AI_NUM_CTX = int(os.getenv("AI_NUM_CTX", "2048"))
AI_NUM_PREDICT = int(os.getenv("AI_NUM_PREDICT", "512"))

# ============================================================
# AI PROVIDERS (шаблоны; ключи и URL подставляются из .env)
# ============================================================
AI_PROVIDERS = {
    "ollama": {
        "url": "http://localhost:11434/v1/chat/completions",
        "models_url": "http://localhost:11434/api/tags",
        "key": "",  # подставится из .env
        "models_key": "models",
        "model_field": "name",
        "stream": False,
        "temperature": True,
        "reasoning": False,
        "exclude_prefixes": [],
        "exclude_contains": [],
        "model_filter": {
            "values": [],      # подставится из AI_MODEL, если задан
            "prefix": [],
            "suffix": [],
            "contains": [],
            "exclude": []
        },
        "options": {
            "num_ctx": AI_NUM_CTX,
            "num_predict": AI_NUM_PREDICT,
        },
    },
    "openrouter": {
        "url": "https://openrouter.ai/api/v1/chat/completions",
        "models_url": "https://openrouter.ai/api/v1/models",
        "key": "",
        "models_key": "data",
        "model_field": "id",
        "stream": False,
        "temperature": True,
        "reasoning": False,
        "exclude_prefixes": [],
        "exclude_contains": [
            "embedding", "embed", "rerank", "tts", "whisper",
            "vision", "image", "moderation", "audio"
        ],
        "model_filter": {"values": [], "prefix": [], "suffix": [], "contains": [], "exclude": []}
    },
    "groq": {
        "url": "https://api.groq.com/openai/v1/chat/completions",
        "models_url": "https://api.groq.com/openai/v1/models",
        "key": "",
        "models_key": "data",
        "model_field": "id",
        "stream": False,
        "temperature": True,
        "reasoning": False,
        "exclude_prefixes": [],
        "exclude_contains": [
            "embedding", "embed", "rerank", "tts", "whisper",
            "vision", "image", "moderation", "audio",
            "prompt-guard", "orpheus"
        ],
        "model_filter": {
            "values": [], "prefix": [], "suffix": [], "contains": [],
            "exclude": [
                "openai/gpt-oss-safeguard-20b", "allam-2-7b",
                "groq/compound-mini", "openai/gpt-oss-20b",
            ]
        }
    },
    "huggingface": {
        "url": "https://router.huggingface.co/v1/chat/completions",
        "models_url": "https://router.huggingface.co/v1/models",
        "key": "",
        "models_key": "data",
        "model_field": "id",
        "stream": False,
        "temperature": True,
        "reasoning": False,
        "exclude_prefixes": [],
        "exclude_contains": [
            "embedding", "embed", "rerank", "tts", "whisper",
            "vision", "image", "moderation", "audio"
        ],
        "model_filter": {"values": [], "prefix": [], "suffix": ["free"], "contains": [], "exclude": []}
    },
    "tokenrouter": {
        "url": "https://api.tokenrouter.com/v1/chat/completions",
        "models_url": None,
        "models": ["z-ai/glm-5.3-free"],
        "key": "",
        "models_key": "data",
        "model_field": "id",
        "stream": False,
        "temperature": True,
        "reasoning": False,
        "exclude_prefixes": [],
        "exclude_contains": [
            "embedding", "embed", "rerank", "tts", "whisper",
            "vision", "image", "moderation", "audio"
        ],
        "model_filter": {
            "values": ["nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"],
            "prefix": [], "suffix": [], "contains": [], "exclude": []
        }
    },
    "alibaba": {
        "url": "https://llm-97sm6wobqxie76ta.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1/chat/completions",
        "models_url": "https://dashscope-intl.aliyuncs.com/api/v1/deployments/models",
        "key": "",
        "models_key": "output.models",
        "model_field": "model_name",
        "total_key": "output.total",
        "pagination": {
            "param": "page_no", "size_param": "page_size",
            "page_size": 100, "params": {"version": "v1.0", "model_source": "base"}
        },
        "stream": False, "temperature": True, "reasoning": False,
        "exclude_prefixes": [],
        "exclude_contains": [
            "embedding", "embed", "rerank", "tts", "whisper",
            "vision", "image", "moderation", "audio"
        ],
        "model_filter": {"values": [], "prefix": [], "suffix": [], "contains": [], "exclude": []}
    },
    "sambanova": {
        "url": "https://api.sambanova.ai/v1/chat/completions",
        "models_url": "https://api.sambanova.ai/v1/models",
        "key": "",
        "models_key": "data",
        "model_field": "id",
        "stream": False, "temperature": True, "reasoning": False,
        "exclude_prefixes": [],
        "exclude_contains": [
            "embedding", "embed", "rerank", "tts", "whisper",
            "audio", "vision", "image", "moderation", "safety"
        ],
        "model_filter": {"values": [], "prefix": [], "suffix": [], "contains": [], "exclude": []},
        "lowercase_model_ids": False,
    },
    "cloudflare": {
        "url": "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1/chat/completions",
        "models_url": "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/models/search",
        "account_id": os.getenv("CLOUDFLARE_ACCOUNT_ID", ""),
        "key": "",
        "models_key": "result",
        "model_field": "name",
        "stream": False, "temperature": True, "reasoning": False,
        "task_filter": "Text Generation",
        "exclude_properties": ["require_workers_paid"],
        "exclude_prefixes": [],
        "exclude_contains": [
            "embedding", "embed", "rerank", "tts", "whisper",
            "vision", "image", "moderation", "audio"
        ],
        "exclude_tags": ["moderation", "safety", "content-filtering", "guardrails"],
        "model_filter": {"values": [], "prefix": [], "suffix": [], "contains": [], "exclude": []}
    },
    "kilo": {
        "url": "https://api.kilo.ai/api/gateway/chat/completions",
        "models_url": "https://api.kilo.ai/api/gateway/models",
        "account_id": "",
        "key": "",
        "models_key": "data",
        "model_field": "id",
        "stream": False, "temperature": True, "reasoning": False,
        "task_filter": "",
        "exclude_properties": [],
        "exclude_prefixes": [],
        "exclude_contains": [
            "embedding", "embed", "rerank", "tts", "whisper",
            "vision", "image", "moderation", "audio"
        ],
        "exclude_tags": [],
        "model_filter": {"values": [], "prefix": [], "suffix": ["free"], "contains": [], "exclude": []}
    },
}

# ============================================================
# Подстановка ключей и URL из .env в активный провайдер
# ============================================================
def _apply_env_overrides():
    """
    Применяет переменные из .env к конфигурации провайдеров:
      - AI_API_KEY / {PROVIDER}_API_KEY -> key
      - AI_BASE_URL -> url (если задан)
      - AI_MODEL -> model_filter.values (если задан)
    """
    for name, cfg in AI_PROVIDERS.items():
        # Ключ
        cfg["key"] = _get_api_key(name)

        # Базовый URL (переопределяет дефолтный)
        if AI_BASE_URL:
            cfg["url"] = AI_BASE_URL

        # Модель: если AI_MODEL задан — подставляем в values фильтра
        if AI_MODEL and name == AI_PROVIDER:
            cfg["model_filter"]["values"] = [AI_MODEL]

_apply_env_overrides()

# ============================================================
# Тонкие настройки (в коде, меняются редко)
# ============================================================
AI_TIMEOUT = 12000          # время на ответ ИИ в нормальном запросе (мс)
AI_TEST_TIMEOUT = 180       # время на тестовый запрос при формировании пула (с)
AI_MAX_ATTEMPTS = 5
AI_MODEL_POOL_SIZE = 100
RETEST_BAD_MODELS = False
BAD_MODEL_RETEST_DAYS = 3
VALIDATE_JSON_RESPONSE = False
MIN_VOTES = 1

TEMPORARY_AI_ERRORS = {
    "ReadTimeout", "ConnectTimeout", "ConnectionError", "HTTP429_RATELIMIT",
}

# ============================================================
# КОНСОЛЬНЫЙ СТАТУС
# ============================================================
CONSOLE_VERBOSE = True

def console_status(text):
    if not CONSOLE_VERBOSE:
        return
    print(f"\r{text:<80}", end="", flush=True)

def console_line(text=""):
    if not CONSOLE_VERBOSE:
        return
    print(text)

# ============================================================
# ОЧИСТКА ОТВЕТА ОТ СЛУЖЕБНЫХ БЛОКОВ
# ============================================================
RE_THINK_CLOSED = re.compile(
    r"<think(?:ing)?\b[^>]*>.*?</think(?:ing)?\s*>",
    re.DOTALL | re.IGNORECASE,
)
RE_THINK_OPEN = re.compile(
    r"<think(?:ing)?\b[^>]*>.*\Z",
    re.DOTALL | re.IGNORECASE,
)
RE_FENCE_PYTHON = re.compile(
    r"^\s*```(?:python|py)\s*\n(.*?)^\s*```\s*$",
    re.DOTALL | re.IGNORECASE | re.MULTILINE,
)
RE_FENCE_PYTHON_OPEN = re.compile(
    r"^\s*```(?:python|py)\s*\n.*\Z",
    re.DOTALL | re.IGNORECASE | re.MULTILINE,
)
RE_FENCE_LINE = re.compile(
    r"^\s*```(?:yaml|yml|json|text|markdown|md)?\s*$",
    re.IGNORECASE | re.MULTILINE,
)
RE_LANG_WORD = re.compile(
    r"^\s*(?:python|yaml|yml)\s*$",
    re.IGNORECASE | re.MULTILINE,
)

def clean_ai_text(text):
    if not isinstance(text, str):
        return text
    text = RE_THINK_CLOSED.sub(" ", text)
    text = RE_THINK_OPEN.sub(" ", text)
    text = RE_FENCE_PYTHON.sub(" ", text)
    text = RE_FENCE_PYTHON_OPEN.sub(" ", text)
    text = RE_FENCE_LINE.sub(" ", text)
    text = RE_LANG_WORD.sub(" ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()

def has_service_residue(text):
    if not isinstance(text, str):
        return False
    return ("`" in text) or ("<think" in text.lower())


# ============================================================
# FacetAnalyzer
# ============================================================
class FacetAnalyzer:

    def __init__(self, report, provider=None, model=None):
        self.report = report

        if provider == "all":
            self.provider = "all"
            provider_names = list(AI_PROVIDERS.keys())
        else:
            self.provider = provider or AI_PROVIDER
            provider_names = [self.provider]

        self._providers = {}
        for name in provider_names:
            cfg = dict(AI_PROVIDERS[name])
            url = cfg["url"]
            models_url = cfg["models_url"]
            account_id = cfg.get("account_id")
            if account_id:
                url = url.format(account_id=account_id)
                if models_url:
                    models_url = models_url.format(account_id=account_id)
            headers = {"Content-Type": "application/json"}
            key = cfg.get("key")
            if key:
                headers["Authorization"] = f"Bearer {key}"
            cfg["url"] = url
            cfg["models_url"] = models_url
            cfg["headers"] = headers
            self._providers[name] = cfg

        self.model = model
        self.no_models = False
        self.temperature = AI_TEMPERATURE
        self.timeout = AI_TIMEOUT
        self.test_timeout = AI_TEST_TIMEOUT
        self.max_attempts = AI_MAX_ATTEMPTS

        self.session = requests.Session()
        self.session.trust_env = False

        self.models = []
        self.active_models = []
        self._pool_lock = threading.Lock()
        self._states_lock = threading.Lock()
        self._local = threading.local()
        self._load_model_states()

    @property
    def last_error(self):
        return getattr(self._local, "last_error", "")

    @last_error.setter
    def last_error(self, value):
        self._local.last_error = value

    @property
    def last_error_type(self):
        return getattr(self._local, "last_error_type", None)

    @last_error_type.setter
    def last_error_type(self, value):
        self._local.last_error_type = value

    # =========================================================
    # ПУБЛИЧНЫЙ ИНТЕРФЕЙС
    # =========================================================
    def ask(self, prompt, judges=1):
        if not prompt:
            return None
        if judges < 1:
            return None

        if not self.active_models:
            self._ensure_model()
        if not self.active_models:
            return None

        answers = []
        used = set()
        while len(answers) < judges:
            with self._pool_lock:
                candidates = [m for m in self.active_models if m not in used]
            if not candidates:
                break
            models = candidates[:judges]
            if not models:
                break
            used.update(models)

            with ThreadPoolExecutor(max_workers=len(models)) as executor:
                futures = {}
                for entry in models:
                    payload = self._build_payload(entry, prompt)
                    _, model = entry
                    prompt_len = len(prompt) if isinstance(prompt, str) else 0
                    if prompt_len > 10000:
                        console_line(f"AI DEBUG: БОЛЬШОЙ PROMPT | {prompt_len} символов")
                        console_line(f"AI DEBUG: начало prompt: {prompt[:500]}")
                        console_line(f"AI DEBUG: конец prompt: {prompt[-500:]}")
                    future = executor.submit(self._judge_request, entry, payload)
                    futures[future] = entry

                for future in as_completed(futures):
                    try:
                        entry, content, error_type = future.result()
                    except Exception:
                        continue
                    _, model = entry
                    if content is None:
                        console_status(f"AI: {model} | ответ не получен: {error_type}")
                        if error_type and error_type not in TEMPORARY_AI_ERRORS:
                            self._deactivate_model(entry, error_type)
                        continue
                    answers.append({"model": model, "answer": content})
                    console_status(f"AI: {model} | ответ принят ({len(answers)}/{judges})")
                    if len(answers) >= judges:
                        break

        if len(answers) < judges:
            return None
        return answers[:judges]

    def _judge_request(self, entry, payload):
        provider, model = entry
        t0 = time.perf_counter()
        content, error_type = self._send_request(
            payload, retry_on_429=True, timeout=self.timeout, provider=provider
        )
        elapsed = time.perf_counter() - t0
        console_status(f"AI: {model} | HTTP: {elapsed:.2f} сек")
        return entry, content, error_type

    def _deactivate_model(self, entry, error_type):
        provider, model = entry
        with self._pool_lock:
            if entry in self.active_models:
                self.active_models.remove(entry)
        self._save_model_state(provider, model, status=error_type, parameters="")
        console_status(f"AI: {model} | исключена из пула: {error_type}")

    # =========================================================
    # ПОДГОТОВКА МОДЕЛЕЙ
    # =========================================================
    def _ensure_model(self):
        if self.model and self.provider != "all":
            with self._pool_lock:
                if not self.active_models:
                    self.active_models = [(self.provider, self.model)]
            return True

        with self._pool_lock:
            has_active = bool(self.active_models)
        if has_active:
            return True

        self._load_models()
        if not self.models:
            self.no_models = True
            self.report("Не найдено ни одной доступной модели.")
            return False

        self.active_models = self._find_working_models(AI_MODEL_POOL_SIZE)
        if not self.active_models:
            self.no_models = True
            self.report("Не найдено ни одной рабочей модели.")
            return False
        return True

    def _load_models(self):
        self.models.clear()
        for provider, config in self._providers.items():
            self._load_provider_models(provider, config)
        self.models = list(dict.fromkeys(self.models))
        console_status(f"Получено моделей: {len(self.models)}")
        return self.models

    def _load_provider_models(self, provider, config):
        try:
            if not config["models_url"]:
                configured_models = config.get("models", [])
                if configured_models:
                    self.models.extend((provider, m) for m in configured_models)
                    console_status(f"Модели из конфигурации ({provider}): {len(configured_models)}")
                    return
                console_status(f"У провайдера {provider} нет URL списка моделей и не задан список моделей.")
                return

            pagination = config.get("pagination")
            page_param = size_param = page_size = None
            fixed_params = {}
            if pagination:
                page_param = pagination.get("param", "page")
                size_param = pagination.get("size_param", "page_size")
                page_size = pagination.get("page_size", 100)
                fixed_params = pagination.get("params", {})

            page_no = 1
            while True:
                params = dict(fixed_params)
                if page_param:
                    params[page_param] = page_no
                    if size_param:
                        params[size_param] = page_size
                response = self.session.get(
                    config["models_url"],
                    headers=config["headers"],
                    params=params or None,
                    timeout=self.timeout
                )
                response.raise_for_status()
                data = response.json()
                models_data = self._get_path(data, config["models_key"], [])
                for item in models_data:
                    entry = self._extract_model(item, config, provider)
                    if entry is not None:
                        self.models.append(entry)
                if not page_param or not models_data or len(models_data) < page_size:
                    break
                total = self._get_path(data, config.get("total_key"), None)
                if total and len(self.models) >= total:
                    break
                page_no += 1
        except Exception as e:
            self.last_error = str(e)
            self.report(f"Не удалось получить список моделей ({provider}).")
            self.report(f"{type(e).__name__}: {e}")

    @staticmethod
    def _get_path(data, key, default=None):
        if not key:
            return default
        current = data
        for part in key.split("."):
            if not isinstance(current, dict):
                return default
            current = current.get(part)
            if current is None:
                return default
        return current

    def _extract_model(self, item, config, provider):
        if not isinstance(item, dict):
            return None
        model = item.get(config["model_field"], "")
        if not model:
            return None
        if config.get("lowercase_model_ids", True):
            model = model.lower()

        task_filter = config.get("task_filter")
        if task_filter:
            task = item.get("task", {})
            task_name = task.get("name", "")
            if task_name != task_filter:
                return None
            exclude_tags = config.get("exclude_tags", [])
            if exclude_tags:
                tags = item.get("tags", [])
                if any(t in exclude_tags for t in tags):
                    return None

        exclude_properties = config.get("exclude_properties", [])
        if exclude_properties:
            properties = item.get("properties", [])
            property_ids = {p.get("property_id") for p in properties}
            if any(p in property_ids for p in exclude_properties):
                return None

        if any(model.startswith(p) for p in config["exclude_prefixes"]):
            return None
        if any(t in model for t in config["exclude_contains"]):
            return None

        model_filter = config.get("model_filter", {})
        values = model_filter.get("values", [])
        if values and model not in values:
            return None
        prefixes = model_filter.get("prefix", [])
        if prefixes and not any(model.startswith(p) for p in prefixes):
            return None
        suffixes = model_filter.get("suffix", [])
        if suffixes and not any(model.endswith(s) for s in suffixes):
            return None
        contains = model_filter.get("contains", [])
        if contains and not any(t in model for t in contains):
            return None
        exclude = model_filter.get("exclude", [])
        if any(t in model for t in exclude):
            return None

        key = f"{provider}|{model}"
        state = self.bad_models.get(key)
        if state and state["status"] != "WORKING" and not RETEST_BAD_MODELS:
            try:
                checked_at = datetime.strptime(state["checked_at"], "%Y-%m-%d %H:%M:%S")
                age_days = (datetime.now() - checked_at).total_seconds() / 86400
            except Exception:
                age_days = 999
            if age_days < BAD_MODEL_RETEST_DAYS:
                return None
        return (provider, model)

    def _find_working_models(self, count):
        active = []
        for entry in self.models:
            provider, model = entry
            console_status(f"AI: проверка пула | {len(active)}/{count}")
            ok = self._test_model(entry)
            if ok:
                active.append(entry)
                self._save_model_state(provider, model, status="WORKING", parameters="")
            else:
                status = self.last_error_type or "UNKNOWN"
                if self._can_blacklist(status):
                    self._save_model_state(provider, model, status=status, parameters="")
            console_status(f"AI: проверка пула | {len(active)}/{count}")
            if len(active) >= count:
                break
        console_status(f"AI-пул готов: {len(active)} рабочих моделей | для одного пакета: {MIN_VOTES} судьи")
        return active

    def _test_model(self, entry):
        provider, model = entry
        if VALIDATE_JSON_RESPONSE:
            prompt = """
Верни строго JSON-массив из четырёх объектов:
[
    {"слово": "chair", "группы": []},
    {"слово": "table", "группы": []},
    {"слово": "red", "группы": []},
    {"слово": "computer", "группы": []}
]
Не добавляй пояснений. Верни только JSON.
""".strip()
        else:
            prompt = "Ответь: ок"

        payload = self._build_payload(entry, prompt)
        content, error_type = self._send_request(
            payload, retry_on_429=False, timeout=self.test_timeout, provider=provider
        )
        if content is None:
            console_line("")
            console_line(f"AI: модель {model} | тест HTTP: {error_type}")
            return False

        if VALIDATE_JSON_RESPONSE:
            try:
                if not self._validate_model_test_response(content):
                    console_line("")
                    console_line(f"AI: модель {model} | тест FAILED: INVALID_AI_RESPONSE")
                    return False
                console_status(f"AI: модель {model} | тест OK")
                return True
            except Exception as e:
                console_line("")
                console_line(f"AI: модель {model} | тест FAILED: {type(e).__name__}: {e}")
                return False

        console_status(f"AI: модель {model} | тест OK")
        return True

    def _validate_model_test_response(self, content):
        if not content:
            return False
        content = content.strip()
        if content.startswith("```"):
            lines = content.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            content = "\n".join(lines).strip()
        try:
            result = json.loads(content)
        except json.JSONDecodeError:
            return False
        if not isinstance(result, list) or not result:
            return False
        for item in result:
            if not isinstance(item, dict):
                return False
            if not isinstance(item.get("слово"), str):
                return False
            if not isinstance(item.get("группы"), list):
                return False
        return True

    # =========================================================
    # СОСТОЯНИЕ МОДЕЛЕЙ
    # =========================================================
    def _load_model_states(self):
        self.bad_models = {}
        path = Path("output/bad_models.txt")
        if not path.exists():
            return
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = [x.strip() for x in line.split("|")]
            if len(parts) < 5:
                continue
            provider, model, status, parameters, checked_at = parts[:5]
            key = f"{provider}|{model}"
            self.bad_models[key] = {
                "provider": provider, "model": model,
                "status": status, "parameters": parameters,
                "checked_at": checked_at
            }

    def _save_model_state(self, provider, model, status=None, parameters=""):
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if status is None:
            status = self.last_error_type or "UNKNOWN"
        key = f"{provider}|{model}"
        with self._states_lock:
            self.bad_models[key] = {
                "provider": provider, "model": model,
                "status": status, "parameters": parameters,
                "checked_at": now
            }

    def flush_states(self):
        with self._states_lock:
            snapshot = dict(self.bad_models)
        path = Path("output/bad_models.txt")
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = []
        for item in sorted(snapshot.values(), key=lambda x: (x["provider"], x["model"])):
            lines.append(
                f'{item["provider"]} | {item["model"]} | '
                f'{item["status"]} | {item["parameters"]} | '
                f'{item["checked_at"]}'
            )
        path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")

    def close(self):
        self.flush_states()
        self.session.close()

    def __del__(self):
        try:
            self.flush_states()
        except Exception:
            pass

    def _can_blacklist(self, error_type=None):
        if error_type is None:
            error_type = self.last_error_type
        if error_type is None:
            return False
        return error_type not in TEMPORARY_AI_ERRORS

    # =========================================================
    # ФОРМИРОВАНИЕ ЗАПРОСА
    # =========================================================
    def _build_payload(self, entry, prompt):
        provider, model = entry
        config = self._providers[provider]
        messages = [{"role": "user", "content": prompt}]
        if provider == "ollama":
            messages.insert(0, {"role": "system", "content": "/no_think"})
        payload = {
            "model": model,
            "messages": messages,
            "stream": config["stream"]
        }
        if config.get("temperature"):
            payload["temperature"] = self.temperature
        if config.get("reasoning"):
            payload["reasoning"] = {"enabled": False}
        options = config.get("options")
        if options:
            payload["options"] = options
        payload_size = len(json.dumps(payload, ensure_ascii=False))
        console_line("")
        console_line(
            f"provider={provider} | model={model} | "
            f"prompt_len={len(prompt)} | payload_size={payload_size}"
        )
        return payload

    # =========================================================
    # HTTP
    # =========================================================
    def _send_request(self, payload, retry_on_429=True, timeout=None, provider=None):
        attempt = 0
        while True:
            attempt += 1
            response = self._send_http_request(payload, timeout=timeout, provider=provider)
            if response is None:
                return None, "HTTP_REQUEST"
            try:
                result, error_type = self._handle_http_response(response)
                if result == "retry":
                    if not retry_on_429:
                        return None, error_type
                    if attempt >= self.max_attempts:
                        return None, error_type
                    self._sleep_retry_after(response)
                    continue
                if result is not True:
                    return None, error_type
                data = self._parse_http_json(response)
                if data is None:
                    return None, "INVALID_JSON"
                content = self._extract_content(data)
                if content is None:
                    return None, "EMPTY_CONTENT"
                return content, None
            finally:
                response.close()

    @staticmethod
    def _sleep_retry_after(response, default=15):
        delay = default
        value = response.headers.get("Retry-After")
        if value:
            try:
                delay = float(value)
            except ValueError:
                try:
                    retry_at = datetime.strptime(value, "%a, %d %b %Y %H:%M:%S GMT")
                    delay = max(0, (retry_at - datetime.utcnow()).total_seconds())
                except ValueError:
                    delay = default
        if delay < 0:
            delay = 0
        time.sleep(delay)

    def _send_http_request(self, payload, timeout=None, provider=None):
        self.last_error = ""
        self.last_error_type = None
        config = self._providers[provider]
        url = config["url"]
        headers = config["headers"]
        try:
            response = self.session.post(
                url, headers=headers, json=payload,
                timeout=timeout if timeout is not None else self.timeout
            )
            if response.status_code == 429:
                console_line("")
        except Exception as e:
            self.last_error = str(e)
            self.last_error_type = type(e).__name__
            return None
        return response

    HTTP429_QUOTA_MARKERS = (
        "tokens per day", "per day limit", "daily limit", "limit_rpd",
        "quota", "insufficient balance", "insufficient credits", "no credits",
        "billing", "payment required", "payment method", "card",
        "over your", "exceeded your", "beyond your", "free tier",
        "premium", "deactivated", "suspended",
    )
    HTTP429_RATELIMIT_MARKERS = (
        "rate limit", "rate_limit", "too many requests", "too frequent",
        "requests per minute", "tokens per minute", "limit_rpm", "limit_tpm",
        "try again later", "retry", "temporarily", "slow down",
    )

    def _handle_http_response(self, response):
        if response.status_code == 429:
            error_type = self._classify_http_429(response)
            if error_type == "HTTP429_QUOTA":
                return False, error_type
            return "retry", error_type
        if response.status_code != 200:
            error_type = f"HTTP{response.status_code}"
            try:
                error = response.json()["error"]["message"]
            except (ValueError, KeyError, TypeError):
                error = response.text
            return False, error_type
        return True, None

    @staticmethod
    def _classify_http_429(response):
        retry_after = response.headers.get("Retry-After")
        if retry_after:
            return "HTTP429_RATELIMIT"
        try:
            text = response.text.lower()
        except Exception:
            text = ""
        for marker in FacetAnalyzer.HTTP429_QUOTA_MARKERS:
            if marker in text:
                return "HTTP429_QUOTA"
        for marker in FacetAnalyzer.HTTP429_RATELIMIT_MARKERS:
            if marker in text:
                return "HTTP429_RATELIMIT"
        return "HTTP429_RATELIMIT"

    def _parse_http_json(self, response):
        try:
            data = response.json()
        except ValueError as e:
            self.last_error = str(e)
            self.last_error_type = "INVALID_JSON"
            self.report(f"{type(e).__name__}: {e}")
            return None
        if "error" in data:
            self.last_error = str(data.get("error"))
            self.last_error_type = "AI_ERROR"
            return None
        return data

    def _extract_content(self, data):
        try:
            choices = data.get("choices")
            if not choices:
                self.last_error = "В ответе отсутствует choices."
                self.last_error_type = "INVALID_RESPONSE"
                return None
            message = choices[0].get("message", {})
            content = message.get("content")
            if content is None:
                self.last_error = "В ответе отсутствует message.content."
                self.last_error_type = "INVALID_RESPONSE"
                return None
            if isinstance(content, str):
                content = clean_ai_text(content)
                if has_service_residue(content):
                    content = re.sub(r"^.*```.*$", "", content, flags=re.MULTILINE)
                    content = re.sub(r"\n{3,}", "\n\n", content).strip()
                if "<think" in content.lower():
                    self.last_error = "В ответе остались служебные блоки."
                    self.last_error_type = "INVALID_RESPONSE"
                    return None
            return content
        except Exception as e:
            self.last_error = str(e)
            self.last_error_type = type(e).__name__
            return None