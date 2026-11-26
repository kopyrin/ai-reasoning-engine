# ===========================================
# Универсальный генератор DOCX по главам маркетингового цикла
# Читает конфигурацию из config.yaml
# Не содержит захардкоженных данных о конкретном бизнесе
#
# Структура:
#   config.yaml        — разделы, главы, метаданные
#   глава_XXX.yaml     — данные глав
#
# Запуск:
#   python report_4_chapter.py
# ===========================================
from __future__ import annotations

import ast
import io
import json
import os
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

import yaml
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

# ── Пути ──────────────────────────────────────────────
BASE_DIR = Path(__file__).parent
CONFIG_PATH = BASE_DIR / "config.yaml"

DEFAULT_DATA_DIR = Path(r"C:\Projects\alles\n8n-files\projects\маркетинг\КАТАЛОГ_СТРАТЕГИЯ")
DATA_DIR = DEFAULT_DATA_DIR

OUTPUT = BASE_DIR / "report_4_chapter.docx"

# ── Цвета ─────────────────────────────────────────────
NAVY = RGBColor(0x1F, 0x2A, 0x44)
INK = RGBColor(0x22, 0x22, 0x22)
MUTED = RGBColor(0x5C, 0x63, 0x70)
RED = RGBColor(0xC0, 0x39, 0x2B)
LINE = "D0D5DD"
QUOTE_BG = "F4F1EA"
WARN_BG = "F8EFE6"

TECH_VALUE_MAP = {
    "НЕ_УКАЗАНО": "не указано",
    "НЕ УКАЗАНО": "не указано",
    "NOT_SET": "не указано",
    "NONE": "—",
    "NULL": "—",
    "N/A": "—",
    "NAN": "—",
}

# FIX #1: паттерн «значение — это ссылка на ключ»
REFERENCE_VALUE_RX = re.compile(r"^\s*\d{3}_[\wА-Яа-яЁё_]+\s*$")

# FIX #6: максимальная длина раскрытия ссылки
MAX_REFERENCE_REPLACEMENT = 400


# ══════════════════════════════════════════════════════
#  ЗАГРУЗКА КОНФИГА
# ══════════════════════════════════════════════════════

def load_config() -> dict:
    if not CONFIG_PATH.exists():
        print(f"❌ Конфиг не найден: {CONFIG_PATH}")
        sys.exit(1)
    with open(CONFIG_PATH, encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    return cfg


# ══════════════════════════════════════════════════════
#  УТИЛИТЫ
# ══════════════════════════════════════════════════════

def fix_mojibake(text: str) -> str:
    if not text:
        return text
    if re.search(r"[А-Яа-яЁё]", text) and not re.search(r"[РС][°-ÿ]", text):
        return text
    try:
        recovered = text.encode("cp1251").decode("utf-8")
        if re.search(r"[А-Яа-яЁё]", recovered):
            return recovered
    except (UnicodeEncodeError, UnicodeDecodeError, LookupError):
        pass
    return text


def normalize_unicode(text: str) -> str:
    if not text:
        return ""
    t = fix_mojibake(text)
    t = unicodedata.normalize("NFKC", t)
    t = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u00A0-\u00FF]", " ", t)
    return t


UNIVERSAL_PHRASE_FIX = (
    (re.compile(r"данных недостаточно для формулирования[^\.\n]*\.?", re.I), "нет данных"),
    (re.compile(r"недостаточно данных[^\.\n]*\.?", re.I), "нет данных"),
    (re.compile(r"\bNone\b"), ""),
    (re.compile(r"[—:]?\s*None\s*$", re.M), ""),
    (re.compile(r"^\s*None\s*[—:]?", re.M), ""),
    (re.compile(r"недостающая переменная", re.I), "нет данных"),
    (re.compile(r"недостающей переменной", re.I), "нет данных"),
    (re.compile(r"недостающие переменные", re.I), "нет данных"),
    (re.compile(r"является недостающей переменной", re.I), "отсутствует"),
    (re.compile(r"зафиксируй как недостающую переменную", re.I), "отметь как отсутствующее"),
    (re.compile(r"горизонт достижения цели не назначается", re.I), "срок цели не выбран"),
    (re.compile(r"не назначается в соответствии с методологией", re.I), "не выбран (решение за собственником)"),
    (re.compile(r"горизонт достижения цели не назначен", re.I), "срок цели не выбран"),
)

ABBREVIATIONS = {
    "руб", "тыс", "млн", "млрд", "трлн",
    "т", "д", "п", "е", "кв", "г", "гг",
    "см", "ср", "пр", "др", "ул", "пер", "обл", "р-н", "стр", "корп",
}


def capitalize_sentences(text: str) -> str:
    if not text:
        return text

    def cap(m):
        prefix = m.group(1)
        letter = m.group(2)
        if prefix and prefix.strip().endswith("."):
            word_match = re.search(r'([a-zа-яё]+)\.$', prefix, re.I)
            if word_match:
                word = word_match.group(1).lower()
                if word in ABBREVIATIONS:
                    return prefix + letter
        return prefix + letter.upper()

    return re.sub(r'(^|[.!?]\s+)([a-zа-яё])', cap, text, flags=re.M)


def humanize_key(key: str) -> str:
    k = str(key).strip()
    k = re.sub(r"^\d+_", "", k)
    k = k.replace("_", " ").strip()
    if not k:
        return ""
    return k[0].upper() + k[1:].lower()


def _fix_tech_value(text: str) -> str:
    stripped = text.strip().strip('"').strip("«»").strip()
    if stripped.upper() in TECH_VALUE_MAP:
        return TECH_VALUE_MAP[stripped.upper()]
    return text


def polish_text(text: str, extra_fixes: tuple = ()) -> str:
    t = normalize_unicode(text or "")
    for rx, repl in UNIVERSAL_PHRASE_FIX:
        t = rx.sub(repl, t)
    for rx, repl in extra_fixes:
        t = rx.sub(repl, t)
    t = capitalize_sentences(t)
    t = t.replace("\n ", "\n").replace("\t", "  ")
    t = re.sub(r"`[a-zA-Z0-9_-]*", "", t)
    t = t.replace("`", " ")
    t = re.sub(r"[ \t]{2,}", "  ", t)

    # FIX #7: НЕ_УКАЗАНО и т.п.
    t = re.sub(r'"\s*НЕ_УКАЗАНО\s*"', '"не указано"', t)
    t = re.sub(r'"\s*НЕ УКАЗАНО\s*"', '"не указано"', t)

    # FIX #5: закрываем висячие кавычки в строках "Ключ: "значение
    def close_quotes(m):
        line = m.group(0)
        if line.count('"') % 2 == 1:
            return line + '"'
        return line
    t = re.sub(r'^[^\n]*"[^\n]*$', close_quotes, t, flags=re.M)

    # FIX #4: обрывы и незакрытые скобки
    t = re.sub(r"\{[^{}\n]*$", "", t, flags=re.M)
    t = re.sub(r"\[[^\[\]\n]*$", "", t, flags=re.M)
    t = re.sub(r"<[^<>\n]*>", "", t)
    t = re.sub(r"^\s*[A-Za-zА-Яа-яЁё_][\w]*:\s*[\"']?\s*$", "", t, flags=re.M)

    # пустые строки → явное указание
    t = re.sub(r':\s*""', ': "Данных недостаточно"', t)
    t = re.sub(r':\s*" "', ': "Данных недостаточно"', t)
    t = re.sub(r'-\s*""', '- "Данных недостаточно"', t)

    t = _fix_tech_value(t)
    return t.strip()


def norm_label(s: str) -> str:
    s = (s or "").strip().lower()
    s = s.replace("_", " ")
    s = re.sub(r"[`*#_]+", " ", s)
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


def is_service_key(s: str) -> bool:
    s = (s or "").strip().rstrip(":")
    if not s:
        return True
    if re.fullmatch(r"\d{2,3}[_\s][\wА-Яа-яЁё]+", s):
        return True
    if re.fullmatch(r"[\wА-Яа-яЁё]+(_[\wА-Яа-яЁё]+){2,}", s) and len(s) < 60:
        return True
    return False


# ══════════════════════════════════════════════════════
#  XML helpers
# ══════════════════════════════════════════════════════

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
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rFonts.set(qn(attr), "Calibri")


# ══════════════════════════════════════════════════════
#  Document builders
# ══════════════════════════════════════════════════════

def add_text(doc, text, *, size=11, bold=False, italic=False, color=INK,
             space_before=0, space_after=6, align=None, style=None, extra_fixes=()):
    p = doc.add_paragraph(style=style) if style else doc.add_paragraph()
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.15
    if align:
        p.alignment = align
    run = p.add_run(polish_text(text, extra_fixes))
    set_run_font(run, size=size, bold=bold, color=color, italic=italic)
    return p


def add_label(doc, text, extra_fixes=()):
    if is_service_key(text):
        return None
    return add_text(doc, text, size=13, bold=True, color=NAVY,
                    space_before=14, space_after=4, extra_fixes=extra_fixes)


def add_quote(doc, text, extra_fixes=()):
    p = add_text(doc, text, size=11, italic=True, color=INK,
                 space_before=6, space_after=8, extra_fixes=extra_fixes)
    p.paragraph_format.left_indent = Cm(0.75)
    pPr = p._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), QUOTE_BG)
    shd.set(qn("w:val"), "clear")
    pPr.append(shd)
    return p


def add_table(doc, headers, rows, extra_fixes=()):
    if not headers or not rows:
        return
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.autofit = True
    for j, h in enumerate(headers):
        cell = table.rows[0].cells[j]
        cell.text = ""
        p = cell.paragraphs[0]
        run = p.add_run(polish_text(h, extra_fixes))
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
            run = p.add_run(polish_text(str(val), extra_fixes))
            set_run_font(run, size=10, color=INK)
            if i % 2 == 1:
                shade_cell(cell, "F7F8FA")
            set_cell_border(cell)
    doc.add_paragraph().paragraph_format.space_after = Pt(8)


def add_kv_table(doc, pairs, extra_fixes=()):
    rows = [[k, v] for k, v in pairs if str(v).strip()]
    if rows:
        add_table(doc, ["Параметр", "Значение"], rows, extra_fixes)


def add_warning_box(doc, text, extra_fixes=()):
    p = add_text(doc, text, size=10, bold=True, color=RED,
                 space_before=6, space_after=8, extra_fixes=extra_fixes)
    p.paragraph_format.left_indent = Cm(0.5)
    p.paragraph_format.right_indent = Cm(0.5)
    pPr = p._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), WARN_BG)
    shd.set(qn("w:val"), "clear")
    pPr.append(shd)
    return p


# ══════════════════════════════════════════════════════
#  Разделитель раздела
# ══════════════════════════════════════════════════════

def add_section_divider(doc, sec_cfg, chapter_names: dict):
    for _ in range(3):
        doc.add_paragraph().paragraph_format.space_after = Pt(0)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(f"Раздел {sec_cfg['number']}")
    set_run_font(run, size=14, color=MUTED)
    p.paragraph_format.space_after = Pt(8)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(sec_cfg["title"])
    set_run_font(run, size=28, bold=True, color=NAVY)
    p.paragraph_format.space_after = Pt(24)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run("━" * 40)
    set_run_font(run, size=11, color=MUTED)
    p.paragraph_format.space_after = Pt(24)

    for label, key in [
        ("Для кого", "audience"),
        ("Что внутри", "purpose"),
        ("Время чтения", "read_time"),
        ("Статус", "status"),
        ("Что делать после", "next_action"),
    ]:
        value = sec_cfg.get(key, "")
        if not value:
            continue
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r1 = p.add_run(f"{label}: ")
        set_run_font(r1, size=11, bold=True, color=NAVY)
        r2 = p.add_run(str(value))
        set_run_font(r2, size=11, color=INK)
        p.paragraph_format.space_after = Pt(4)

    chapters = sec_cfg.get("chapters", [])
    if chapters:
        doc.add_paragraph().paragraph_format.space_after = Pt(24)
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run("Главы раздела")
        set_run_font(run, size=13, bold=True, color=NAVY)
        p.paragraph_format.space_after = Pt(12)

        for num in chapters:
            ch_name = chapter_names.get(num, [f"Глава {num}", ""])[0]
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = p.add_run(f"Глава {num} — {ch_name}")
            set_run_font(run, size=11, color=INK)
            p.paragraph_format.space_after = Pt(2)

    if sec_cfg.get("is_archive"):
        doc.add_paragraph().paragraph_format.space_after = Pt(24)
        add_warning_box(doc,
            "⚠️ ЭТО АРХИВ. Не для чтения. Только для аудита логики методологом.")

    # FIX #5: не добавляем page_break — его добавляет main() при необходимости


# ══════════════════════════════════════════════════════
#  Кастомные секции
# ══════════════════════════════════════════════════════

def add_custom_section(doc, section_type: str, source: str,
                       all_chapters: dict, extra_fixes: tuple):
    data = None

    source_path = BASE_DIR / source
    if source_path.exists() and source_path.suffix in {".yaml", ".yml"}:
        with open(source_path, encoding="utf-8") as f:
            data = yaml.safe_load(f)
    elif source in all_chapters:
        _, _, items = all_chapters[source]
        data = {}
        for sec_name, content in items:
            parsed = try_parse_structured(content)
            if isinstance(parsed, dict):
                data.update(parsed)

    if not data:
        return

    if section_type == "icp_profile":
        add_label(doc, "Портрет идеального клиента (ICP)", extra_fixes)
        pairs = []
        if isinstance(data, dict):
            pairs = [(humanize_key(k), str(v)) for k, v in data.items()
                     if not isinstance(v, (dict, list)) and str(v).strip()]
        if not pairs:
            pairs = [
                ("Роль", "Представитель целевого сегмента (указать из главы 000)"),
                ("Главная боль", "Описывается в главе 000 или 003"),
                ("Триггер покупки", "Описывается в главе 000 или 003"),
                ("Критерии выбора", "Описываются в главе 007 (Позиционирование)")
            ]
        add_kv_table(doc, pairs, extra_fixes)

    elif section_type == "speech_template":
        add_label(doc, "Шаблон выступления", extra_fixes)
        if isinstance(data, dict) and data.get("тема"):
            add_text(doc, str(data.get("тема")), size=11, bold=True,
                     space_after=6, extra_fixes=extra_fixes)
        else:
            add_text(doc,
                     "Тема: «Как мы решаем [Главная боль из главы 000] "
                     "для [Тип клиента из главы 000]»",
                     size=11, bold=True, space_after=6, extra_fixes=extra_fixes)
            add_text(doc,
                     "Структура (5 минут):\n"
                     "1. Проблема, с которой вы сталкиваетесь.\n"
                     "2. Как мы её решаем (наш подход).\n"
                     "3. Конкретный результат для вас.\n"
                     "4. Призыв к следующему шагу.",
                     size=11, space_after=6, extra_fixes=extra_fixes)

        structure = data.get("структура") or data.get("structure") or []
        if isinstance(structure, list) and structure:
            add_text(doc, "Структура:", size=11, bold=True,
                     space_after=4, extra_fixes=extra_fixes)
            for item in structure:
                p = doc.add_paragraph(style="List Bullet")
                p.paragraph_format.space_after = Pt(2)
                run = p.add_run(polish_text(str(item), extra_fixes))
                set_run_font(run, size=11)

        cta = data.get("призыв") or data.get("cta") or ""
        if cta:
            add_text(doc, "Пример призыва к действию:",
                     size=11, bold=True, space_before=8, space_after=4,
                     extra_fixes=extra_fixes)
            add_quote(doc, str(cta), extra_fixes)

    elif section_type == "pricing":
        add_label(doc, "Тарифная сетка", extra_fixes)
        if isinstance(data, list):
            headers = ["Тариф", "Срок", "Стоимость"]
            rows = []
            for item in data:
                if isinstance(item, dict):
                    rows.append([
                        str(item.get("название") or item.get("тариф") or ""),
                        str(item.get("срок") or ""),
                        str(item.get("стоимость") or item.get("цена") or ""),
                    ])
            if rows:
                add_table(doc, headers, rows, extra_fixes)
        elif isinstance(data, dict):
            pairs = [(humanize_key(k), str(v)) for k, v in data.items()
                     if str(v).strip()]
            add_kv_table(doc, pairs, extra_fixes)

    else:
        add_label(doc, humanize_key(section_type), extra_fixes)
        if isinstance(data, dict):
            pairs = [(humanize_key(k), str(v)) for k, v in data.items()
                     if not isinstance(v, (dict, list)) and str(v).strip()]
            add_kv_table(doc, pairs, extra_fixes)


# ══════════════════════════════════════════════════════
#  Индекс для раскрытия ссылок
# ══════════════════════════════════════════════════════

GLOBAL_FIELD_INDEX: dict[str, str] = {}


def build_field_index(all_chapters: dict):
    """
    Собирает плоский индекс.
    Ключи: "000_боль_текст", "боль_текст".
    Для структурированных секций: собирает все скалярные поля.
    """
    GLOBAL_FIELD_INDEX.clear()
    for num, (_, _, items) in all_chapters.items():
        for sec_name, content in items:
            if sec_name.endswith("__sections__"):
                continue

            short_sec = re.sub(r"^\d+_", "", sec_name)
            key_primary = f"{num}_{short_sec}"

            parsed = try_parse_structured(content)
            if isinstance(parsed, dict):
                # FIX #3: собираем все скалярные поля структуры
                scalars = _collect_scalars(parsed, prefix="")
                if not scalars:
                    continue

                # ключ всей секции = склеенный текст
                joined = " ".join(f"{k}: {v}" for k, v in scalars)
                if key_primary not in GLOBAL_FIELD_INDEX:
                    GLOBAL_FIELD_INDEX[key_primary] = joined
                if short_sec and short_sec not in GLOBAL_FIELD_INDEX:
                    GLOBAL_FIELD_INDEX[short_sec] = joined

                # плюс отдельные поля
                for k, v in scalars:
                    k_clean = re.sub(r"^\d+_", "", k)
                    cand = f"{num}_{k_clean}"
                    if cand not in GLOBAL_FIELD_INDEX:
                        GLOBAL_FIELD_INDEX[cand] = v
            else:
                value = content.strip()
                if not value:
                    continue
                if key_primary not in GLOBAL_FIELD_INDEX:
                    GLOBAL_FIELD_INDEX[key_primary] = value
                if short_sec and short_sec not in GLOBAL_FIELD_INDEX:
                    GLOBAL_FIELD_INDEX[short_sec] = value


def _collect_scalars(obj, prefix="") -> list:
    """Возвращает [(путь, значение), ...] для всех скалярных полей."""
    result = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            key = f"{prefix}{k}" if prefix else str(k)
            result.extend(_collect_scalars(v, prefix=f"{key}_"))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            result.extend(_collect_scalars(v, prefix=f"{prefix}{i}_"))
    else:
        if obj is None:
            return result
        s = str(obj).strip()
        if not s:
            return result
        path = prefix.rstrip("_")
        if path:
            result.append((path, s))
    return result


def _collect_fields(obj, chapter_num: str, sec_name: str, prefix: str = ""):
    """Оставлено для совместимости — но теперь используется _collect_scalars."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            key = f"{prefix}{k}" if prefix else str(k)
            _collect_fields(v, chapter_num, sec_name, prefix=f"{key}_")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            _collect_fields(v, chapter_num, sec_name, prefix=f"{prefix}{i}_")
    else:
        if obj is None:
            return
        s = str(obj).strip()
        if not s:
            return
        short_sec = re.sub(r"^\d+_", "", sec_name)
        for key in (f"{chapter_num}_{short_sec}", short_sec):
            if key and key not in GLOBAL_FIELD_INDEX:
                GLOBAL_FIELD_INDEX[key] = s


def resolve_references(text: str) -> str:
    """
    FIX #2 + #8: раскрывает 000_боль_текст → значение.
    Обрезает длинные значения до MAX_REFERENCE_REPLACEMENT.
    Если ключ не найден — оставляет как есть.
    """
    if not text or not GLOBAL_FIELD_INDEX:
        return text

    def repl(m):
        key = m.group(1)
        value = GLOBAL_FIELD_INDEX.get(key)
        if value is None:
            return key
        # FIX #8: обрезаем слишком длинные вставки
        if len(value) > MAX_REFERENCE_REPLACEMENT:
            value = value[:MAX_REFERENCE_REPLACEMENT].rstrip() + "…"
        return value

    pattern = re.compile(r"\b(\d{3}_[\wА-Яа-яЁё]+(?:_[\wА-Яа-яЁё]+)*)\b")
    return pattern.sub(repl, text)


# ══════════════════════════════════════════════════════
#  Парсинг YAML-глав
# ══════════════════════════════════════════════════════

def parse_yaml_sections(filepath):
    with open(filepath, encoding="utf-8") as f:
        text = f.read()

    sections = []
    begin_rx = re.compile(r"^===\s*(.+?)\s*===\s*$", re.M)
    matches = list(begin_rx.finditer(text))
    for m in matches:
        name = m.group(1).strip()
        if name.endswith("_конец"):
            continue
        end_marker = f"=== {name}_конец ==="
        end_idx = text.find(end_marker, m.end())
        if end_idx < 0:
            continue
        content = text[m.end():end_idx].strip().lstrip("\n")
        sections.append((name, content))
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
    if re.search(r"[A-Za-zА-Яа-я_][\w]*\s*=\s*[{[]", s):
        return True
    if "{" in s or "[" in s:
        if re.search(r'["\']?[A-Za-zА-Яа-я_][\w]*["\']?\s*:', s):
            return True
    if s.startswith("{") or s.startswith("["):
        return True
    return False


def _extract_bracket_blob(text: str):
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
    t = re.sub(r"^`(?:python|json|yaml|yml)?\s*", "", t, flags=re.I)
    t = re.sub(r"\s*`$", "", t)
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
    candidates = [raw, raw.replace("'", '"'),
                  re.sub(r",\s*([}\]])", r"\1", raw),
                  re.sub(r",\s*([}\]])", r"\1", raw.replace("'", '"'))]
    for cand in candidates:
        for loader in (json.loads, ast.literal_eval):
            try:
                return loader(cand)
            except Exception:
                continue
    return None


def split_preamble_and_dump(text: str):
    m = re.search(r"([A-Za-zА-Яа-я_][\w]*\s*=\s*[{[])", text)
    if m:
        return text[:m.start()].strip(), text[m.start():].strip()
    m = re.search(r"[{[]", text)
    if m and m.start() > 0:
        return text[:m.start()].strip(), text[m.start():].strip()
    return "", text.strip()


# ══════════════════════════════════════════════════════
#  Обработка структур
# ══════════════════════════════════════════════════════

def format_cell(val, extra_fixes: tuple = ()) -> str:
    if val is None:
        return "—"
    if isinstance(val, bool):
        return "да" if val else "нет"
    if isinstance(val, list):
        parts = [format_cell(x, extra_fixes) for x in val]
        parts = [p for p in parts if p and p != "—"]
        return ", ".join(parts) if parts else "—"
    if isinstance(val, dict):
        bits = []
        for k, v in val.items():
            fv = format_cell(v, extra_fixes)
            if fv and fv != "—":
                bits.append(f"{humanize_key(k)}: {fv}")
        return "; ".join(bits) if bits else "—"
    s = polish_text(str(val), extra_fixes)
    return s if s and s.lower() not in {"none", "null"} else "—"


def list_of_dicts_to_table(items: list, extra_fixes: tuple = ()):
    keys = []
    for it in items:
        for k in it.keys():
            if k in keys or isinstance(it.get(k), dict):
                continue
            keys.append(k)
    ordered = keys[:5]
    headers = [humanize_key(k) for k in ordered]
    rows = [[format_cell(it.get(k, ""), extra_fixes) for k in ordered] for it in items]
    return headers, rows


def flatten_structured(obj, parent_key="", extra_fixes: tuple = (),
                       seen_values: set | None = None):
    if seen_values is None:
        seen_values = set()
    blocks = []
    if obj is None or obj == "" or obj == [] or obj == {}:
        return blocks
    if isinstance(obj, (str, int, float, bool)):
        val = polish_text(str(obj), extra_fixes)
        if not val or val.lower() in {"none", "null"}:
            return blocks
        # FIX #4: порог снижен до 8 символов
        sig = val.strip().lower()
        if len(sig) >= 8 and sig in seen_values:
            return blocks
        if len(sig) >= 8:
            seen_values.add(sig)
        if parent_key:
            blocks.append(("p", f"{humanize_key(parent_key)}: {val}"))
        else:
            blocks.append(("p", val))
        return blocks
    if isinstance(obj, list):
        if obj and all(isinstance(x, dict) for x in obj):
            headers, rows = list_of_dicts_to_table(obj, extra_fixes)
            if headers and rows:
                blocks.append(("table", (headers, rows)))
                return blocks
        for item in obj:
            if isinstance(item, dict):
                title = (item.get("название") or item.get("показатель")
                         or item.get("действие") or item.get("элемент") or "")
                extra = []
                for k, v in item.items():
                    if isinstance(v, (dict, list)):
                        continue
                    val = polish_text(str(v), extra_fixes) if v is not None else ""
                    if val and val.lower() not in {"none", "null"} and val != title:
                        extra.append(f"{humanize_key(k)} — {val}")
                line = title if title else "  ".join(extra[:3])
                if extra and title:
                    line = f"{title}. {'  '.join(extra[:3])}"
                if line:
                    blocks.append(("li", line))
            else:
                for b in flatten_structured(item, "", extra_fixes, seen_values):
                    blocks.append(("li", b[1]) if b[0] == "p" else b)
        return blocks
    if isinstance(obj, dict):
        scalar_pairs = []
        complex_items = []
        for k, v in obj.items():
            if isinstance(v, (dict, list)):
                complex_items.append((k, v))
                continue

            # FIX #1: если значение — чистая ссылка на ключ, не выводим поле
            if isinstance(v, str) and REFERENCE_VALUE_RX.match(v):
                continue

            val = polish_text(str(v), extra_fixes) if v is not None else ""
            if val and val.lower() not in {"none", "null", "[]", "{}"}:
                scalar_pairs.append((humanize_key(k), val))

        # FIX #4: дедупликация значений внутри одного dict
        if scalar_pairs:
            dedup = []
            seen_local = set()
            for k, v in scalar_pairs:
                sig = v.strip().lower()
                if len(sig) >= 8 and sig in seen_local:
                    continue
                if len(sig) >= 8:
                    seen_local.add(sig)
                dedup.append((k, v))
            scalar_pairs = dedup

        if scalar_pairs:
            if len(scalar_pairs) >= 3:
                blocks.append(("kv", scalar_pairs))
            else:
                for k, v in scalar_pairs:
                    blocks.append(("p", f"{k}: {v}"))

        for k, v in complex_items:
            label = humanize_key(k)
            if label and not is_service_key(label):
                blocks.append(("h", label))
            blocks.extend(flatten_structured(v, k, extra_fixes, seen_values))
        return blocks
    blocks.append(("p", str(obj)))
    return blocks


def strip_code_syntax(text: str, extra_fixes: tuple = ()) -> str:
    out = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("```"):
            continue
        if re.match(r"^[A-Za-zА-Яа-я_][\w]*\s*=\s*[{[]?$", line):
            continue
        if re.fullmatch(r"[{[}\],]+", line):
            continue
        m = re.match(r'^"([^"]+)"\s*:\s*(.*)$', line)
        if m:
            key, rest = m.group(1), m.group(2).rstrip(",").strip().strip('"')
            if rest in {"{", "[", "}", "]", "", "{}", "[]"}:
                out.append(humanize_key(key))
            else:
                out.append(f"{humanize_key(key)}: {rest}")
            continue
        out.append(line.strip(",").strip('"'))
    return "\n".join(out)


# ══════════════════════════════════════════════════════
#  Блоки
# ══════════════════════════════════════════════════════

def to_blocks(content: str, sec_name, seen: set,
              section_config=None,
              section_labels=None,
              skip_keys=None,
              drop_phrases: tuple = (),
              canon_patterns=None,
              extra_fixes: tuple = ()):
    section_labels = section_labels or {}
    skip_keys = skip_keys or set()
    canon_patterns = canon_patterns or []

    content = extract_payload(content)
    # раскрываем ссылки ДО полировки
    content = resolve_references(content)
    text = polish_text(content, extra_fixes)
    preamble, dump = split_preamble_and_dump(text)
    parsed = (try_parse_structured(dump if dump else text)
              if looks_like_code_dump(text) else None)
    blocks = []
    if preamble and parsed is not None:
        pre = re.sub(r"[A-Za-zА-Яа-я_][\w]*\s*=\s*$", "", preamble).strip()
        if pre and "=" not in pre and "{" not in pre and not is_service_key(pre):
            blocks.append(("h", pre))
    if parsed is not None:
        blocks.extend(flatten_structured(parsed, "", extra_fixes))
    elif looks_like_code_dump(text):
        cleaned = strip_code_syntax(text, extra_fixes)
        blocks.extend([("p", x) for x in cleaned.split("\n") if x.strip()])
    else:
        blocks = parse_rich_text(text, sec_name, section_labels, drop_phrases, extra_fixes)

    if section_config and "filter_sections" in section_config:
        fw = section_config["filter_sections"]
        blocks = [
            (k, p) for k, p in blocks
            if not (k in {"h", "p", "li", "quote"} and isinstance(p, str)
                    and any(w in p.lower() for w in fw))
        ]

    sec_norms = set()
    if sec_name:
        sec_norms.add(norm_label(sec_name))
        sec_norms.add(norm_label(humanize_key(sec_name)))
        if sec_name in section_labels:
            sec_norms.add(norm_label(section_labels[sec_name]))

    filtered = []
    prev_h = ""
    for kind, payload in blocks:
        if kind in {"h", "p", "li", "quote"} and isinstance(payload, str):
            if is_fence_or_lang(payload):
                continue
            s_clean = payload.strip().rstrip(":")
            if is_service_key(s_clean):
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
        for rx, tag in canon_patterns:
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

    # убираем висячие заголовки без содержимого
    while filtered and filtered[-1][0] == "h":
        filtered.pop()

    return filtered


def parse_rich_text(text: str, sec_name, section_labels: dict,
                    drop_phrases: tuple, extra_fixes: tuple = ()):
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
        if any(p in stripped.lower() for p in drop_phrases):
            continue
        if is_fence_or_lang(stripped) or stripped.startswith("```"):
            continue
        if sec_name and norm_label(stripped) in {
            norm_label(sec_name),
            norm_label(sec_name.replace("_", " ")),
            norm_label(humanize_key(sec_name)),
            norm_label(section_labels.get(sec_name, "")),
        }:
            continue
        if re.match(r"^=== .+ ===$", stripped):
            continue
        if stripped.startswith("|") and stripped.endswith("|"):
            cells = [c.strip() for c in stripped.split("|")[1:-1]]
            if cells and set(cells) <= {"-", "—"}:
                continue
            in_table = True
            table_rows.append(cells)
            continue
        if in_table:
            flush()
        mh = re.match(r"^(#{1,4})\s+(.+)$", stripped)
        if mh:
            blocks.append(("h", mh.group(2)))
            continue
        if re.fullmatch(r"[-_]{3,}", stripped):
            continue
        ml = re.match(r"^\s*(?:[-•*]|—)\s+(.+)$", stripped)
        if ml:
            item = ml.group(1).strip()
            if ":" in item and not item.startswith(("http", "//")):
                key, _, rest = item.partition(":")
                key_clean = key.strip().strip('"').strip("«»")
                rest_clean = rest.strip().strip('"').strip("«»")
                if key_clean and rest_clean and len(key_clean) < 40:
                    if not is_service_key(key_clean):
                        blocks.append(("p", f"{humanize_key(key_clean)}: {rest_clean}"))
                        continue
            blocks.append(("li", item))
            continue
        if sec_name and ":" in stripped:
            key, _, rest = stripped.partition(":")
            if key.strip() in {sec_name, sec_name.replace("_", " ")} and rest.strip():
                blocks.append(("p", rest.strip()))
                continue
        blocks.append(("p", re.sub(r"\*\*(.+?)\*\*", r"\1", stripped)))
    flush()
    return blocks


def emit_blocks(doc, blocks, extra_fixes: tuple = ()):
    for kind, payload in blocks:
        if isinstance(payload, str):
            s = payload.strip().rstrip(":")
            if not s:
                continue
            if is_service_key(s):
                continue
        if kind == "h":
            add_label(doc, payload, extra_fixes)
        elif kind == "quote":
            add_quote(doc, payload, extra_fixes)
        elif kind == "li":
            p = doc.add_paragraph(style="List Bullet")
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.line_spacing = 1.15
            run = p.add_run(polish_text(payload, extra_fixes))
            set_run_font(run, size=11)
        elif kind == "table":
            headers, rows = payload
            add_table(doc, headers, rows, extra_fixes)
        elif kind == "kv":
            add_kv_table(doc, payload, extra_fixes)
        else:
            add_text(doc, payload, size=11, space_after=6, extra_fixes=extra_fixes)


# ══════════════════════════════════════════════════════
#  Стили и колонтитул
# ══════════════════════════════════════════════════════

def setup_styles(doc, doc_title: str):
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
    run = p.add_run(f"{doc_title}  ·  ")
    set_run_font(run, size=9, color=MUTED)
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


# ══════════════════════════════════════════════════════
#  MAIN
# ══════════════════════════════════════════════════════

def main():
    print("=" * 60)
    print("Универсальный генератор DOCX (v4.0 + fixes v3)")
    print("=" * 60)

    global DATA_DIR
    cfg = load_config()
    paths_cfg = cfg.get("paths", {}) or {}
    if paths_cfg.get("data_dir"):
        DATA_DIR = Path(paths_cfg["data_dir"])
        print(f"   DATA_DIR из config.yaml: {DATA_DIR}")
    else:
        print(f"   DATA_DIR (default): {DATA_DIR}")

    doc_cfg = cfg.get("document", {})
    doc_title = doc_cfg.get("title", "Отчёт")
    doc_subtitle = doc_cfg.get("subtitle", "")
    doc_status = doc_cfg.get("status", "Черновик")
    doc_version = doc_cfg.get("version", "1.0")

    sections = cfg.get("sections", [])
    chapter_names = cfg.get("chapter_names", {})
    section_labels = cfg.get("section_labels", {})
    skip_keys = set(cfg.get("skip_keys", []))
    drop_phrases = tuple(cfg.get("drop_phrases", []))

    extra_fixes_raw = cfg.get("phrase_fix", [])
    extra_fixes = tuple(
        (re.compile(rx, re.I), repl)
        for rx, repl in extra_fixes_raw
    )

    canon_patterns = [
        (re.compile(rx, re.I), tag)
        for rx, tag in cfg.get("canon_patterns", [])
    ]

    if not DATA_DIR.exists():
        print(f"❌ Каталог данных не найден: {DATA_DIR}")
        print(f"   Поправь в config.yaml: paths.data_dir")
        sys.exit(1)

    # ── Собираем главы ──
    files = {}
    for fname in sorted(os.listdir(DATA_DIR)):
        if not fname.endswith(".yaml") or fname == "черновик.yaml":
            continue
        m = re.search(r"глава_(\d+)\.yaml", fname)
        if m:
            files[m.group(1)] = fname

    all_chapters = {}
    for num, fname in files.items():
        secs = parse_yaml_sections(DATA_DIR / fname)
        if not secs:
            continue
        ch_name, ch_desc = chapter_names.get(num, [f"Глава {num}", ""])
        print(f"  {fname} → {num} — {ch_name}")
        items, seen_sec = [], set()
        for sec_name, content in secs:
            if sec_name.endswith("__sections__") or sec_name in seen_sec:
                continue
            seen_sec.add(sec_name)
            items.append((sec_name, content))
        all_chapters[num] = (ch_name, ch_desc, items)

    # индекс для раскрытия ссылок
    build_field_index(all_chapters)
    print(f"   Полей в индексе ссылок: {len(GLOBAL_FIELD_INDEX)}")

    # ── Создаём документ ──
    doc = Document()
    setup_styles(doc, doc_title)

    # ── Титульная страница ──
    for _ in range(4):
        doc.add_paragraph().paragraph_format.space_after = Pt(0)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(doc_title)
    set_run_font(run, size=32, bold=True, color=NAVY)
    p.paragraph_format.space_after = Pt(16)

    if doc_subtitle:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(doc_subtitle)
        set_run_font(run, size=16, color=MUTED)
        p.paragraph_format.space_after = Pt(32)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run("━" * 40)
    set_run_font(run, size=11, color=MUTED)
    p.paragraph_format.space_after = Pt(32)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(f"{doc_status} · v{doc_version} · {datetime.now().strftime('%d.%m.%Y')}")
    set_run_font(run, size=11, color=MUTED)
    p.paragraph_format.space_after = Pt(32)

    if sections:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run("Структура документа")
        set_run_font(run, size=14, bold=True, color=NAVY)
        p.paragraph_format.space_after = Pt(16)

        for sec in sections:
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r1 = p.add_run(f"Раздел {sec['number']}  ·  ")
            set_run_font(r1, size=11, bold=True, color=NAVY)
            r2 = p.add_run(sec["title"])
            set_run_font(r2, size=11, color=INK)
            p.paragraph_format.space_after = Pt(4)

    doc.add_page_break()

    # ── Содержание ──
    add_text(doc, "Содержание", size=16, bold=True, color=NAVY, space_after=12)
    for sec in sections:
        p = doc.add_paragraph()
        run = p.add_run(f"Раздел {sec['number']}. {sec['title']}")
        set_run_font(run, size=12, bold=True, color=NAVY)
        p.paragraph_format.space_before = Pt(8)
        p.paragraph_format.space_after = Pt(4)
        for num in sec.get("chapters", []):
            ch_name = chapter_names.get(num, [f"Глава {num}", ""])[0]
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(1.0)
            run = p.add_run(f"Глава {num} — {ch_name}")
            set_run_font(run, size=11, color=INK)
            p.paragraph_format.space_after = Pt(2)
    doc.add_page_break()

    # ── Разделы ──
    seen_facts: set = set()
    is_first_chapter_in_section = True

    for sec_cfg in sections:
        print(f"\n→ Раздел {sec_cfg['number']}: {sec_cfg['title']}")

        # FIX #5: разделитель раздела всегда с новой страницы
        if not is_first_chapter_in_section:
            doc.add_page_break()

        add_section_divider(doc, sec_cfg, chapter_names)
        doc.add_page_break()

        for custom in sec_cfg.get("custom_sections", []):
            add_custom_section(
                doc,
                section_type=custom.get("type", ""),
                source=custom.get("source", ""),
                all_chapters=all_chapters,
                extra_fixes=extra_fixes,
            )

        chapter_list = sec_cfg.get("chapters", [])
        for idx, num in enumerate(chapter_list):
            if num not in all_chapters:
                print(f"  ⚠ Глава {num} не найдена")
                continue

            ch_name, ch_desc, items = all_chapters[num]

            h = doc.add_paragraph()
            r = h.add_run(f"Глава {num} — {ch_name}")
            set_run_font(r, size=16, bold=True, color=NAVY)
            h.paragraph_format.space_after = Pt(4)

            if ch_desc:
                add_text(doc, ch_desc, size=11, italic=True,
                         color=MUTED, space_after=10, extra_fixes=extra_fixes)

            if not items:
                add_text(doc, "Нет данных.", italic=True, color=MUTED)
            else:
                for sec_name, content in items:
                    blocks = to_blocks(
                        content, sec_name, seen_facts,
                        section_config=sec_cfg,
                        section_labels=section_labels,
                        skip_keys=skip_keys,
                        drop_phrases=drop_phrases,
                        canon_patterns=canon_patterns,
                        extra_fixes=extra_fixes,
                    )
                    if not blocks:
                        continue
                    # FIX #4: если все блоки пусты — не выводим заголовок
                    has_content = any(
                        (isinstance(p, str) and p.strip())
                        or (not isinstance(p, str) and p)
                        for k, p in blocks
                    )
                    if not has_content:
                        continue
                    label = section_labels.get(sec_name, humanize_key(sec_name))
                    add_label(doc, label, extra_fixes)
                    emit_blocks(doc, blocks, extra_fixes)

            # page break после главы, кроме последней
            if idx < len(chapter_list) - 1:
                doc.add_page_break()

        is_first_chapter_in_section = False

    # ── Сохранение ──
    output_path = BASE_DIR / cfg.get("output_filename", "report_4_chapter")
    if output_path.suffix.lower() != ".docx":
        output_path = output_path.with_suffix(".docx")

    try:
        doc.save(output_path)
        saved = output_path
    except PermissionError:
        stem, ext = os.path.splitext(str(output_path))
        saved = f"{stem}_{datetime.now().strftime('%Y%m%d_%H%M%S')}{ext or '.docx'}"
        doc.save(saved)
        print("⚠ Файл был открыт, сохранено с меткой времени")

    print(f"\n✓ Отчёт создан: {saved}")


if __name__ == "__main__":
    main()