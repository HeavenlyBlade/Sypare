import sys

from core.normalizer import normalize_document
from core.parser import parse_document
from core.segmenter import segment_text

doc = parse_document(sys.argv[1])
print(doc.full_text[:600])
print("--- clauses ---")
for clause in segment_text(normalize_document(doc).text):
    print(f"[{clause.key}] {clause.text[:60]!r}")
