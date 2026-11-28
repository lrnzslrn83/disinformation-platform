"""Abbinamenti in cache con claim su emendamenti, candidati in v8: quali la v9 elimina e quali restano.

    leggi_voci.py [radice del codice]
"""
import hashlib
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.dont_write_bytecode = True
OUT = Path(__file__).resolve().parent.parent
REPO = OUT.parents[2]
sys.path.insert(0, str(REPO))
from workers import selezione_fonti as selector  # noqa: E402


def load(name):
    return {(r["claim_id"], r["url"]): r for r in json.loads((OUT / "esiti" / name).read_text(encoding="utf-8"))}


old, new = load("cache_v8.json"), load("cache_v9.json")
chosen = [k for k, r in old.items() if r["tipo"] == "affermazione" and r["accettato"]
          and any(word in r["nucleo"].lower() for word in ("emendament", "ordine del giorno"))]
caches = []
for name in ("2026-11-11_seduta_475_verifica", "2026-11-17_seduta_476"):
    folder = REPO / "prove/archivio/senato" / name
    legacy = folder / "documenti_cache.json"
    caches.append((folder, json.loads(legacy.read_text(encoding="utf-8")) if legacy.is_file() else {}))


def document(url):
    digest = hashlib.sha256(url.encode()).hexdigest()
    for folder, legacy in caches:
        path = folder / "documenti_cache" / f"{digest}.json"
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
        if legacy.get(digest):
            return legacy[digest]
    raise KeyError(url)


def short(text, limit):
    return " ".join(str(text).split())[:limit]


rows = []
for key in chosen:
    before, after = old[key], new[key]
    source = selector.Document({**document(key[1]), "url": key[1]})
    rows.append({"claim": key[0], "url": key[1], "claim_testo": before["nucleo"], "legislatura_documento": source.legislature(),
                 "ramo_documento": source.chamber(), "resta_candidato": after["accettato"], "brano_v8": before["brano"],
                 "brano_v9": after["brano"], "motivo_v9": after["motivo"], "coperto_v8": before["parte_coperta"],
                 "coperto_v9": after["parte_coperta"]})
(OUT / "esiti/voci_in_cache.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
for wanted, title in ((False, "ELIMINATI"), (True, "RESTANO")):
    print(f"\n================= {title}: {sum(r['resta_candidato'] is wanted for r in rows)}")
    for row in rows:
        if row["resta_candidato"] is not wanted:
            continue
        print(f"\n{row['claim'][-6:]} {row['url'][:100]}\n  claim: {short(row['claim_testo'], 150)}\n"
              f"  documento: legislatura {row['legislatura_documento']} | ramo {row['ramo_documento'] or '-'}")
        print("  brano v8:", short(row["brano_v8"], 290))
        if wanted:
            print("  coperto v8:", short(row["coperto_v8"], 150) or "(nulla)", "\n  coperto v9:", short(row["coperto_v9"], 200) or "(nulla)")
        else:
            print("  motivo v9:", short(row["motivo_v9"], 200))
