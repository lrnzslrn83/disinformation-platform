"""Mette in ordine ripetibile i claim idonei. Non chiama alcun selettore."""
import csv, hashlib, json, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent)); sys.stdout.reconfigure(encoding="utf-8")
csv.field_size_limit(10**8)
EVAL = Path(__file__).resolve().parent.parent
pdf = json.loads((EVAL / "idonei.json").read_text(encoding="utf-8"))
with open(EVAL / "sessioni/srt_senato_1h/fact_checking_senato.csv", encoding="utf-8-sig", newline="") as handle:
    srt = [{**r, "_pool": "srt_senato_1h"} for r in csv.DictReader(handle)]
def decision(r):
    return "decision" in r.get("claim_type", "") or bool(r.get("tipo_decisione"))
for name, items in (("pdf", [r for r in pdf if r["_pool"].startswith("pdf")]), ("srt", srt)):
    kept = sorted((r for r in items if not decision(r)), key=lambda r: hashlib.sha256(("selettore-v7|" + r["claim_id"]).encode()).hexdigest())
    (EVAL / f"ordine_{name}.json").write_text(json.dumps(kept, ensure_ascii=False), encoding="utf-8")
    print(name, "idonei", len(items), "| non decisioni", len(kept))
