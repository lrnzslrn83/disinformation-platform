"""Controllo indipendente dal selettore: per ogni abbinamento in cache con un claim su emendamenti cerca il numero
scritto in TUTTO il documento (anche senza la parola «emendamento») e mostra dove compare.

    audit_numeri.py <variante> [--contesto]
"""
import csv
import hashlib
import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
csv.field_size_limit(10**8)
OUT = Path(__file__).resolve().parent.parent
REPO = OUT.parents[2]
variant = sys.argv[1]
old = {(r["claim_id"], r["url"]): r for r in json.loads((OUT / "esiti/cache_v8.json").read_text(encoding="utf-8"))}
new = {(r["claim_id"], r["url"]): r for r in json.loads((OUT / f"esiti/cache_{variant}.json").read_text(encoding="utf-8"))}
documents = {}
for name in ("2026-11-11_seduta_475_verifica", "2026-11-17_seduta_476"):
    folder = REPO / "prove/archivio/senato" / name
    legacy_path = folder / "documenti_cache.json"
    legacy = json.loads(legacy_path.read_text(encoding="utf-8")) if legacy_path.is_file() else {}
    for key in new:
        digest = hashlib.sha256(key[1].encode()).hexdigest()
        path = folder / "documenti_cache" / f"{digest}.json"
        document = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else legacy.get(digest)
        if document and key[1] not in documents:
            documents[key[1]] = document

rows = []
for key, result in new.items():
    core = result["nucleo"]
    if result["tipo"] != "affermazione" or not re.search(r"emendament|ordin[ei] del giorno", core, re.I):
        continue
    numbers = re.findall(r"(?<![\w.])[gG]?\d+(?:\.\d+)+(?![\w]|\.\d)", core)
    if not numbers:
        continue
    document = documents[key[1]]
    text = " ".join((" ".join(p.get("text") or "" for p in document.get("page_texts") or []) or document["text"]).split())
    places = [(n, m.start()) for n in numbers for m in re.finditer(rf"(?<![\w.]){re.escape(n)}(?!\w|\.\d|,\d)", text, re.I)]
    rows.append({"claim": key[0], "url": key[1], "nucleo": core, "numeri": numbers, "v8": old[key]["accettato"],
                 "dopo": result["accettato"], "occorrenze": len(places), "numeri_presenti": sorted({n for n, _ in places}),
                 "contesti": [text[max(0, p - 230) : p + 260] for _, p in places[:6]]})
(OUT / "esiti" / f"audit_numeri_{variant}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
with_number = [r for r in rows if r["occorrenze"]]
print(f"abbinamenti con claim su emendamenti: {len(rows)} | documenti che contengono almeno un numero cercato: {len(with_number)}")
print("  candidati v8:", sum(r["v8"] for r in rows), "| candidati dopo:", sum(r["dopo"] for r in rows))
for row in rows:
    if row["occorrenze"] or row["v8"] or row["dopo"]:
        print(f"{row['claim'][-6:]} v8={row['v8']!s:5} dopo={row['dopo']!s:5} cerca {row['numeri'][:3]} "
              f"nel documento {row['numeri_presenti'][:3]} x{row['occorrenze']} {row['url'][:75]}")
        if "--contesto" in sys.argv and row["occorrenze"]:
            for context in row["contesti"][:3]:
                print("      …" + context + "…")
