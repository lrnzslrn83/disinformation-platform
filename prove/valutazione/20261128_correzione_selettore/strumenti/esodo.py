import json, re, sys
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8"); sys.dont_write_bytecode = True; sys.path.insert(0, ".")
from workers import fatto_cercato as f, selezione_fonti as sel
S = Path(sys.argv[1])
rows = json.load(open(S / "campione_dopo.json", encoding="utf-8"))
before = {(r["claim_id"], r["url"]): r for r in json.load(open(S / "campione_prima.json", encoding="utf-8"))}
docs = {}
for p in Path("prove/valutazione/20261128_qualita/documenti_letti").glob("*.json"):
    r = json.loads(p.read_text(encoding="utf-8"))
    if r.get("documento"):
        docs[r["url"]] = r["documento"]
r = next(r for r in rows if "diesse" in r["url"])
fact = {"nucleo": r["nucleo"], "contesto": r["contesto"], "serve_contesto": True, "decisione": "", "atti": []}
source = sel.parsed({**docs[r["url"]], "url": r["url"]})
sentences = [source.text[a:b] for a, b in source.segments]
frame = f.build_frame(fact); profile = sel._profile(fact)
data = [i for i, s in enumerate(sentences) if re.search(r"6,75 e 7,2 milioni", s)]
ranked = sel._rank_segments(source, profile)
print("frasi del documento:", len(sentences), "| frase con 6,75-7,2 milioni:", data)
print("1) TROVARE. Graduatoria di prima (parole):", "posizione", (ranked.index(data[0]) + 1) if data[0] in ranked else "fuori dalle prime 40")
print("   brano esaminato prima:", " ".join(before[r["claim_id"], r["url"]]["brano"].split())[:160])
items = f.link(sentences, frame, source.text)
print("   frasi che il percorso nuovo collega:", [(i["indice"], i["stato"]) for i in items])
print("   brano scelto ora contiene i dati:", "6,75 e 7,2 milioni" in " ".join(r["brano"].split()), "| contiene il calo degli attivi agricoli (8,2 -> 3,7 milioni):", "8.2 milioni" in r["brano"])
check = sel._check_window(source, profile, fact, data[0])
print("2) ACCETTARE. Sul brano giusto, il solo criterio sulle parole:", "pertinente" if check["relevant"] else "NON pertinente",
      f"({check['hit']} parole su {len(profile['terms'])}, ne servono {check['need']})")
print("   con il percorso nuovo:", r["categoria"], r["copertura"])
d = next(r for r in rows if "editorialedomani" in r["url"])
text = " ".join(docs[d["url"]]["text"].split())
print("\nBOLLO, nel brano scelto: abolito", "ha abolito il bollo" in d["brano"], "| 80 kW", "80 kilowattora" in d["brano"], "| 2027 come decorrenza", "previsto per il 2027" in d["brano"], "| Berlusconi nel brano", "Berlusconi" in d["brano"])
m = re.search(r"[^.]*Per ora[^.]*previsto per il 2027[^.]*\.", text); print("   nel documento, fuori dal brano:", m.group(0).strip() if m else None, "| distanza caratteri:", m.start() - text.find("ha abolito il bollo"))
for r in rows:
    if r["claim_id"].endswith("4cfd7e"):
        print("\nAVS", r["url"][:70], "->", r["categoria"], "|", r["motivo"])
