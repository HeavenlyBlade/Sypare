import sys
from collections import Counter

from pdfminer.high_level import extract_pages, extract_text

path = sys.argv[1]

for number, page in enumerate(extract_pages(path), start=1):
    kinds = Counter(type(element).__name__ for element in page)
    print(f"Page {number}: {dict(kinds)}")
    if number >= 3:
        break

raw = extract_text(path)
print(f"\nextract_text() found {len(raw.strip())} characters")
print(repr(raw[:200]))
