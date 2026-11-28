"""Tutti i cambiamenti fra la v8 e una variante su abbinamenti salvati, brani scartati compresi.

    differenze.py <variante> [--leggi accettazione|brano|copertura]
"""
import json
import sys
from collections import Counter
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
OUT = Path(__file__).resolve().parent.parent
variant = sys.argv[1]
read = sys.argv[sys.argv.index("--leggi") + 1] if "--leggi" in sys.argv else ""


def load(name, version):
    rows = json.loads((OUT / "esiti" / f"{name}_{version}.json").read_text(encoding="utf-8"))
    return {(r.get("claim_id") or r["chiave"], r["url"]): r for r in rows}


def bare(parts):
    return {part.split(" [")[0] for part in parts.split(" | ") if part}


changes = []
for name, title in (("sei", "19 documenti dei sei claim"), ("campione", "15 della prova di qualità"), ("cache", "cache 475/476")):
    old, new = load(name, "v8"), load(name, variant)
    assert set(old) == set(new)
    totals = Counter()
    for key, a in old.items():
        b = new[key]
        kinds = []
        if a["accettato"] != b["accettato"]:
            kinds.append("accettazione")
            totals["scartato -> candidato" if b["accettato"] else "candidato -> scartato"] += 1
        else:
            if a["brano"] != b["brano"]:
                kinds.append("brano")
                totals["brano diverso, resta " + ("candidato" if b["accettato"] else "scartato")] += 1
            if a["accettato"] and bare(a["parte_coperta"]) != bare(b["parte_coperta"]):
                kinds.append("copertura")
                totals["parti documentate cambiate, resta candidato"] += 1
            if a["categoria"] != b["categoria"]:
                totals[f"categoria {a['categoria']} -> {b['categoria']}"] += 1
        for kind in kinds:
            changes.append({"insieme": title, "tipo": kind, "claim": key[0], "url": key[1],
                            "nucleo": b.get("nucleo", ""), "prima": a, "dopo": b})
    print(f"{title}: {len(old)} abbinamenti | candidati {sum(r['accettato'] for r in old.values())} -> "
          f"{sum(r['accettato'] for r in new.values())} | {dict(totals) or 'nessun cambiamento'}")
(OUT / "esiti" / f"differenze_{variant}.json").write_text(json.dumps(changes, ensure_ascii=False, indent=1), encoding="utf-8")


def flat(text, limit):
    return " ".join(str(text).split())[:limit]


for change in changes:
    if change["tipo"] != read:
        continue
    a, b = change["prima"], change["dopo"]
    print(f"\n### {change['claim'][-6:]} {change['url'][:105]}")
    print("claim:", flat(change["nucleo"], 230))
    print(f"v8 {a['accettato']} {a['categoria']} | coperto: {flat(a['parte_coperta'], 220)}")
    print("   brano v8:", flat(a["brano"], 380))
    print(f"{variant} {b['accettato']} {b['categoria']} | coperto: {flat(b['parte_coperta'], 220)}")
    if a["brano"] != b["brano"]:
        print("   brano nuovo:", flat(b["brano"], 420))
    print("   motivo:", flat(b["motivo"], 270))
