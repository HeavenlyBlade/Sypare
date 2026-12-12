from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph
from lxml import etree
from lxml import html as lxml_html
from openpyxl import load_workbook
from pdfminer.high_level import extract_pages
from pdfminer.layout import LAParams, LTFigure, LTTextContainer
from pptx import Presentation


class ParserError(Exception):
    """Raised when a document can't be read."""


@dataclass
class ParsedDocument:
    source_name: str
    file_type: str
    pages: list[str] = field(default_factory=list)
    tables: list[list[list[str]]] = field(default_factory=list)
    header_footer_text: list[str] = field(default_factory=list)

    @property
    def full_text(self) -> str:
        return "\n".join(self.pages)


# ---------------------------------------------------------------- PDF


def _collect_text(container) -> list[str]:
    chunks: list[str] = []
    for element in container:
        if isinstance(element, LTTextContainer):
            chunks.append(element.get_text())
        elif isinstance(element, LTFigure):
            chunks.extend(_collect_text(element))
    return chunks


def _parse_pdf(path: Path) -> ParsedDocument:
    laparams = LAParams(all_texts=True)
    pages: list[str] = [
        "".join(_collect_text(page_layout)).rstrip()
        for page_layout in extract_pages(str(path), laparams=laparams)
    ]
    empty_indices = [i for i, text in enumerate(pages) if not text.strip()]
    if empty_indices:
        import pypdfium2 as pdfium

        pdf = pdfium.PdfDocument(str(path))
        try:
            for i in empty_indices:
                if i < len(pdf):
                    img_array = pdf[i].render(scale=2).to_numpy()
                    pages[i] = "\n".join(_ocr_lines(img_array))
        finally:
            pdf.close()

    return ParsedDocument(source_name=path.name, file_type="pdf", pages=pages)


# ------------------------------------------------- DOCX auto-numbering

_PLACEHOLDER = re.compile(r"%([1-9])")


def _roman(n: int) -> str:
    out = ""
    for value, symbol in (
        (1000, "M"),
        (900, "CM"),
        (500, "D"),
        (400, "CD"),
        (100, "C"),
        (90, "XC"),
        (50, "L"),
        (40, "XL"),
        (10, "X"),
        (9, "IX"),
        (5, "V"),
        (4, "IV"),
        (1, "I"),
    ):
        while n >= value:
            out += symbol
            n -= value
    return out


def _letters(n: int) -> str:
    out = ""
    while n > 0:
        n, remainder = divmod(n - 1, 26)
        out = chr(97 + remainder) + out
    return out


def _format_number(n: int, fmt: str) -> str:
    if fmt == "decimalZero":
        return f"{n:02d}"
    if fmt == "lowerLetter":
        return _letters(n)
    if fmt == "upperLetter":
        return _letters(n).upper()
    if fmt == "lowerRoman":
        return _roman(n).lower()
    if fmt == "upperRoman":
        return _roman(n)
    return str(n)


def _read_num_pr(p_pr) -> tuple[str | None, int | None]:
    if p_pr is None:
        return None, None
    num_pr = p_pr.find(qn("w:numPr"))
    if num_pr is None:
        return None, None
    num_id = num_pr.find(qn("w:numId"))
    ilvl = num_pr.find(qn("w:ilvl"))
    return (
        num_id.get(qn("w:val")) if num_id is not None else None,
        int(ilvl.get(qn("w:val"))) if ilvl is not None else None,
    )


def _paragraph_numbering(paragraph: Paragraph) -> tuple[str, int] | None:
    num_id, ilvl = _read_num_pr(paragraph._p.find(qn("w:pPr")))
    style = paragraph.style
    while style is not None and (num_id is None or ilvl is None):
        style_num_id, style_ilvl = _read_num_pr(style.element.find(qn("w:pPr")))
        num_id = num_id if num_id is not None else style_num_id
        ilvl = ilvl if ilvl is not None else style_ilvl
        style = style.base_style
    if num_id is None or num_id == "0":
        return None
    return num_id, ilvl or 0


class _Numbering:
    def __init__(self, doc) -> None:
        self._levels: dict[str, dict[int, tuple[int, str, str]]] = {}
        self._nums: dict[str, tuple[str, dict[int, int]]] = {}
        self._counters: dict[str, dict[int, int]] = {}
        self._load(doc)

    def _load(self, doc) -> None:
        try:
            root = doc.part.numbering_part.element
        except Exception:
            return

        for abstract in root.findall(qn("w:abstractNum")):
            levels: dict[int, tuple[int, str, str]] = {}
            for lvl in abstract.findall(qn("w:lvl")):
                start = lvl.find(qn("w:start"))
                fmt = lvl.find(qn("w:numFmt"))
                text = lvl.find(qn("w:lvlText"))
                levels[int(lvl.get(qn("w:ilvl")))] = (
                    int(start.get(qn("w:val"))) if start is not None else 1,
                    fmt.get(qn("w:val")) if fmt is not None else "decimal",
                    text.get(qn("w:val")) if text is not None else "",
                )
            self._levels[abstract.get(qn("w:abstractNumId"))] = levels

        for num in root.findall(qn("w:num")):
            abstract_ref = num.find(qn("w:abstractNumId"))
            if abstract_ref is None:
                continue
            overrides: dict[int, int] = {}
            for override in num.findall(qn("w:lvlOverride")):
                start = override.find(qn("w:startOverride"))
                if start is not None:
                    overrides[int(override.get(qn("w:ilvl")))] = int(
                        start.get(qn("w:val"))
                    )
            self._nums[num.get(qn("w:numId"))] = (
                abstract_ref.get(qn("w:val")),
                overrides,
            )

    def _next_label(self, num_id: str, ilvl: int) -> str:
        abstract_id, overrides = self._nums.get(num_id, (None, {}))
        levels = self._levels.get(abstract_id)
        if not levels or ilvl not in levels:
            return ""

        counters = self._counters.setdefault(num_id, {})
        start = overrides.get(ilvl, levels[ilvl][0])
        counters[ilvl] = counters[ilvl] + 1 if ilvl in counters else start
        for deeper in [level for level in counters if level > ilvl]:
            del counters[deeper]

        _start, fmt, pattern = levels[ilvl]
        if fmt in ("bullet", "none") or not pattern:
            return ""

        def fill(match: re.Match) -> str:
            level = int(match.group(1)) - 1
            if level not in levels:
                return ""
            value = counters.get(level, overrides.get(level, levels[level][0]))
            return _format_number(value, levels[level][1])

        return _PLACEHOLDER.sub(fill, pattern).strip()

    def prefix(self, paragraph: Paragraph) -> str:
        try:
            found = _paragraph_numbering(paragraph)
            if found is None:
                return ""
            label = self._next_label(*found)
        except Exception:
            return ""
        if not label or not paragraph.text.strip():
            return ""
        if label.isdigit():
            label += "."
        return label + " "


# --------------------------------------------------------------- DOCX


def _iter_block_items(doc):
    for child in doc.element.body.iterchildren():
        if child.tag == qn("w:p"):
            yield Paragraph(child, doc)
        elif child.tag == qn("w:tbl"):
            yield Table(child, doc)


def _table_to_rows(table: Table) -> list[list[str]]:
    return [[cell.text.strip() for cell in row.cells] for row in table.rows]


def _parse_docx(path: Path) -> ParsedDocument:
    doc = Document(str(path))
    numbering = _Numbering(doc)
    lines: list[str] = []
    tables: list[list[list[str]]] = []

    for block in _iter_block_items(doc):
        if isinstance(block, Paragraph):
            lines.append(numbering.prefix(block) + block.text)
        else:
            rows = _table_to_rows(block)
            tables.append(rows)
            for row in rows:
                lines.append("| " + " | ".join(row) + " |")

    header_footer: list[str] = []
    for section in doc.sections:
        for part in (section.header, section.footer):
            for para in part.paragraphs:
                if para.text.strip():
                    header_footer.append(para.text.strip())

    return ParsedDocument(
        source_name=path.name,
        file_type="docx",
        pages=["\n".join(lines)],
        tables=tables,
        header_footer_text=header_footer,
    )


# --------------------------------------------------------------- PPTX


def _collect_pptx_shape(shape, lines: list[str], tables: list[list[list[str]]]) -> None:
    if shape.has_text_frame:
        for para in shape.text_frame.paragraphs:
            text = para.text.strip()
            if text:
                lines.append(text)
    if shape.has_table:
        rows = [[cell.text.strip() for cell in row.cells] for row in shape.table.rows]
        tables.append(rows)
        for row in rows:
            lines.append("| " + " | ".join(row) + " |")
    if hasattr(shape, "shapes"):
        for child in shape.shapes:
            _collect_pptx_shape(child, lines, tables)


def _parse_pptx(path: Path) -> ParsedDocument:
    prs = Presentation(str(path))
    pages: list[str] = []
    tables: list[list[list[str]]] = []

    for idx, slide in enumerate(prs.slides, start=1):
        lines: list[str] = [f"SLIDE {idx}"]
        for shape in slide.shapes:
            _collect_pptx_shape(shape, lines, tables)
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                lines.extend(
                    line.strip() for line in notes.splitlines() if line.strip()
                )
        pages.append("\n".join(lines))

    return ParsedDocument(
        source_name=path.name,
        file_type="pptx",
        pages=pages,
        tables=tables,
    )


# -------------------------------------------------------- Text / Data / OCR

_OCR_ENGINE = None


def _read_text_file(path: Path) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="replace")


def _parse_txt(path: Path) -> ParsedDocument:
    return ParsedDocument(
        source_name=path.name,
        file_type="txt",
        pages=[_read_text_file(path)],
    )


def _parse_md(path: Path) -> ParsedDocument:
    raw = _read_text_file(path)
    lines: list[str] = []
    tables: list[list[list[str]]] = []
    current_table: list[list[str]] = []

    for line in raw.splitlines():
        stripped = line.strip()
        if stripped.startswith("|") and stripped.endswith("|"):
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            if all(re.fullmatch(r":?-{3,}:?", c) or not c for c in cells):
                continue
            current_table.append(cells)
            lines.append("| " + " | ".join(cells) + " |")
            continue

        if current_table:
            tables.append(current_table)
            current_table = []

        lines.append(re.sub(r"^#{1,6}\s+", "", line))

    if current_table:
        tables.append(current_table)

    return ParsedDocument(
        source_name=path.name,
        file_type="md",
        pages=["\n".join(lines)],
        tables=tables,
    )


def _parse_csv(path: Path) -> ParsedDocument:
    text = _read_text_file(path)
    rows = [
        [cell.strip() for cell in row]
        for row in csv.reader(text.splitlines())
        if any(cell.strip() for cell in row)
    ]
    tables = [rows] if rows else []
    lines = ["| " + " | ".join(row) + " |" for row in rows]
    return ParsedDocument(
        source_name=path.name,
        file_type="csv",
        pages=["\n".join(lines)],
        tables=tables,
    )


def _parse_xlsx(path: Path) -> ParsedDocument:
    wb = load_workbook(str(path), data_only=True, read_only=True)
    pages: list[str] = []
    tables: list[list[list[str]]] = []
    try:
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            rows: list[list[str]] = []
            for row in ws.iter_rows(values_only=True):
                cells = ["" if v is None else str(v).strip() for v in row]
                if any(cells):
                    rows.append(cells)
            if rows:
                tables.append(rows)
                sheet_lines = [f"SECTION {len(tables)}: {sheet_name}"]
                sheet_lines.extend("| " + " | ".join(r) + " |" for r in rows)
                pages.append("\n".join(sheet_lines))
    finally:
        wb.close()

    return ParsedDocument(
        source_name=path.name,
        file_type="xlsx",
        pages=pages,
        tables=tables,
    )


def _parse_html(path: Path) -> ParsedDocument:
    raw = _read_text_file(path)
    doc = lxml_html.fromstring(raw)
    for bad in doc.xpath("//script|//style|//noscript"):
        bad.drop_tree()

    lines: list[str] = []
    tables: list[list[list[str]]] = []
    root = doc.find("body")
    if root is None:
        root = doc

    def walk(node) -> None:
        tag = node.tag.lower() if isinstance(node.tag, str) else ""
        if tag == "table":
            rows: list[list[str]] = []
            for tr in node.xpath(".//tr"):
                cells = [
                    " ".join(td.text_content().split()) for td in tr.xpath("./th|./td")
                ]
                if any(cells):
                    rows.append(cells)
            if rows:
                tables.append(rows)
                lines.extend("| " + " | ".join(r) + " |" for r in rows)
            return
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "blockquote", "pre"):
            text = " ".join(node.text_content().split())
            if text:
                lines.append(text)
            return
        for child in node:
            walk(child)

    walk(root)
    if not lines:
        fallback = " ".join(root.text_content().split())
        if fallback:
            lines.append(fallback)

    return ParsedDocument(
        source_name=path.name,
        file_type="html",
        pages=["\n".join(lines)],
        tables=tables,
    )


def _parse_json(path: Path) -> ParsedDocument:
    data = json.loads(_read_text_file(path))
    formatted = json.dumps(data, indent=2, ensure_ascii=False)
    return ParsedDocument(
        source_name=path.name,
        file_type="json",
        pages=[formatted],
    )


def _parse_xml(path: Path) -> ParsedDocument:
    parser = etree.XMLParser(remove_blank_text=True, resolve_entities=False)
    tree = etree.fromstring(_read_text_file(path).encode("utf-8"), parser=parser)
    formatted = etree.tostring(tree, pretty_print=True, encoding="unicode")
    return ParsedDocument(
        source_name=path.name,
        file_type="xml",
        pages=[formatted],
    )


def _ocr_lines(source) -> list[str]:
    global _OCR_ENGINE
    if _OCR_ENGINE is None:
        from rapidocr_onnxruntime import RapidOCR

        _OCR_ENGINE = RapidOCR()

    result, _ = _OCR_ENGINE(source)
    return [item[1].strip() for item in (result or []) if item[1].strip()]


def _parse_image(path: Path) -> ParsedDocument:
    return ParsedDocument(
        source_name=path.name,
        file_type="image",
        pages=["\n".join(_ocr_lines(str(path)))],
    )


# -------------------------------------------------------- Front door


_PARSERS = {
    ".pdf": _parse_pdf,
    ".docx": _parse_docx,
    ".pptx": _parse_pptx,
    ".txt": _parse_txt,
    ".md": _parse_md,
    ".csv": _parse_csv,
    ".xlsx": _parse_xlsx,
    ".html": _parse_html,
    ".htm": _parse_html,
    ".json": _parse_json,
    ".xml": _parse_xml,
    ".png": _parse_image,
    ".jpg": _parse_image,
    ".jpeg": _parse_image,
}


def parse_document(file_path: str | Path) -> ParsedDocument:
    path = Path(file_path)

    if not path.is_file():
        raise ParserError(f"File not found: {path}")

    suffix = path.suffix.lower()
    parser = _PARSERS.get(suffix)
    if parser is None:
        supported = ", ".join(sorted(_PARSERS))
        raise ParserError(f"Unsupported file type '{suffix}'. Supported: {supported}.")

    try:
        result = parser(path)
    except ParserError:
        raise
    except Exception as exc:
        raise ParserError(f"Could not read {path.name}: {exc}") from exc

    if not result.full_text.strip():
        raise ParserError(
            f"No text found in {path.name}. It may be empty or unreadable."
        )
    return result
