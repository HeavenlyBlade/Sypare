from __future__ import annotations

import re
from dataclasses import dataclass

_ARTICLE = re.compile(r"^(?:ARTICLE|Article)\s+(?:[IVXLCDM]+|\d+)\b")
_SECTION = re.compile(r"^(?:SECTION|Section)\s+\d+(?:\.\d+)*\b")
_NUMBERED = re.compile(r"^(\d+(?:\.\d+)+[.)]?|\d+[.)])\s+(?=[A-Z(\"'])")


@dataclass
class Clause:
    key: str
    label: str
    heading: str
    text: str


def _is_caps_heading(line: str) -> bool:
    letters = [ch for ch in line if ch.isalpha()]
    return (
        3 <= len(line) <= 60
        and len(letters) >= 3
        and line.isupper()
        and not line.endswith((".", ",", ";", ":"))
    )


def _heading(line: str) -> tuple[str, str] | None:
    for kind, pattern in (
        ("article", _ARTICLE),
        ("section", _SECTION),
        ("numbered", _NUMBERED),
    ):
        match = pattern.match(line)
        if match:
            return match.group(0).strip().rstrip(".)").upper(), kind
    if _is_caps_heading(line):
        return line, "caps"
    return None


def segment_text(text: str) -> list[Clause]:
    groups: list[tuple[str, str, list[str]]] = []

    for line in text.splitlines():
        found = _heading(line)

        if found is None:
            if not groups:
                groups.append(("PREAMBLE", "preamble", []))
            groups[-1][2].append(line)
            continue

        label, kind = found
        last = groups[-1] if groups else None
        if last and kind == "caps" and last[1] == "caps" and len(last[2]) == 1:
            last[2].append(line)
        else:
            groups.append((label, kind, [line]))

    seen: dict[str, int] = {}
    clauses: list[Clause] = []
    for label, _kind, lines in groups:
        seen[label] = seen.get(label, 0) + 1
        key = label if seen[label] == 1 else f"{label} #{seen[label]}"
        clauses.append(Clause(key, label, lines[0], "\n".join(lines).strip()))
    return clauses
