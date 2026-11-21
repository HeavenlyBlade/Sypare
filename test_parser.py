import sys

from core.parser import parse_document

doc = parse_document(sys.argv[1])

print(f"File: {doc.source_name} ({doc.file_type})")
print(f"Pages: {len(doc.pages)} | Tables: {len(doc.tables)}")
print(f"Header/footer lines: {doc.header_footer_text}")
print("--- first 600 characters ---")
print(doc.full_text[:600])
