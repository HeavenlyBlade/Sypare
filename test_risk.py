from core.comparer import compare_clauses
from core.risk import assess_clause, describe
from core.segmenter import segment_text

DEMO_A = """ARTICLE I Definitions
1.1 Services means the work described below.
1.2 Fee means $5,000 payable monthly.
ARTICLE II Payment
2.1 The Client shall pay within 30 days.
2.2 Delivery is due on January 5, 2026.
2.3 The Provider may terminate with notice."""

DEMO_B = """ARTICLE I Definitions
1.1 Services means the work described below.
1.2 Fee means $7,500 payable monthly.
ARTICLE II Payment
2.1 The Client may pay within 45 days.
2.2 Delivery is due on February 20, 2026.
2.3 The Provider may terminate with notice.
2.4 A late fee of 2% applies. The Provider shall not refund it."""

for change in compare_clauses(segment_text(DEMO_A), segment_text(DEMO_B)):
    tags = assess_clause(change)
    print(f"[{change.key}] {change.status} | risk tags: {len(tags)}")
    for tag in tags:
        print(f"      ({tag.level}) {describe(tag)}")
