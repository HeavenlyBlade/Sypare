import sys

from core.comparer import compare_clauses, compare_tables
from core.normalizer import normalize_document
from core.parser import parse_document
from core.segmenter import segment_text

DEMO_A = """ARTICLE I Definitions
1.1 Services means the work described below.
1.2 Fee means $5,000 payable monthly.
ARTICLE II Payment
2.1 The Client shall pay within 30 days."""

DEMO_B = """ARTICLE II Payment
2.1 The Client shall pay within 45 days.
ARTICLE I Definitions
1.1 Services means the work described below.
1.3 Late fee is 2% per month."""

if sys.argv[1] == "demo":
    clauses_a, clauses_b = segment_text(DEMO_A), segment_text(DEMO_B)
    tables_a, tables_b = [], []
else:
    doc_a, doc_b = parse_document(sys.argv[1]), parse_document(sys.argv[2])
    clauses_a = segment_text(normalize_document(doc_a).text)
    clauses_b = segment_text(normalize_document(doc_b).text)
    tables_a, tables_b = doc_a.tables, doc_b.tables

clause_changes = compare_clauses(clauses_a, clauses_b)
table_changes = compare_tables(tables_a, tables_b)

print(f"Clause changes: {len(clause_changes)} | Table changes: {len(table_changes)}")
for change in clause_changes:
    tag = " (also moved)" if change.moved and change.status == "modified" else ""
    print(f"[{change.key}] {change.status}{tag}")
    for op, old, new in change.inline:
        if op != "equal":
            print(f"      {op}: {old!r} -> {new!r}")
for change in table_changes:
    print(
        f"table {change.table} {change.kind} row={change.row} col={change.col} | {change.old!r} -> {change.new!r}"
    )
