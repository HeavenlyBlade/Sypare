from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from deepdiff import DeepDiff

from core.normalizer import clean_line
from core.segmenter import Clause

_WORD = re.compile(r"\S+")
_MATCH_THRESHOLD = 0.5
_ADDED = "added::"


@dataclass
class ClauseChange:
    key: str
    status: str  # "added" | "removed" | "modified" | "moved" | "renumbered"
    old_text: str = ""
    new_text: str = ""
    inline: list[tuple[str, str, str]] = field(default_factory=list)
    moved: bool = False
    old_key: str = ""
    new_key: str = ""


@dataclass
class TableChange:
    table: int
    kind: str  # "table_added" | "table_removed" | "row_added" | "row_removed" | "cell_changed"
    row: int | None = None
    col: int | None = None
    old: str = ""
    new: str = ""


def _fold(text: str, ignore_case: bool) -> str:
    return text.lower() if ignore_case else text


def inline_diff(
    old: str, new: str, ignore_case: bool = False
) -> list[tuple[str, str, str]]:
    old_words = _WORD.findall(old)
    new_words = _WORD.findall(new)
    matcher = SequenceMatcher(
        None,
        [_fold(w, ignore_case) for w in old_words],
        [_fold(w, ignore_case) for w in new_words],
        autojunk=False,
    )
    return [
        (tag, " ".join(old_words[a1:a2]), " ".join(new_words[b1:b2]))
        for tag, a1, a2, b1, b2 in matcher.get_opcodes()
    ]


def _find_moved(keys_a: list[str], keys_b: list[str]) -> set[str]:
    in_a, in_b = set(keys_a), set(keys_b)
    common_a = [k for k in keys_a if k in in_b]
    common_b = [k for k in keys_b if k in in_a]
    matcher = SequenceMatcher(None, common_a, common_b, autojunk=False)
    staying: set[str] = set()
    for block in matcher.get_matching_blocks():
        staying.update(common_a[block.a : block.a + block.size])
    return set(common_a) - staying


def _body(clause: Clause, ignore_case: bool) -> str:
    label = re.sub(r" #\d+$", "", clause.key)
    text = clause.text
    if text.upper().startswith(label.upper()):
        text = text[len(label) :]
    text = " ".join(text.lstrip(" \t\n.):").split())
    return _fold(text, ignore_case)


def _title(old_key: str, new_key: str) -> str:
    return new_key if old_key == new_key else f"{old_key} -> {new_key}"


def _align(
    clauses_a: list[Clause], clauses_b: list[Clause], ignore_case: bool
) -> dict[str, str]:
    bodies_a = [_body(c, ignore_case) for c in clauses_a]
    bodies_b = [_body(c, ignore_case) for c in clauses_b]
    pairs: dict[int, int] = {}
    used_b: set[int] = set()

    # Pass 1: identical wording
    waiting: dict[str, list[int]] = {}
    for j, body in enumerate(bodies_b):
        waiting.setdefault(body, []).append(j)

    for i, body in enumerate(bodies_a):
        options = waiting.get(body, [])
        if not body:
            options = [j for j in options if clauses_b[j].key == clauses_a[i].key]
        same_key = [j for j in options if clauses_b[j].key == clauses_a[i].key]
        chosen = same_key[0] if same_key else (options[0] if options else None)
        if chosen is not None:
            pairs[i] = chosen
            used_b.add(chosen)
            waiting[body].remove(chosen)

    # Pass 2: similar wording
    free_a = [i for i in range(len(clauses_a)) if i not in pairs]
    free_b = [j for j in range(len(clauses_b)) if j not in used_b]
    words_a = {i: bodies_a[i].split() for i in free_a}
    scored: list[tuple[float, bool, int, int]] = []
    matcher = SequenceMatcher(None, autojunk=False)

    for j in free_b:
        words_b = bodies_b[j].split()
        if not words_b:
            continue
        matcher.set_seq2(words_b)
        for i in free_a:
            if not words_a[i]:
                continue
            matcher.set_seq1(words_a[i])
            if (
                matcher.real_quick_ratio() < _MATCH_THRESHOLD
                or matcher.quick_ratio() < _MATCH_THRESHOLD
            ):
                continue
            score = matcher.ratio()
            if score >= _MATCH_THRESHOLD:
                same_key = clauses_a[i].key == clauses_b[j].key
                scored.append((score, same_key, i, j))

    scored.sort(key=lambda item: (-item[0], not item[1], item[2], item[3]))
    for _score, _same, i, j in scored:
        if i not in pairs and j not in used_b:
            pairs[i] = j
            used_b.add(j)

    # Pass 3: same number, different wording
    leftover_b = {clauses_b[j].key: j for j in range(len(clauses_b)) if j not in used_b}
    for i, clause in enumerate(clauses_a):
        if i in pairs:
            continue
        j = leftover_b.get(clause.key)
        if j is not None and j not in used_b:
            pairs[i] = j
            used_b.add(j)

    return {clauses_b[j].key: clauses_a[i].key for i, j in pairs.items()}


def compare_clauses(
    clauses_a: list[Clause], clauses_b: list[Clause], ignore_case: bool = False
) -> list[ClauseChange]:
    match = _align(clauses_a, clauses_b, ignore_case)
    b_for_a = {a_key: b_key for b_key, a_key in match.items()}
    by_a = {c.key: c for c in clauses_a}
    by_b = {c.key: c for c in clauses_b}
    pos_a = {c.key: i for i, c in enumerate(clauses_a)}
    pos_b = {c.key: i for i, c in enumerate(clauses_b)}

    old = {c.key: _body(c, ignore_case) for c in clauses_a}
    new = {match.get(c.key, _ADDED + c.key): _body(c, ignore_case) for c in clauses_b}
    diff = DeepDiff(old, new, view="tree")

    moved = _find_moved(
        [c.key for c in clauses_a],
        [match[c.key] for c in clauses_b if c.key in match],
    )

    found: list[tuple[tuple[int, int], ClauseChange]] = []
    modified_keys: set[str] = set()

    for level in diff.get("dictionary_item_removed", []):
        key = level.path(output_format="list")[0]
        found.append(
            (
                (1, pos_a[key]),
                ClauseChange(key, "removed", old_text=by_a[key].text, old_key=key),
            )
        )

    for level in diff.get("dictionary_item_added", []):
        key = level.path(output_format="list")[0][len(_ADDED) :]
        found.append(
            (
                (0, pos_b[key]),
                ClauseChange(key, "added", new_text=by_b[key].text, new_key=key),
            )
        )

    for level in diff.get("values_changed", []):
        a_key = level.path(output_format="list")[0]
        modified_keys.add(a_key)
        a, b = by_a[a_key], by_b[b_for_a[a_key]]
        found.append(
            (
                (0, pos_b[b.key]),
                ClauseChange(
                    _title(a.key, b.key),
                    "modified",
                    a.text,
                    b.text,
                    inline_diff(a.text, b.text, ignore_case),
                    a_key in moved,
                    a.key,
                    b.key,
                ),
            )
        )

    for b_key, a_key in match.items():
        if a_key in modified_keys:
            continue
        if a_key in moved:
            status = "moved"
        elif a_key != b_key and not (by_a[a_key].auto and by_b[b_key].auto):
            status = "renumbered"
        else:
            continue
        a, b = by_a[a_key], by_b[b_key]
        found.append(
            (
                (0, pos_b[b_key]),
                ClauseChange(
                    _title(a_key, b_key),
                    status,
                    a.text,
                    b.text,
                    [],
                    a_key in moved,
                    a_key,
                    b_key,
                ),
            )
        )

    found.sort(key=lambda item: item[0])
    return [change for _position, change in found]


def _clean_table(table: list[list[str]], ignore_case: bool) -> list[list[str]]:
    return [[_fold(clean_line(cell), ignore_case) for cell in row] for row in table]


def compare_tables(
    tables_a: list[list[list[str]]],
    tables_b: list[list[list[str]]],
    ignore_case: bool = False,
) -> list[TableChange]:
    diff = DeepDiff(
        [_clean_table(t, ignore_case) for t in tables_a],
        [_clean_table(t, ignore_case) for t in tables_b],
        view="tree",
    )
    changes: list[TableChange] = []

    for level in diff.get("values_changed", []):
        path = level.path(output_format="list")
        if len(path) == 3:
            t, r, c = path
            changes.append(
                TableChange(
                    t, "cell_changed", r, c, tables_a[t][r][c], tables_b[t][r][c]
                )
            )

    for level in diff.get("iterable_item_added", []):
        path = level.path(output_format="list")
        if len(path) == 1:
            changes.append(TableChange(path[0], "table_added"))
        elif len(path) == 2:
            t, r = path
            changes.append(
                TableChange(t, "row_added", r, new=" | ".join(tables_b[t][r]))
            )
        elif len(path) == 3:
            t, r, c = path
            changes.append(TableChange(t, "cell_changed", r, c, "", tables_b[t][r][c]))

    for level in diff.get("iterable_item_removed", []):
        path = level.path(output_format="list")
        if len(path) == 1:
            changes.append(TableChange(path[0], "table_removed"))
        elif len(path) == 2:
            t, r = path
            changes.append(
                TableChange(t, "row_removed", r, old=" | ".join(tables_a[t][r]))
            )
        elif len(path) == 3:
            t, r, c = path
            changes.append(TableChange(t, "cell_changed", r, c, tables_a[t][r][c], ""))

    changes.sort(key=lambda ch: (ch.table, ch.row or 0, ch.col or 0))
    return changes
