"""Print the CHANGELOG entry of one version: python scripts/release_notes.py 1.0.0"""

import re
import sys
from pathlib import Path

text = (Path(__file__).resolve().parents[1] / "CHANGELOG.md").read_text(encoding="utf-8")
found = re.search(rf"^## {re.escape(sys.argv[1])}\b[^\n]*\n(.*?)(?=^## |\Z)", text, re.S | re.M)
if not found:
    sys.exit(f"CHANGELOG.md has no entry for {sys.argv[1]}")
print(found[1].strip())
