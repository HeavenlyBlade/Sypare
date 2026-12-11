from __future__ import annotations

import re
from dataclasses import dataclass

# ----------------------------------------------------------------- patterns
_ARTICLE = re.compile(r"^(?:ARTICLE|Article)\s+(?:[IVXLCDM]+|\d+)\b")
_SECTION = re.compile(r"^(?:SECTION|Section)\s+\d+(?:\.\d+)*\b")
_CHAPTER = re.compile(
    r"^(?:CHAPTER|Chapter)\s+(?:[IVXLCDM]+|\d+|(?i:one|two|three|four|five|six|seven|eight|nine|ten))\b"
)
_SLIDE = re.compile(r"^(?:SLIDE|Slide)\s+\d+\b")
_APPENDIX = re.compile(r"^(?:APPENDIX|Appendix)\s+(?:[A-Z]|\d+)\b")
_DOTTED = re.compile(r"^\d+(?:\.\d+)+[.)]?\s+(?=[A-Z(\"'])")
_SINGLE = re.compile(r"^\d+[.)]\s+(?=[A-Z(\"'])")
_LETTERED = re.compile(r"^(?:[IVXLCDM]+|[A-Z])\.\s+(?=[A-Z])")
_CAPTION = re.compile(r"^(?:table|figure|fig\.|source|note)\b", re.IGNORECASE)

_END_PUNCT = (".", ",", ";", ":", "?", "!")

_SMALL_WORDS = {
    "a",
    "an",
    "and",
    "as",
    "at",
    "by",
    "for",
    "from",
    "in",
    "into",
    "of",
    "on",
    "or",
    "per",
    "the",
    "to",
    "via",
    "vs",
    "with",
    "its",
    "their",
}

_KNOWN_HEADINGS = {
    "abstract",
    "acknowledgment",
    "acknowledgments",
    "acknowledgement",
    "acknowledgements",
    "dedication",
    "introduction",
    "background",
    "background of the study",
    "statement of the problem",
    "objectives of the study",
    "general objective",
    "specific objectives",
    "significance of the study",
    "scope and limitations",
    "scope and delimitations",
    "scope and limitation",
    "definition of terms",
    "theoretical framework",
    "conceptual framework",
    "review of related literature",
    "related literature",
    "related studies",
    "related work",
    "methodology",
    "methods",
    "research design",
    "respondents of the study",
    "respondents",
    "population and sampling",
    "sampling technique",
    "research instrument",
    "data gathering procedure",
    "data collection",
    "statistical treatment",
    "data analysis",
    "results",
    "results and discussion",
    "findings",
    "discussion",
    "summary",
    "summary of findings",
    "conclusion",
    "conclusions",
    "recommendations",
    "references",
    "bibliography",
    "appendix",
    "appendices",
    "table of contents",
    "list of tables",
    "list of figures",
    "keywords",
    "key words",
    "index terms",
}

_MIN_HEADINGS = 2  # fewer strong headings than this = "flat" document
_STACK_AFTER = {"chapter", "appendix"}
_STACK_WITH = {"caps", "known", "title"}


@dataclass
class Clause:
    key: str
    label: str
    heading: str
    text: str
    auto: bool = False


# ----------------------------------------------------------- heading checks
def _is_caps_heading(line: str) -> bool:
    letters = [ch for ch in line if ch.isalpha()]
    return (
        3 <= len(line) <= 60
        and len(letters) >= 3
        and line.isupper()
        and not line.endswith(_END_PUNCT)
    )


def _is_title_heading(line: str) -> bool:
    if not 4 <= len(line) <= 90 or line.endswith(_END_PUNCT):
        return False
    if any(ch.isdigit() or ch in "|:_" for ch in line):
        return False
    words = line.split()
    if not 2 <= len(words) <= 12 or not line[0].isupper():
        return False
    for word in words[1:]:
        bare = word.strip("()\"'").lower()
        if bare in _SMALL_WORDS:
            continue
        first = word.lstrip("(\"'")[:1]
        if first.isalpha() and not first.isupper():
            return False
    return True


def _short_plain(line: str) -> bool:
    return len(line) <= 80 and not line.endswith(_END_PUNCT)


def _heading(line: str) -> tuple[str, str] | None:
    if not line or line.startswith("| ") or _CAPTION.match(line):
        return None

    for kind, pattern in (
        ("article", _ARTICLE),
        ("section", _SECTION),
        ("chapter", _CHAPTER),
        ("slide", _SLIDE),
        ("appendix", _APPENDIX),
        ("dotted", _DOTTED),
    ):
        match = pattern.match(line)
        if match:
            return match.group(0).strip().rstrip(".)").upper(), kind

    if _SINGLE.match(line) and _short_plain(line):
        return _SINGLE.match(line).group(0).strip().rstrip(".)").upper(), "single"
    if _LETTERED.match(line) and _short_plain(line):
        return line.upper(), "lettered"

    if line.rstrip(":").strip().lower() in _KNOWN_HEADINGS:
        return line.rstrip(":").strip().upper(), "known"
    if _is_caps_heading(line):
        return line.upper(), "caps"
    if _is_title_heading(line):
        return line.upper(), "title"
    return None


# ------------------------------------------------------------- segmentation
def _paragraph_clauses(lines: list[str]) -> list[Clause]:
    clauses: list[Clause] = []
    for line in lines:
        if not line.strip():
            continue
        key = f"Para {len(clauses) + 1}"
        clauses.append(Clause(key, key.upper(), line[:60], line.strip(), auto=True))
    return clauses


def segment_text(text: str, paragraphs_if_flat: bool = False) -> list[Clause]:
    lines = text.splitlines()
    found = [_heading(line) for line in lines]

    strong = sum(1 for item in found if item and item[1] != "title")
    if paragraphs_if_flat and strong < _MIN_HEADINGS:
        return _paragraph_clauses(lines)

    groups: list[tuple[str, str, list[str]]] = []
    for line, item in zip(lines, found):
        if item is None:
            if not groups:
                groups.append(("PREAMBLE", "preamble", []))
            groups[-1][2].append(line)
            continue

        label, kind = item
        last = groups[-1] if groups else None
        stackable = (
            last is not None
            and len(last[2]) == 1
            and (
                (last[1] in _STACK_AFTER and kind in _STACK_WITH)
                or (last[1] == "caps" and kind == "caps")
            )
        )
        if stackable:
            last[2].append(line)
        else:
            groups.append((label, kind, [line]))

    seen: dict[str, int] = {}
    clauses: list[Clause] = []
    for label, _kind, group_lines in groups:
        seen[label] = seen.get(label, 0) + 1
        key = label if seen[label] == 1 else f"{label} #{seen[label]}"
        clauses.append(
            Clause(key, label, group_lines[0], "\n".join(group_lines).strip())
        )
    return clauses
