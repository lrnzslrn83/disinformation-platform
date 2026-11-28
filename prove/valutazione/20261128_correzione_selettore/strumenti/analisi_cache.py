import json, sys
from collections import Counter
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8"); sys.path.insert(0, ".")
from workers import fatto_cercato as f
S = Path(sys.argv[1])
a = {(r["claim_id"], r["url"]): r for r in json.load(open(S / "cache_prima.json", encoding="utf-8"))}
b = {(r["claim_id"], r["url"]): r for r in json.load(open(S / "cache_dopo.json", encoding="utf-8"))}
assert set(a) == set(b)
paths, claims_by_path, amb = Counter(), {}, Counter()
for key, r in b.items():
    frame = f.build_frame({"nucleo": r["nucleo"], "contesto": r["contesto"]})
    r["_percorso"] = frame["percorso"] if r["tipo"] == "affermazione" else "(decisione o evento)"
    paths[r["_percorso"] or "nessuno"] += 1
    claims_by_path.setdefault(r["_percorso"] or "nessuno", set()).add(key[0])
    amb["con ambiguita"] += bool(frame["ambiguo"]); amb["con primato"] += bool(frame["primato"])
print("abbinamenti:", len(b), "| claim distinti:", len({k[0] for k in b}), "| documenti distinti:", len({k[1] for k in b}))
print("percorso:", dict(paths), "| claim per percorso:", {k: len(v) for k, v in claims_by_path.items()}, "|", dict(amb))
changes = Counter((a[k]["categoria"], b[k]["categoria"], b[k]["_percorso"] or "nessuno") for k in b if a[k]["categoria"] != b[k]["categoria"])
print("cambi di categoria (prima, dopo, percorso):")
for c, n in sorted(changes.items()):
    print("  ", c, n)
passage = [k for k in b if a[k]["categoria"] == b[k]["categoria"] and b[k]["accettato"] and a[k]["brano"] != b[k]["brano"]]
cover = [k for k in b if a[k]["categoria"] == b[k]["categoria"] and b[k]["accettato"] and a[k]["copertura"] != b[k]["copertura"]]
print("accettati prima e dopo con brano diverso:", len(passage), "| con copertura diversa:", len(cover), Counter((a[k]["copertura"], b[k]["copertura"]) for k in cover))
print("decisioni/eventi cambiati:", sum(1 for k in b if b[k]["tipo"] != "affermazione" and (a[k]["categoria"] != b[k]["categoria"] or a[k]["brano"] != b[k]["brano"])), "su", sum(r["tipo"] != "affermazione" for r in b.values()))
changed = [k for k in b if a[k]["categoria"] != b[k]["categoria"]]
json.dump([{"claim_id": k[0], "url": k[1], "percorso": b[k]["_percorso"], "prima": a[k], "dopo": b[k]} for k in changed + passage],
          open(S / "cambi.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
order = {}
for n, k in enumerate(sorted(changed, key=lambda k: (k[0], k[1]))):
    old, new = a[k], b[k]
    if k[0] not in order:
        order[k[0]] = len(order)
        print(f"\n##### claim {k[0][-6:]} percorso={new['_percorso'] or 'nessuno'}")
        print("  NUCLEO:", new["nucleo"][:330]); print("  CONTESTO:", " / ".join(new["contesto"])[:300])
        fr = f.build_frame({"nucleo": new["nucleo"], "contesto": new["contesto"]})
        print("  QUADRO:", f.describe(fr, new["parlante"]), "| oggetto:", fr["oggetto"], "| azione:", fr["azione"])
    print(f" -- [{n}] {old['categoria']} -> {new['categoria']} | {k[1][:110]}")
    print("    motivo:", new["motivo"][:260])
    shown = new if new["brano"] else old
    print("    brano" + ("" if new["brano"] else " (precedente)") + ":", " ".join(shown["brano"].split())[:620])
