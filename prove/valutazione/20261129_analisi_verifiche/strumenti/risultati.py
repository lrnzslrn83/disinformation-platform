"""Risultati salvati delle ricerche: URL, stato, motivo del selettore, snippet (solo per orientarsi).

    risultati.py <cartella della seduta> [prefisso della strategia]
"""
import csv
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
csv.field_size_limit(10**8)
session = Path(sys.argv[1])
prefix = sys.argv[2] if len(sys.argv) > 2 else ""
with open(session / "tentativi_senato.csv", encoding="utf-8-sig", newline="") as handle:
    attempts = list(csv.DictReader(handle))
for row in sorted(attempts, key=lambda r: r["strategia"]):
    if not row["strategia"].startswith(prefix):
        continue
    print(f"\n## {row['strategia']} | {row['claim_id'][-6:]} | {row['outcome']}\n   query: {row['query']}")
    for entry in json.loads(row["risultati"] or "[]"):
        print(f"  [{entry['posizione']}] {entry['stato']:15} {entry['url'][:130]}")
        print(f"       titolo: {entry.get('titolo', '')[:120]}")
        if entry["stato"] in ("errore_recupero", "scartato", "raccolto"):
            print(f"       motivo: {entry.get('motivo', '')[:230]}")
        print(f"       snippet: {' '.join(entry.get('snippet', '').split())[:200]}")
