import sys

from core.normalizer import normalize_document
from core.parser import parse_document
from core.segmenter import segment_text

DEMO = """SERVICE AGREEMENT
This agreement is made on January 5, 2026.
ARTICLE I Definitions
1.1 Services means the work described below.
1.2 Fee means $5,000 payable monthly.
ARTICLE II Payment
2.1 The Client shall pay within 30 days.
3.5 million pesos is the liability cap."""

if sys.argv[1] == "demo":
    text = DEMO
else:
    text = normalize_document(parse_document(sys.argv[1])).text

clauses = segment_text(text)
print(f"Clauses found: {len(clauses)}")
for clause in clauses[:12]:
    preview = clause.text.replace("\n", " ")[:70]
    print(f"[{clause.key}] {len(clause.text)} chars | {preview}")
