from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from core.comparer import ClauseChange, TableChange


@dataclass
class RiskTag:
    kind: str
    label: str
    level: str  # "high" | "medium"
    removed: list[str]
    added: list[str]


_MONTH = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|"
    r"aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
)

_DATE = (
    rf"\b{_MONTH}\.?\s+\d{{1,2}}(?:st|nd|rd|th)?(?:,?\s+\d{{4}})?\b"
    rf"|\b\d{{1,2}}(?:st|nd|rd|th)?\s+(?:of\s+)?{_MONTH}\.?(?:,?\s+\d{{4}})?\b"
    r"|\b\d{1,4}[/-]\d{1,2}[/-]\d{1,4}\b"
)

_MONEY = (
    r"(?:[$\u20ac\u00a3\u20b1]|\b(?:php|usd|eur|gbp)\b)\s?"
    r"\d+(?:,\d{3})*(?:\.\d+)?(?:\s?(?:million|billion|thousand|[kmb]\b))?"
)

_ONES = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
}
_TENS = {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
_SCALES = {
    "hundred": 100, "thousand": 1000, "million": 1_000_000, "billion": 1_000_000_000,
}
_ORDINAL_WORDS = {
    "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5,
    "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10,
    "eleventh": 11, "twelfth": 12, "thirteenth": 13, "fourteenth": 14, "fifteenth": 15,
    "sixteenth": 16, "seventeenth": 17, "eighteenth": 18, "nineteenth": 19,
    "twentieth": 20, "thirtieth": 30, "fortieth": 40, "fiftieth": 50,
    "sixtieth": 60, "seventieth": 70, "eightieth": 80, "ninetieth": 90,
    "hundredth": 100, "thousandth": 1000, "millionth": 1_000_000,
}

_NUM_WORD = "|".join([*_ONES, *_TENS, *_SCALES])
_WORD_NUMBER = rf"\b(?:{_NUM_WORD})(?:[-\s]+(?:{_NUM_WORD}))*\b"
_ORD_WORD = "|".join(_ORDINAL_WORDS)
_WORD_ORDINAL = rf"\b(?:(?:{'|'.join(_TENS)})[-\s]+)?(?:{_ORD_WORD})\b"
_ORDINAL = rf"\b\d+(?:st|nd|rd|th)\b|{_WORD_ORDINAL}"

_PERIOD = (
    rf"(?:\b\d+|{_WORD_NUMBER})\s*(?:calendar\s+|business\s+|working\s+)?"
    r"(?:days?|weeks?|months?|years?)\b"
)

_CLAIM = (
    r"\b(?:must not|should not|may not|cannot|must|should|may|will|required to|"
    r"significant(?:ly)?|statistically|proves?|demonstrates?|confirms?|rejects?|"
    r"contradicts?|concludes?|hypothesi[sz]e[sd]?)\b"
)

_RULES = [
    (kind, label, level, re.compile(pattern, re.IGNORECASE))
    for kind, label, level, pattern in [
        ("money", "Money amount", "high", _MONEY),
        ("percent", "Percentage", "high", r"\d+(?:\.\d+)?\s?%"),
        ("date", "Date", "high", _DATE),
        ("period", "Time period", "high", _PERIOD),
        ("claim", "Claim / Modal wording", "high", _CLAIM),
        ("ordinal", "Ordinal", "medium", _ORDINAL),
        ("number", "Number", "medium", rf"\b\d+(?:[.,]\d+)*\b|{_WORD_NUMBER}"),
    ]
]

_WORD_NUM_RE = re.compile(_WORD_NUMBER, re.IGNORECASE)
_WORD_ORD_RE = re.compile(_WORD_ORDINAL, re.IGNORECASE)


def _words_to_int(phrase: str) -> int | None:
    total = 0
    current = 0
    for token in re.split(r"[-\s]+", phrase.lower().strip()):
        if token in _ONES:
            current += _ONES[token]
        elif token in _TENS:
            current += _TENS[token]
        elif token in _ORDINAL_WORDS:
            val = _ORDINAL_WORDS[token]
            if val >= 100:
                current = (current or 1) * val
            else:
                current += val
        elif token == "hundred":
            current = (current or 1) * 100
        elif token in _SCALES:
            total += (current or 1) * _SCALES[token]
            current = 0
        else:
            return None
    return total + current


def _ordinal_suffix(n: int) -> str:
    if 11 <= n % 100 <= 13:
        return "th"
    return {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")


def _canon(text: str) -> str:
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text.lower())
    text = _WORD_ORD_RE.sub(
        lambda m: (
            f"{val}{_ordinal_suffix(val)}"
            if (val := _words_to_int(m.group(0))) is not None
            else m.group(0)
        ),
        text,
    )
    text = _WORD_NUM_RE.sub(
        lambda m: (
            str(val)
            if (val := _words_to_int(m.group(0))) is not None
            else m.group(0)
        ),
        text,
    )
    return " ".join(text.split())


def _extract(text: str, shown: dict[str, str]) -> dict[str, Counter]:
    found: dict[str, Counter] = {}
    for kind, _label, _level, pattern in _RULES:
        counter: Counter = Counter()
        for match in pattern.finditer(text):
            key = _canon(match.group(0))
            counter[key] += 1
            shown.setdefault(key, " ".join(match.group(0).split()))
        found[kind] = counter
        text = pattern.sub(" ", text)
    return found


def analyze_text(old: str, new: str) -> list[RiskTag]:
    shown: dict[str, str] = {}
    old_found = _extract(old, shown)
    new_found = _extract(new, shown)
    tags: list[RiskTag] = []
    for kind, label, level, _pattern in _RULES:
        removed = sorted((old_found[kind] - new_found[kind]).elements())
        added = sorted((new_found[kind] - old_found[kind]).elements())
        if removed or added:
            tags.append(
                RiskTag(
                    kind,
                    label,
                    level,
                    [shown[value] for value in removed],
                    [shown[value] for value in added],
                )
            )
    return tags


def _strip_label(text: str, key: str) -> str:
    label = re.sub(r" #\d+$", "", key)
    if text.upper().startswith(label.upper()):
        return text[len(label) :]
    return text


def assess_clause(change: ClauseChange) -> list[RiskTag]:
    if change.status in ("moved", "renumbered"):
        return []
    return analyze_text(
        _strip_label(change.old_text, change.old_key),
        _strip_label(change.new_text, change.new_key),
    )


def assess_table(change: TableChange) -> list[RiskTag]:
    return analyze_text(change.old, change.new)


def describe(tag: RiskTag) -> str:
    old = ", ".join(tag.removed) or "(none)"
    new = ", ".join(tag.added) or "(none)"
    return f"{tag.label}: {old} -> {new}"
