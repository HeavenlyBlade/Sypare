from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph
from pdfminer.high_level import extract_pages
from pdfminer.layout import LAParams, LTFigure, LTTextContainer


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
    pages: list[str] = []
    for page_layout in extract_pages(str(path), laparams=laparams):
        pages.append("".join(_collect_text(page_layout)).rstrip())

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


# -------------------------------------------------------- Front door


def parse_document(file_path: str | Path) -> ParsedDocument:
    path = Path(file_path)

    if not path.is_file():
        raise ParserError(f"File not found: {path}")

    suffix = path.suffix.lower()
    try:
        if suffix == ".pdf":
            result = _parse_pdf(path)
        elif suffix == ".docx":
            result = _parse_docx(path)
        else:
            raise ParserError(f"Unsupported file type '{suffix}'. Use .pdf or .docx.")
    except ParserError:
        raise
    except Exception as exc:
        raise ParserError(f"Could not read {path.name}: {exc}") from exc

    if not result.full_text.strip():
        raise ParserError(
            f"No text found in {path.name}. It may be a scanned image PDF (needs OCR)."
        )
    return result
