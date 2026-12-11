from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from core.comparer import compare_clauses, compare_tables
from core.normalizer import NormalizeOptions, normalize_document
from core.parser import parse_document
from core.renderer import render_report
from core.segmenter import segment_text


@dataclass
class CompareResult:
    html: str
    clause_count: int
    table_count: int


def _drop_table_lines(text: str) -> str:
    return "\n".join(
        line
        for line in text.splitlines()
        if not (line.startswith("| ") and line.endswith(" |"))
    )


def run_comparison(
    path_a: str | Path,
    path_b: str | Path,
    ignore_case: bool = False,
    ignore_whitespace: bool = True,
    strip_headers_footers: bool = True,
    tables_separate: bool = True,
) -> CompareResult:
    doc_a = parse_document(path_a)
    doc_b = parse_document(path_b)

    options = NormalizeOptions(
        ignore_whitespace=ignore_whitespace,
        strip_headers_footers=strip_headers_footers,
        strip_page_numbers=strip_headers_footers,
    )
    text_a = normalize_document(doc_a, options).text
    text_b = normalize_document(doc_b, options).text

    if tables_separate:
        if doc_a.tables:
            text_a = _drop_table_lines(text_a)
        if doc_b.tables:
            text_b = _drop_table_lines(text_b)

    by_paragraph = doc_a.file_type == "docx" and doc_b.file_type == "docx"
    clause_changes = compare_clauses(
        segment_text(text_a, paragraphs_if_flat=by_paragraph),
        segment_text(text_b, paragraphs_if_flat=by_paragraph),
        ignore_case,
    )
    table_changes = compare_tables(doc_a.tables, doc_b.tables, ignore_case)

    html = render_report(
        doc_a.source_name, doc_b.source_name, clause_changes, table_changes
    )
    return CompareResult(html, len(clause_changes), len(table_changes))
