import sys
import webbrowser

from core.comparer import compare_clauses, compare_tables
from core.normalizer import normalize_document
from core.parser import parse_document
from core.paths import app_root
from core.renderer import render_report
from core.segmenter import segment_text

DEMO_A = """ARTICLE I Definitions
1.1 Services means the work described below.
1.2 Fee means $5,000 payable monthly.
ARTICLE II Payment
2.1 The Client shall pay within 30 days.
2.2 Delivery is due on January 5, 2026."""

DEMO_B = """ARTICLE II Payment
2.1 The Client may pay within 45 days.
2.2 Delivery is due on February 20, 2026.
ARTICLE I Definitions
1.1 Services means the work described below.
1.3 Late fee is 2% per month."""

if sys.argv[1] == "demo":
    name_a, name_b = "demo_a", "demo_b"
    clauses_a, clauses_b = segment_text(DEMO_A), segment_text(DEMO_B)
    tables_a, tables_b = [], []
else:
    doc_a, doc_b = parse_document(sys.argv[1]), parse_document(sys.argv[2])
    name_a, name_b = doc_a.source_name, doc_b.source_name
    clauses_a = segment_text(normalize_document(doc_a).text)
    clauses_b = segment_text(normalize_document(doc_b).text)
    tables_a, tables_b = doc_a.tables, doc_b.tables

html = render_report(
    name_a,
    name_b,
    compare_clauses(clauses_a, clauses_b),
    compare_tables(tables_a, tables_b),
)

out = app_root() / "report_test.html"
out.write_text(html, encoding="utf-8")
print(f"Saved: {out}")
webbrowser.open(out.as_uri())
