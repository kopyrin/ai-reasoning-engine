# ===========================================
# Универсальный генератор DOCX по главам маркетингового цикла
#
# Формат глав (плоский):
#   === имя_секции ===
#   Ключ 1: значение
#   Ключ 2: значение
#   === имя_секции_конец ===
#
# Все настройки отчёта — в config.yaml
#
# Запуск:
#   python report_4_chapter.py
# ===========================================

# ── Пути ─────────────────────────────────────────────
from __future__ import annotations
import io, os, re, sys, unicodedata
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

# ── Динамические пути ──
ROOT_DIR = Path(__file__).parent.parent.parent.resolve()


BASE_DIR = Path(__file__).parent  # <--- ДОБАВИТЬ ВОТ ЭТУ СТРОКУ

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
CONFIG_PATH = Path(__file__).parent / "config.yaml"
# Куда сохранять
timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
DATA_DIR = str(ROOT_DIR / "projects" / ACTIVE_PROJECT / "output")
OUTPUT = os.path.join(DATA_DIR, f"{ACTIVE_PROJECT}_Отчет_4_раздела.docx")

# ── Цвета ────────────────────────────────────────────
NAVY = RGBColor(0x1F, 0x2A, 0x44)
INK = RGBColor(0x22, 0x22, 0x22)
MUTED = RGBColor(0x5C, 0x63, 0x70)
RED = RGBColor(0xC0, 0x39, 0x2B)
LINE = "D0D5DD"
QUOTE_BG = "F4F1EA"
WARN_BG = "F8EFE6"

# Технические значения → человекочитаемые
TECH_VALUE_MAP = {
    "НЕ_УКАЗАНО": "не указано",
    "НЕ УКАЗАНО": "не указано",
    "NOT_SET": "не указано",
}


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
#  ТЕКСТ
# ══════════════════════════════════════════════════════

def fix_mojibake(text: str) -> str:
    """Восстанавливает cp1251-в-utf8 (одиночный Mojibake)."""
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


# Сокращения, после которых не капитализируем
ABBREVIATIONS = {
    "руб", "тыс", "млн", "млрд", "трлн",
    "т", "д", "п", "е", "кв", "г", "гг",
    "см", "ср", "пр", "др", "ул", "пер", "обл", "р-н", "стр", "корп",
}


def capitalize_sentences(text: str) -> str:
    """Капитализирует первое слово предложения, не после сокращений."""
    if not text:
        return text

    def cap(m):
        prefix = m.group(1)
        letter = m.group(2)
        if prefix and prefix.strip().endswith("."):
            wm = re.search(r"([a-zа-яё]+)\.$", prefix, re.I)
            if wm and wm.group(1).lower() in ABBREVIATIONS:
                return prefix + letter
        return prefix + letter.upper()

    return re.sub(r"(^|[.!?]\s+)([a-zа-яё])", cap, text, flags=re.M)


def polish_text(text: str) -> str:
    """Минимальная чистка: Mojibake, мусорные символы, НЕ_УКАЗАНО."""
    t = normalize_unicode(text or "")
    t = capitalize_sentences(t)
    t = t.replace("\t", "  ")
    t = re.sub(r"[ \t]{2,}", "  ", t)

    # НЕ_УКАЗАНО → не указано
    for k, v in TECH_VALUE_MAP.items():
        t = t.replace(k, v)
        t = t.replace(f'"{k}"', f'"{v}"')

    # Закрываем висячие кавычки
    lines = []
    for line in t.split("\n"):
        if line.count('"') % 2 == 1:
            line = line + '"'
        lines.append(line)
    t = "\n".join(lines)

    return t.strip()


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
    """Лейбл секции (например, «Управленческая проблема»)."""
    return add_text(doc, text, size=13, bold=True, color=NAVY,
                    space_before=14, space_after=4)


def add_sub_label(doc, text):
    """Подзаголовок внутри секции (например, «Шаг 1: Старт»)."""
    return add_text(doc, text, size=11, bold=True, color=NAVY,
                    space_before=10, space_after=2)


def add_kv_line(doc, key: str, value: str):
    """Строка «Ключ: значение» — ключ жирным, значение обычным."""
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.15
    r1 = p.add_run(f"{polish_text(key)}: ")
    set_run_font(r1, size=11, bold=True, color=INK)
    r2 = p.add_run(polish_text(value))
    set_run_font(r2, size=11, color=INK)
    return p


def add_quote(doc, text):
    p = add_text(doc, text, size=11, italic=True, color=INK,
                 space_before=6, space_after=8)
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
        run = p.add_run(polish_text(h))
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


def add_warning_box(doc, text):
    p = add_text(doc, text, size=10, bold=True, color=RED,
                 space_before=6, space_after=8)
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

    doc.add_page_break()


# ══════════════════════════════════════════════════════
#  Парсинг глав
# ══════════════════════════════════════════════════════

def parse_yaml_sections(filepath):
    """Разбирает файл главы на секции === имя === ... === имя_конец ===."""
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


# ══════════════════════════════════════════════════════
#  Парсинг содержимого секции
# ══════════════════════════════════════════════════════

def parse_section_content(text: str) -> list:
    """
    Разбирает плоский текст секции на блоки:
      ("sub", "Шаг 1: Старт")         — подзаголовок
      ("kv", "Ключ", "значение")       — строка Ключ: значение
      ("p", "просто текст")            — обычный абзац
      ("table", headers, rows)         — таблица из markdown-строк
    """
    blocks = []
    table_rows = []
    in_table = False

    def flush_table():
        nonlocal in_table, table_rows
        if in_table and table_rows:
            headers = table_rows[0]
            rows = table_rows[1:]
            if rows:
                blocks.append(("table", headers, rows))
        in_table = False
        table_rows = []

    # Список «заголовков-секций» — строки без значения после двоеточия
    # или с ключом вида "Шаг 1", "Действие 1", "Правило 1"
    SUB_LABEL_RX = re.compile(
        r"^(Шаг\s+\d+|Действие\s+\d+|Правило\s+\d+.*?|"
        r"Правило\s+\d+\s+—\s+(?:Если|То|Кто|Порог)):?\s*$"
    )

    # Строка "Ключ: значение" — ключ не слишком длинный
    KV_RX = re.compile(r"^([А-ЯЁA-Z][\wА-Яа-яЁё\s\-—]{0,80}?)\s*:\s*(.+)$")

    for raw in text.split("\n"):
        stripped = raw.strip()
        if not stripped:
            continue

        # markdown-таблица
        if stripped.startswith("|") and stripped.endswith("|"):
            cells = [c.strip() for c in stripped.split("|")[1:-1]]
            if cells and set(cells) <= {"-", "—", ":"}:
                continue
            in_table = True
            table_rows.append(cells)
            continue
        if in_table:
            flush_table()

        # подзаголовок типа "Шаг 1: Старт", "Действие 1: ..."
        m_sub = SUB_LABEL_RX.match(stripped)
        if m_sub:
            # если после двоеточия что-то есть — оставляем "Ключ: значение"
            if ":" in stripped and stripped.split(":", 1)[1].strip():
                # проверим, что это не подзаголовок секции, а именно шаг/действие
                prefix = stripped.split(":", 1)[0].strip()
                if re.match(r"^(Шаг|Действие|Правило)\s+\d+", prefix):
                    blocks.append(("sub", stripped))
                    continue
            blocks.append(("sub", stripped))
            continue

        # явный подзаголовок без значения после двоеточия
        if ":" in stripped:
            key, _, rest = stripped.partition(":")
            if not rest.strip():
                blocks.append(("sub", key.strip()))
                continue

        # строка "Ключ: значение"
        m_kv = KV_RX.match(stripped)
        if m_kv:
            key = m_kv.group(1).strip()
            value = m_kv.group(2).strip()
            # не превращаем в KV слишком длинные ключи
            if len(key) < 80 and value:
                blocks.append(("kv", key, value))
                continue

        # всё остальное — абзац
        blocks.append(("p", stripped))

    flush_table()
    return blocks


# ══════════════════════════════════════════════════════
#  Рендер блоков
# ══════════════════════════════════════════════════════

def emit_blocks(doc, blocks):
    for blk in blocks:
        kind = blk[0]
        if kind == "sub":
            add_sub_label(doc, blk[1])
        elif kind == "kv":
            add_kv_line(doc, blk[1], blk[2])
        elif kind == "table":
            add_table(doc, blk[1], blk[2])
        elif kind == "quote":
            add_quote(doc, blk[1])
        else:
            add_text(doc, blk[1], size=11, space_after=6)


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
    print("Универсальный генератор DOCX (v5.0, plain)")
    print("=" * 60)

    # Читаем конфиг (если его нет - используем пустой словарь)
    cfg = {}
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
            
    doc_cfg = cfg.get("document", {})
    doc_title = doc_cfg.get("title", "Отчёт")
    doc_subtitle = doc_cfg.get("subtitle", "")
    doc_status = doc_cfg.get("status", "Черновик")
    doc_version = doc_cfg.get("version", "1.0")

    sections = cfg.get("sections", [])
    chapter_names = cfg.get("chapter_names", {})
    section_labels = cfg.get("section_labels", {})

    if not os.path.exists(DATA_DIR):
        print(f"❌ Каталог данных не найден: {DATA_DIR}")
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
        secs = parse_yaml_sections(os.path.join(DATA_DIR, fname))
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
    for sec_cfg in sections:
        print(f"\n→ Раздел {sec_cfg['number']}: {sec_cfg['title']}")
        add_section_divider(doc, sec_cfg, chapter_names)

        for num in sec_cfg.get("chapters", []):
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
                         color=MUTED, space_after=10)

            if not items:
                add_text(doc, "Нет данных.", italic=True, color=MUTED)
            else:
                for sec_name, content in items:
                    label = section_labels.get(sec_name, None)
                    if label is None:
                        if re.fullmatch(r"[\wА-Яа-яЁё_]+", sec_name) and len(sec_name) > 40:
                            label = ""
                        else:
                            label = sec_name.replace("_", " ")
                    if label:
                        add_label(doc, label)

                    blocks = parse_section_content(content)
                    emit_blocks(doc, blocks)

            doc.add_page_break()

    # ── СОХРАНЕНИЕ (жестко в DATA_DIR) ──
    try:
        doc.save(OUTPUT)
        print(f"\n✓ Отчёт создан: {OUTPUT}")
    except PermissionError:
        # Если файл открыт в Word, сохраняем с другим именем
        fallback_output = str(OUTPUT).replace(".docx", "_new.docx")
        doc.save(fallback_output)
        print(f"\n⚠ Файл был открыт в Word, сохранено как: {fallback_output}")

if __name__ == "__main__":
    main()