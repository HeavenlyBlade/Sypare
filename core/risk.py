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

_PERIOD = (
    r"\b\d+\s*(?:calendar\s+|business\s+|working\s+)?"
    r"(?:days?|weeks?|months?|years?)\b"
)

_OBLIGATION = (
    r"\b(?:shall not|must not|may not|shall|must|may|will|should|required to|"
    r"obligated to|agrees? to|entitled to|liable|indemnif\w+|terminat\w+|waive[sd]?)\b"
)

_RULES = [
    (kind, label, level, re.compile(pattern, re.IGNORECASE))
    for kind, label, level, pattern in [
        ("money", "Money amount", "high", _MONEY),
        ("percent", "Percentage", "high", r"\d+(?:\.\d+)?\s?%"),
        ("date", "Date", "high", _DATE),
        ("period", "Time period", "high", _PERIOD),
        ("obligation", "Obligation wording", "high", _OBLIGATION),
        ("number", "Number", "medium", r"\b\d+(?:[.,]\d+)*\b"),
    ]
]


def _canon(text: str) -> str:
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text.lower())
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
