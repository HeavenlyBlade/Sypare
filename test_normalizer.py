import sys
from collections import Counter

from core.normalizer import normalize_document
from core.parser import parse_document

doc = parse_document(sys.argv[1])
result = normalize_document(doc)

print(f"File: {result.source_name}")
print(f"Characters: before={len(doc.full_text)} after={len(result.text)}")
print(f"Lines removed: {len(result.removed_lines)}")
print("--- most common removed lines ---")
for line, count in Counter(result.removed_lines).most_common(8):
    print(f"{count:>4}x  {line}")
print("--- first 500 characters after cleaning ---")
print(result.text[:500])
