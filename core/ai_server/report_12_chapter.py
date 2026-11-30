# ===========================================
# Сборка читаемого DOCX по главам маркетингового цикла
#
# Правила вёрстки зашиты в этот файл:
#   - никакого JSON / Python / YAML в теле отчёта
#   - без захардкоженной карточки: документ начинается с содержания
#   - однотипные объекты → таблицы
#   - факты не дублируются из главы в главу
#   - сообщения клиенту → цитата
#   - единая типографика
#
# Запуск:
#   python generate_report_docx.py
# ===========================================
from __future__ import annotations
import ast, io, json, os, re, sys
from datetime import datetime
from pathlib import Path
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

# ── Динамические пути ──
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
DATA_DIR = ROOT_DIR / "projects" / ACTIVE_PROJECT / "output"

# Куда сохранять
timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
OUTPUT = DATA_DIR / f"{ACTIVE_PROJECT}_Отчет_24_главы.docx"

NAVY = RGBColor(0x1F, 0x2A, 0x44)
INK = RGBColor(0x22, 0x22, 0x22)
MUTED = RGBColor(0x5C, 0x63, 0x70)
LINE = "D0D5DD"
QUOTE_BG = "F4F1EA"
CARD_BG = "EEF2F6"
WARN_BG = "F8EFE6"

CHAPTER_NAMES = {
    "000": ("Исходные данные", "Контекст, цель, ограничения."),
    "001": ("Постановка цели исследования", "Вопрос, рамка и границы исследования."),
    "002": ("Ограничения и рынок", "Что известно о рынке, где дыры в данных."),
    "003": ("Исследование рынка", "Клиенты, сегменты, гипотезы роста."),
    "004": ("Формирование гипотезы", "Какой тест запускаем и как поймём успех."),
    "005": ("Ценность", "Что важно действующим клиентам."),
    "006": ("Границы обещания", "Что обещаем и чего не обещаем."),
    "007": ("Позиционирование", "Чем отличаемся в разговоре с салоном."),
    "008": ("Сообщения", "Формулировки для клиента."),
    "009": ("Продуктовая линейка", "Что продаём и где потолок."),
    "010": ("Оффер", "Условия, при которых клиент принимает решение."),
    "011": ("Воронка", "Путь от предложения до бонуса."),
    "012": ("Стандарт сообщения", "Текст на каждом шаге."),
    "013": ("Каналы", "Кто и через что пишет клиенту."),
    "014": ("Прогрев", "Что делать, если нет ответа."),
    "015": ("Конверсия", "Что считаем и какой порог."),
    "016": ("Экономика", "Бюджет теста и развилки."),
    "017": ("Фильтр на входе", "Кого берём в тест."),
    "018": ("Удержание", "Как не размыть обещание."),
    "019": ("Управление", "Метрики, стоп-правила, очередь гипотез."),
    "020": ("Стратегия цикла", "Приоритет, риски, что не делаем."),
    "021": ("План действий", "Шаги, сроки, ответственность."),
    "022": ("Исполнение", "Статус и цикл контроля."),
    "023": ("Автономность", "Что можно по правилу, что только вручную."),
    "024": ("Карта системы", "Как блоки связаны."),
    "025": ("Резюме для собственника", "Диагноз, стратегия, план на 90 дней, что делать в понедельник."),
}

CHAPTER_ORDER = [f"{i:03d}" for i in range(26)]

SECTION_LABELS = {
    "проверка_достижимости_цели": "Проверка достижимости цели",
    "что_необходимо_до_старта": "Что нужно до старта",
    "управленческая_проблема": "Управленческая проблема",
    "управленческая_вопрос": "Управленческий вопрос",
    "бизнес_модель": "Бизнес-модель",
    "бюджет_исследования": "Бюджет исследования",
    "срок_исследования": "Срок исследования",
    "горизонт_достижения_цели": "Горизонт цели",
    "решения_собственника": "Решения собственника",
    "факты_о_производстве": "Факты о производстве",
    "факты_о_клиентах_и_продажах": "Факты о клиентах и продажах",
    "факты_о_каналах": "Факты о каналах",
    "границы_исследования_что_мы_не_получим": "Границы исследования",
    "квалификация_лидов": "Квалификация лидов",
    "скрипт_продажи": "Скрипт продажи",
    "прогноз_финансового_результата_кампании": "Прогноз финансового результата",
    "итоговая_стратегия": "Итоговая стратегия",
    "архитектура_маркетинга": "Архитектура маркетинга",
    "регламент_решений": "Регламент решений",
    "регламент_управления_маркетингом": "Регламент управления",
    "матрица_коммуникаций": "Матрица коммуникаций",
}

SKIP_KEYS = {
    "тип", "источник", "дата_публикации", "период_данных",
    "есть_числовые_данные", "прямые_или_косвенные_данные",
    "полнота_по_задаче", "продуктовая_область", "тип_участника",
    "тип_порога", "единица_измерения",
}

DROP_PHRASES = (
    "вот переменная",
    "конечно, вот запрошенная переменная",
    "сформированная строго по указанным правилам",
    "```",
)

CANON_PATTERNS = [
    (re.compile(r"9 мебельн", re.I), "canon:9salons"),
    (re.compile(r"50\s*000", re.I), "canon:budget"),
    (re.compile(r"4 партий", re.I), "canon:capacity"),
    (re.compile(r"5 часов в неделю", re.I), "canon:owner"),
    (re.compile(r"40 млн", re.I), "canon:goal"),
    (re.compile(r"20 млн", re.I), "canon:now"),
]

PHRASE_FIX = (
    (re.compile(r"\bbonuses\b", re.I), "бонусы"),
    (re.compile(r"\bbonus\b", re.I), "бонус"),
    (re.compile(r"\breleases\b", re.I), "выпускать"),
    (re.compile(r"недостающая переменная", re.I), "нет данных"),
    (re.compile(r"недостающей переменной", re.I), "нет данных"),
    (re.compile(r"недостающие переменные", re.I), "нет данных"),
    (re.compile(r"является недостающей переменной", re.I), "отсутствует"),
    (re.compile(r"зафиксируй как недостающую переменную", re.I), "отметь как отсутствующее"),
    (re.compile(r"горизонт достижения цели не назначается", re.I), "срок цели не выбран"),
    (re.compile(r"не назначается в соответствии с методологией", re.I), "не выбран (решение за собственником)"),
    (re.compile(r"горизонт достижения цели не назначен", re.I), "срок цели не выбран"),
    (re.compile(r"базыбеads", re.I), "базы лидов"),
    (re.compile(r"bаdеrіvеd", re.I), ""),
    (re.compile(r"вариант_6_", re.I), "вариант_Б_"),
    (re.compile(r"разборывать", re.I), "разбирать"),
    (re.compile(r"\bNone\b", re.I), "нет данных"),
    (re.compile(r"и\s+None", re.I), "и нет данных"),
    (re.compile(r"он\s+None", re.I), "и данных нет"),
)

TABLE_HINTS = {
    "показатель", "название", "действие", "риск", "элемент",
    "шаг", "клиент", "источник",
}

QUOTE_HINTS = ("уважаемый клиент", "предлагаем вам", "уведомляем", "спасибо за размещение")


def humanize_key(key: str) -> str:
    k = str(key).strip()
    # Удаляем начальные цифры и подчеркивания
    k = re.sub(r"^\d+_", "", k) 
    k = k.replace("_", " ").strip()
    
    if not k:
        return ""
    
    # Делаем заглавной только первую букву всей фразы
    return k[0].upper() + k[1:]


def polish_text(text: str) -> str:
    t = text or ""
    for rx, repl in PHRASE_FIX:
        t = rx.sub(repl, t)
    t = t.replace("\\n", "\n").replace("\\t", " ")
    t = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', "", t)
    t = re.sub(r"```[a-zA-Z0-9_-]*", "", t)
    t = t.replace("```", "")
    t = re.sub(r"[ \t]{2,}", " ", t)
    return t.strip()


def norm_label(s: str) -> str:
    s = (s or "").strip().lower()
    s = s.replace("_", " ")
    s = re.sub(r"[`*#_]+", "", s)
    s = re.sub(r"\s+", " ", s)
    return s


def is_fence_or_lang(s: str) -> bool:
    t = (s or "").strip().lower()
    if not t:
        return True
    if t in {"json", "yaml", "yml", "python", "py", "js", "javascript", "text"}:
        return True
    if re.fullmatch(r"`{3,}[a-z0-9_-]*", t):
        return True
    return False


# ---------- XML helpers ----------
def shade_cell(cell, hex_color: str):
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), hex_color)
    shd.set(qn("w:val"), "clear")
    tcPr.append(shd)


def set_cell_border(cell, color=LINE):
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcBorders = OxmlElement("w:tcBorders")
    for edge in ("top", "left", "bottom", "right"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:color"), color)
        tcBorders.append(el)
    tcPr.append(tcBorders)


def set_run_font(run, size=11, bold=False, color=INK, italic=False):
    run.bold = bold
    run.italic = italic
    run.font.size = Pt(size)
    run.font.color.rgb = color
    run.font.name = "Calibri"
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.append(rFonts)
    rFonts.set(qn("w:ascii"), "Calibri")
    rFonts.set(qn("w:hAnsi"), "Calibri")
    rFonts.set(qn("w:cs"), "Calibri")
    rFonts.set(qn("w:eastAsia"), "Calibri")


# ---------- document builders ----------
def add_text(doc, text, *, size=11, bold=False, italic=False, color=INK,
             space_before=0, space_after=6, align=None, style=None):
    p = doc.add_paragraph(style=style) if style else doc.add_paragraph()
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.15
    if align:
        p.alignment = align
    run = p.add_run(polish_text(text))
    set_run_font(run, size=size, bold=bold, color=color, italic=italic)
    return p


def add_label(doc, text):
    return add_text(doc, text, size=13, bold=True, color=NAVY, space_before=14, space_after=4)


def add_quote(doc, text):
    p = add_text(doc, text, size=11, italic=True, color=INK, space_before=6, space_after=8)
    p.paragraph_format.left_indent = Cm(0.75)
    pPr = p._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), QUOTE_BG)
    shd.set(qn("w:val"), "clear")
    pPr.append(shd)
    return p


def add_table(doc, headers, rows):
    if not headers or not rows:
        return
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.autofit = True
    for j, h in enumerate(headers):
        cell = table.rows[0].cells[j]
        cell.text = ""
        p = cell.paragraphs[0]
        run = p.add_run(h)
        set_run_font(run, size=10, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF))
        shade_cell(cell, "1F2A44")
        set_cell_border(cell)
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            if j >= len(headers):
                break
            cell = table.rows[i + 1].cells[j]
            cell.text = ""
            p = cell.paragraphs[0]
            run = p.add_run(polish_text(str(val)))
            set_run_font(run, size=10, color=INK)
            if i % 2 == 1:
                shade_cell(cell, "F7F8FA")
            set_cell_border(cell)
    doc.add_paragraph().paragraph_format.space_after = Pt(8)


def add_kv_table(doc, pairs):
    rows = [[k, v] for k, v in pairs if str(v).strip()]
    if rows:
        add_table(doc, ["Параметр", "Значение"], rows)


# ---------- parse source yaml ----------
def parse_yaml_sections(filepath):
    with open(filepath, encoding="utf-8") as f:
        text = f.read()
    sections = []
    pattern = re.compile(r"=== ([^=]+) ===\n(.*?)\n=== \1_конец ===", re.DOTALL)
    for m in pattern.finditer(text):
        sections.append((m.group(1).strip(), m.group(2).strip()))
    return sections


def extract_payload(content):
    s = content.strip()
    if not s.startswith("{"):
        return content
    try:
        data = json.loads(s)
    except Exception:
        return content
    v = data
    for _ in range(4):
        if isinstance(v, str):
            return v
        if isinstance(v, dict) and len(v) >= 1:
            v = next(iter(v.values()))
        else:
            break
    return content


def looks_like_code_dump(text: str) -> bool:
    s = text.strip()
    if s.startswith("```"):
        return True
    if re.search(r"[A-Za-zА-Яа-я_][\w]*\s*=\s*[{\[]", s):
        return True
    if "{" in s or "[" in s:
        # типичный дамп ключей
        if re.search(r'["\']?[A-Za-zА-Яа-я_][\w]*["\']?\s*:', s):
            return True
    if s.startswith("{") or s.startswith("["):
        return True
    return False


def _extract_bracket_blob(text: str) -> str | None:
    """Вырезает первый сбалансированный {..} или [..] из текста."""
    start = None
    opener = None
    for i, ch in enumerate(text):
        if ch in "{[":
            start, opener = i, ch
            break
    if start is None:
        return None
    closer = "}" if opener == "{" else "]"
    depth = 0
    in_str = False
    quote = ""
    escape = False
    for j in range(start, len(text)):
        ch = text[j]
        if in_str:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == quote:
                in_str = False
            continue
        if ch in "\"'":
            in_str = True
            quote = ch
            continue
        if ch == opener:
            depth += 1
        elif ch == closer:
            depth -= 1
            if depth == 0:
                return text[start:j + 1]
    return text[start:]


def _strip_assignment(text: str) -> str:
    t = text.strip()
    t = re.sub(r"^```(?:python|json|yaml|yml)?\s*", "", t, flags=re.I)
    t = re.sub(r"\s*```$", "", t)
    blob = _extract_bracket_blob(t)
    if blob:
        return blob
    m = re.search(r"[A-Za-zА-Яа-я_][\w]*\s*=\s*", t)
    if m:
        t = t[m.end():]
    return t.strip()


def try_parse_structured(text: str):
    raw = _strip_assignment(text)
    if not raw:
        return None
    candidates = [raw]
    # одинарные кавычки Python → JSON
    candidates.append(raw.replace("'", '"'))
    # хвостовые запятые
    candidates.append(re.sub(r",\s*([}\]])", r"\1", raw))
    candidates.append(re.sub(r",\s*([}\]])", r"\1", raw.replace("'", '"')))
    for cand in candidates:
        for loader in (json.loads, ast.literal_eval):
            try:
                return loader(cand)
            except Exception:
                continue
    return None


def split_preamble_and_dump(text: str) -> tuple[str, str]:
    """Заголовок до первого присваивания/скобки + хвост с данными."""
    m = re.search(r"([A-Za-zА-Яа-я_][\w]*\s*=\s*[{\[])", text)
    if m:
        return text[:m.start()].strip(), text[m.start():].strip()
    m = re.search(r"[{\[]", text)
    if m and m.start() > 0:
        return text[:m.start()].strip(), text[m.start():].strip()
    return "", text.strip()


def dict_as_table_rows(item: dict):
    title = (
        item.get("название")
        or item.get("показатель")
        or item.get("действие")
        or item.get("элемент")
        or item.get("риск")
        or item.get("источник")
        or ""
    )
    extra = []
    for k, v in item.items():
        if k in SKIP_KEYS:
            continue
        if isinstance(v, (dict, list)):
            continue
        val = polish_text(str(v)) if v is not None else ""
        if not val or val.lower() in {"none", "null"}:
            continue
        if val == title:
            continue
        extra.append(f"{humanize_key(k)} — {val}")
    return title, " ".join(extra[:3])


def format_cell(val) -> str:
    if val is None:
        return "—"
    if isinstance(val, bool):
        return "да" if val else "нет"
    if isinstance(val, list):
        parts = [format_cell(x) for x in val]
        parts = [p for p in parts if p and p != "—"]
        return ", ".join(parts) if parts else "—"
    if isinstance(val, dict):
        bits = []
        for k, v in val.items():
            if k in SKIP_KEYS:
                continue
            fv = format_cell(v)
            if fv and fv != "—":
                bits.append(f"{humanize_key(k)}: {fv}")
        return "; ".join(bits) if bits else "—"
    s = polish_text(str(val))
    return s if s and s.lower() not in {"none", "null"} else "—"


def list_of_dicts_to_table(items: list[dict]):
    keys = []
    for it in items:
        for k in it.keys():
            if k in SKIP_KEYS or k in keys:
                continue
            if isinstance(it.get(k), dict):
                continue
            keys.append(k)
    prefer = ["название", "показатель", "действие", "элемент", "риск",
              "значение", "изменение", "география", "зачем", "срок_дней",
              "цена", "суть", "период_реализации", "сроки_предложения",
              "направления", "приоритет"]
    ordered = [k for k in prefer if k in keys] + [k for k in keys if k not in prefer]
    ordered = ordered[:5]
    headers = [humanize_key(k) for k in ordered]
    rows = []
    for it in items:
        rows.append([format_cell(it.get(k, "")) for k in ordered])
    return headers, rows


def flatten_structured(obj, parent_key=""):
    """Возвращает список блоков: ('p'|'li'|'h'|'table'|'quote'|'kv', payload)."""
    blocks = []
    if obj is None or obj == "" or obj == [] or obj == {}:
        return blocks

    if isinstance(obj, (str, int, float, bool)):
        val = polish_text(str(obj))
        if not val or val.lower() in {"none", "null"}:
            return blocks
        low = val.lower()
        if any(h in low for h in QUOTE_HINTS):
            blocks.append(("quote", val))
        elif parent_key:
            blocks.append(("p", f"{humanize_key(parent_key)}: {val}"))
        else:
            blocks.append(("p", val))
        return blocks

    if isinstance(obj, list):
        if obj and all(isinstance(x, dict) for x in obj):
            headers, rows = list_of_dicts_to_table(obj)
            if headers and rows:
                blocks.append(("table", (headers, rows)))
                return blocks
        for item in obj:
            if isinstance(item, dict):
                title, extra = dict_as_table_rows(item)
                line = title if title else extra
                if extra and title:
                    line = f"{title}. {extra}"
                if line:
                    blocks.append(("li", line))
            else:
                for b in flatten_structured(item):
                    if b[0] == "p":
                        blocks.append(("li", b[1]))
                    else:
                        blocks.append(b)
        return blocks

    if isinstance(obj, dict):
        scalar_pairs = []
        complex_items = []
        for k, v in obj.items():
            if k in SKIP_KEYS:
                continue
            if isinstance(v, (dict, list)):
                complex_items.append((k, v))
            else:
                val = polish_text(str(v)) if v is not None else ""
                if val and val.lower() not in {"none", "null", "[]", "{}"}:
                    scalar_pairs.append((humanize_key(k), val))
        if scalar_pairs:
            if len(scalar_pairs) >= 3:
                blocks.append(("kv", scalar_pairs))
            else:
                for k, v in scalar_pairs:
                    if any(h in v.lower() for h in QUOTE_HINTS):
                        blocks.append(("h", k))
                        blocks.append(("quote", v))
                    else:
                        blocks.append(("p", f"{k}: {v}"))
        for k, v in complex_items:
            label = humanize_key(k)
            if label:
                blocks.append(("h", label))
            blocks.extend(flatten_structured(v, k))
        return blocks

    blocks.append(("p", str(obj)))
    return blocks


def strip_code_syntax(text: str) -> str:
    out = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("```"):
            continue
        if any(p in line.lower() for p in DROP_PHRASES):
            continue
        if re.match(r"^[A-Za-zА-Яа-я_][\w]*\s*=\s*[{\[]?$", line):
            continue
        if re.fullmatch(r"[{\[\}\]\],]+", line):
            continue
        m = re.match(r'^"([^"]+)"\s*:\s*(.*)$', line)
        if m:
            key, rest = m.group(1), m.group(2).rstrip(",").strip().strip('"')
            if key in SKIP_KEYS:
                continue
            if rest in {"{", "[", "}", "]", "", "{}", "[]"}:
                out.append(humanize_key(key))
            else:
                out.append(f"{humanize_key(key)}: {rest}")
            continue
        out.append(line.strip(",").strip('"'))
    return "\n".join(out)


def to_blocks(content: str, sec_name: str | None, seen: set):
    content = extract_payload(content)
    text = polish_text(content)
    preamble, dump = split_preamble_and_dump(text)
    parsed = try_parse_structured(dump if dump else text) if looks_like_code_dump(text) else None
    blocks = []
    if preamble and parsed is not None:
        # человеческий заголовок перед дампом, без имени переменной
        pre = re.sub(r"[A-Za-zА-Яа-я_][\w]*\s*=\s*$", "", preamble).strip()
        if pre and "=" not in pre and "{" not in pre:
            blocks.append(("h", pre))
    if parsed is not None:
        blocks.extend(flatten_structured(parsed))
    elif looks_like_code_dump(text):
        cleaned = strip_code_syntax(text)
        blocks.extend([("p", x) for x in cleaned.split("\n") if x.strip()])
    else:
        blocks = parse_rich_text(text, sec_name)

    sec_norms = set()
    if sec_name:
        sec_norms.add(norm_label(sec_name))
        sec_norms.add(norm_label(humanize_key(sec_name)))
        if sec_name in SECTION_LABELS:
            sec_norms.add(norm_label(SECTION_LABELS[sec_name]))

    filtered = []
    prev_h = ""
    for kind, payload in blocks:
        if kind in {"h", "p", "li", "quote"} and isinstance(payload, str):
            if is_fence_or_lang(payload):
                continue
            n = norm_label(payload)
            if n in sec_norms:
                continue
            if kind == "h" and n == prev_h:
                continue
            if kind == "h":
                prev_h = n
        sig_src = payload if isinstance(payload, str) else str(payload)
        sig = re.sub(r"\s+", " ", sig_src).strip().lower()
        if len(sig) < 8:
            filtered.append((kind, payload))
            continue
        canon_hit = False
        for rx, tag in CANON_PATTERNS:
            if rx.search(sig):
                if tag in seen and kind in {"p", "li"} and len(sig) < 180:
                    canon_hit = True
                    break
                seen.add(tag)
        if canon_hit:
            continue
        if sig in seen and kind in {"p", "li", "h"}:
            continue
        seen.add(sig)
        filtered.append((kind, payload))
    return filtered


def parse_rich_text(text: str, sec_name: str | None):
    blocks = []
    table_rows = []
    in_table = False

    def flush():
        nonlocal in_table, table_rows
        if in_table and table_rows:
            headers = table_rows[0]
            rows = table_rows[1:]
            if rows:
                blocks.append(("table", (headers, rows)))
        in_table = False
        table_rows = []

    for raw in text.split("\n"):
        stripped = raw.strip()
        if not stripped:
            continue
        
        # Пропускаем технические фразы и разметку
        if any(p in stripped.lower() for p in DROP_PHRASES):
            continue
        if is_fence_or_lang(stripped) or stripped.startswith("```"):
            continue
            
        # Пропускаем дублирование названия секции
        if sec_name and norm_label(stripped) in {
            norm_label(sec_name),
            norm_label(sec_name.replace("_", " ")),
            norm_label(humanize_key(sec_name)),
            norm_label(SECTION_LABELS.get(sec_name, "")),
        }:
            continue
            
        if re.match(r"^=== .+ ===$", stripped):
            continue

        # Обработка таблиц
        if stripped.startswith("|") and stripped.endswith("|"):
            cells = [c.strip() for c in stripped.split("|")[1:-1]]
            if cells and set(cells) <= {"-", "—"}:
                continue
            in_table = True
            table_rows.append(cells)
            continue
        
        if in_table:
            flush()

        # Обработка заголовков
        mh = re.match(r"^(#{1,4})\s+(.+)$", stripped)
        if mh:
            blocks.append(("h", mh.group(2)))
            continue

        if re.fullmatch(r"[-_]{3,}", stripped):
            continue

        # ИСПРАВЛЕНИЕ: Улучшенный поиск маркированных списков
        # Учитываем возможные пробелы в начале строки и разные типы маркеров (-, •, *, —)
        ml = re.match(r"^\s*(?:[-•*]|—)\s+(.+)$", stripped)
        if ml:
            # Добавляем как элемент списка
            blocks.append(("li", ml.group(1).strip()))
            continue

        # Обработка цитат
        if any(h in stripped.lower() for h in QUOTE_HINTS):
            blocks.append(("quote", re.sub(r"\*\*(.+?)\*\*", r"\1", stripped)))
            continue

        # Обработка KV-пар в тексте (если это не название секции)
        if sec_name and ":" in stripped:
            key, _, rest = stripped.partition(":")
            if key.strip() in {sec_name, sec_name.replace("_", " ")} and rest.strip():
                blocks.append(("p", rest.strip()))
                continue

        # Обычный текст
        blocks.append(("p", re.sub(r"\*\*(.+?)\*\*", r"\1", stripped)))
    
    flush()
    return blocks

def emit_blocks(doc, blocks):
    i = 0
    while i < len(blocks):
        kind, payload = blocks[i]
        
        if kind == "h":
            add_label(doc, payload)
        elif kind == "quote":
            add_quote(doc, payload)
        elif kind == "li":
            # Создаем пункт списка
            p = doc.add_paragraph(style="List Bullet")
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.line_spacing = 1.15
            run = p.add_run(polish_text(payload))
            set_run_font(run, size=11)
            
            # Опционально: если следующий блок тоже li, можно ничего не делать, 
            # Word сам их сгруппирует. Если следующий блок не li, можно добавить отступ.
        elif kind == "table":
            headers, rows = payload
            add_table(doc, headers, rows)
        elif kind == "kv":
            add_kv_table(doc, payload)
        else:
            add_text(doc, payload, size=11, space_after=6)
        
        i += 1


def setup_styles(doc):
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)
    normal.font.color.rgb = INK
    pf = normal.paragraph_format
    pf.line_spacing = 1.15
    pf.space_after = Pt(6)

    for style_name, size in (("Title", 26), ("Heading 1", 16), ("Heading 2", 13)):
        st = doc.styles[style_name]
        st.font.name = "Calibri"
        st.font.color.rgb = NAVY
        st.font.size = Pt(size)
        st.font.bold = True

    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.left_margin = Cm(2.0)
    section.right_margin = Cm(2.0)
    section.top_margin = Cm(1.8)
    section.bottom_margin = Cm(1.8)

    footer = section.footer
    footer.is_linked_to_previous = False
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = p.add_run("Маркетинговый цикл  ·  ")
    set_run_font(run, size=9, color=MUTED)
    # page number field
    run2 = p.add_run()
    fld = OxmlElement("w:fldChar")
    fld.set(qn("w:fldCharType"), "begin")
    run2._r.append(fld)
    run3 = p.add_run()
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    run3._r.append(instr)
    run4 = p.add_run()
    fld2 = OxmlElement("w:fldChar")
    fld2.set(qn("w:fldCharType"), "end")
    run4._r.append(fld2)

    # документ начинается с содержания в main()


def main():
    print("Генерация читаемого DOCX...")
    if not os.path.isdir(DATA_DIR):
        print(f"Каталог данных не найден: {DATA_DIR}")
        sys.exit(1)

    files = {}
    for fname in sorted(os.listdir(DATA_DIR)):
        if not fname.endswith(".yaml") or fname == "черновик.yaml":
            continue
        m = re.search(r"глава_(\d+)\.yaml", fname)
        if m:
            files[m.group(1)] = fname

    chapters = []
    for num in CHAPTER_ORDER:
        fname = files.get(num)
        if not fname:
            continue
        sections = parse_yaml_sections(os.path.join(DATA_DIR, fname))
        if not sections:
            continue
        ch_name, ch_desc = CHAPTER_NAMES.get(num, (f"Глава {num}", ""))
        print(f"  {fname} → {num} — {ch_name}")
        items, seen_sec = [], set()
        for sec_name, content in sections:
            if sec_name.endswith("__sections__") or sec_name in seen_sec:
                continue
            seen_sec.add(sec_name)
            items.append((sec_name, content))
        chapters.append((num, ch_name, ch_desc, items))

    doc = Document()
    setup_styles(doc)


    add_text(doc, "Содержание", size=16, bold=True, color=NAVY, space_after=10)
    for num, ch_name, _, _ in chapters:
        add_text(doc, f"Глава {num} — {ch_name}", size=11, space_after=2)
    doc.add_page_break()

    seen_facts: set[str] = set()
    for num, ch_name, ch_desc, items in chapters:
        h = doc.add_paragraph()
        r = h.add_run(f"Глава {num} — {ch_name}")
        set_run_font(r, size=16, bold=True, color=NAVY)
        h.paragraph_format.space_after = Pt(4)
        if ch_desc:
            add_text(doc, ch_desc, size=11, italic=True, color=MUTED, space_after=10)

        if not items:
            add_text(doc, "Нет данных.", italic=True, color=MUTED)
        else:
            for sec_name, content in items:
                label = SECTION_LABELS.get(sec_name, humanize_key(sec_name))
                add_label(doc, label)
                emit_blocks(doc, to_blocks(content, sec_name, seen_facts))
        doc.add_page_break()

    try:
        doc.save(OUTPUT)
        saved = OUTPUT
    except PermissionError:
        stem, ext = os.path.splitext(OUTPUT)
        saved = f"{stem}_{datetime.now().strftime('%Y%m%d_%H%M%S')}{ext or '.docx'}"
        doc.save(saved)
        print("Не удалось перезаписать файл (скорее всего он открыт в Word).")
    print(f"Отчёт создан: {saved}")


if __name__ == "__main__":
    main()
