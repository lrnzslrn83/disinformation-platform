"""Brani dei documenti salvati nella cache della seduta intorno a termini scelti per la lettura.

    brani.py <cartella della seduta> <espressione> <parte dell'URL> [quanti]
"""
import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
session, pattern, wanted = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
limit = int(sys.argv[4]) if len(sys.argv) > 4 else 8
for path in sorted((session / "documenti_cache").glob("*.json")):
    document = json.loads(path.read_text(encoding="utf-8"))
    if wanted not in document["url"]:
        continue
    text = " ".join(document["text"].split())
    print(f"\n=== {document['url'][:140]}\n    {document.get('title', '')[:110]} | {len(text)} caratteri")
    last, shown = -10**9, 0
    for match in re.finditer(pattern, text, re.I):
        if match.start() - last < 330 or shown >= limit:
            continue
        last, shown = match.start(), shown + 1
        print(f"  @{match.start()}: …{text[max(0, match.start() - 200):match.end() + 260]}…")
