"""Quali parti passano da «coperte» ad aperte (i cambi di sola dicitura non contano).

    spostamenti.py <cartella con i json> [--tutti]
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
SAVED = Path(sys.argv[1])
OUT = Path(__file__).resolve().parent.parent


def bare(part: str) -> str:
    part = re.sub(r"\s*\[.*\]\s*$", "", part)
    return re.sub(r"^(?:estremi|contenuto|riferimento|attribuzione|primato): ", "", part).strip(" .:;,")


def reason(opened: list[str], clause: str) -> str:
    for part in opened:
        if bare(part) == clause or bare(part) and bare(part) in clause:
            found = re.search(r"\[(.*)\]\s*$", part)
            return found.group(1) if found else "(senza motivo)"
    return "(non più elencata)"


rows, totals = [], Counter()
for name in ("campione", "cache"):
    old, new = ({(r["claim_id"], r["url"]): r for r in json.loads((SAVED / f"{name}_{v}.json").read_text(encoding="utf-8"))}
                for v in ("v7", "v8"))
    for key, a in old.items():
        b = new[key]
        if not a["accettato"] or a["tipo"] != "affermazione":
            continue
        totals["candidati"] += 1
        before = [bare(p) for p in a["parte_coperta"].split(" | ") if p]
        kept = [bare(p) for p in b["parte_coperta"].split(" | ") if p]
        opened = [p for p in b["parte_non_coperta"].split(" | ") if p]
        lost = [c for c in before if not any(c in k or k in c for k in kept)]
        if lost:
            totals["candidati con almeno una parte riaperta"] += 1
            for clause in lost:
                why = reason(opened, clause)
                group = re.sub(r"«.*?»|\(.*?\)|n\. \d+.*", "…", why)
                if group.startswith("il brano non nomina"):
                    group = "il brano non nomina un nome citato nella parte"
                totals["motivo: " + group[:80]] += 1
                rows.append({"claim": key[0], "url": key[1], "parte": clause, "motivo": why, "brano": " ".join(b["brano"].split())})
        elif any(p.startswith("attribuzione") for p in opened):
            totals["candidati con sola attribuzione aggiunta fra le aperte"] += 1
(OUT / "parti_riaperte.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
for key, value in totals.items():
    print(f"{value:4d}  {key}")
if "--tutti" in sys.argv:
    for row in rows:
        print(f"\n{row['claim'][-6:]} {row['url'][:90]}\n  parte: {row['parte'][:200]}\n  motivo: {row['motivo'][:200]}")
