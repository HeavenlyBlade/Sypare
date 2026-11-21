from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field

from core.parser import ParsedDocument


@dataclass
class NormalizeOptions:
    ignore_whitespace: bool = True
    strip_headers_footers: bool = True
    strip_page_numbers: bool = True


@dataclass
class NormalizedDocument:
    source_name: str
    text: str
    removed_lines: list[str] = field(default_factory=list)


_CHAR_MAP = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2010": "-",
        "\u2011": "-",
        "\u2013": "-",
        "\u2014": "-",
        "\u2212": "-",
        "\u00a0": " ",
        "\t": " ",
    }
)
_INVISIBLE = re.compile(r"[\u00ad\u200b\u200c\u200d\ufeff]")
_SPACES = re.compile(r" {2,}")
_DIGITS = re.compile(r"\d+")
_PAGE_NUMBER = re.compile(
    r"^[-\s]*(?:page\s+)?\d{1,4}(?:\s*(?:of|/)\s*\d{1,4})?[-\s]*$",
    re.IGNORECASE,
)


def clean_line(line: str) -> str:
    line = unicodedata.normalize("NFKC", line)
    line = _INVISIBLE.sub("", line)
    line = line.translate(_CHAR_MAP)
    line = _SPACES.sub(" ", line)
    return line.strip()


def find_repeating_lines(
    pages_lines: list[list[str]], threshold: float = 0.5, min_pages: int = 3
) -> set[str]:
    if len(pages_lines) < min_pages:
        return set()

    counts: Counter[str] = Counter()
    for lines in pages_lines:
        keys = {_DIGITS.sub("#", line) for line in lines if len(line) >= 4}
        counts.update(keys)

    needed = max(2, math.ceil(len(pages_lines) * threshold))
    return {key for key, count in counts.items() if count >= needed}


def _drop_page_number(lines: list[str], removed: list[str]) -> None:
    for pick in (0, -1):
        filled = [i for i, line in enumerate(lines) if line]
        if filled and _PAGE_NUMBER.match(lines[filled[pick]]):
            removed.append(lines[filled[pick]])
            lines[filled[pick]] = ""


def normalize_document(
    doc: ParsedDocument, options: NormalizeOptions | None = None
) -> NormalizedDocument:
    options = options or NormalizeOptions()
    removed: list[str] = []

    pages_lines = [
        [clean_line(line) for line in page.splitlines()] for page in doc.pages
    ]

    if options.strip_headers_footers:
        fixed = {clean_line(text) for text in doc.header_footer_text}
        repeating = find_repeating_lines(pages_lines)
        for lines in pages_lines:
            for i, line in enumerate(lines):
                if not line:
                    continue
                is_fixed = line in fixed
                is_repeating = len(line) >= 4 and _DIGITS.sub("#", line) in repeating
                if is_fixed or is_repeating:
                    removed.append(line)
                    lines[i] = ""

    if options.strip_page_numbers and doc.file_type == "pdf":
        for lines in pages_lines:
            _drop_page_number(lines, removed)

    all_lines = [line for lines in pages_lines for line in lines]
    if options.ignore_whitespace:
        text = "\n".join(line for line in all_lines if line)
    else:
        text = re.sub(r"\n{3,}", "\n\n", "\n".join(all_lines)).strip()

    return NormalizedDocument(doc.source_name, text, removed)
