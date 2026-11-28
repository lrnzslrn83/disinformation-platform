"""Prima (v7 congelata) e dopo (v8, codice del repository) sugli stessi testi salvati. Senza rete, LLM spenti.

    confronto.py <cartella con campione_v7.json, campione_v8.json, cache_v7.json, cache_v8.json>
"""
import contextlib
import csv
import io
import json
import re
import sys
import urllib.request
from collections import Counter
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.dont_write_bytecode = True
csv.field_size_limit(10**8)
OUT = Path(__file__).resolve().parent.parent
REPO = OUT.parents[2]
PREVIOUS = REPO / "prove/valutazione/20261128_selettore_v7"
SAVED = Path(sys.argv[1])
sys.path.insert(0, str(REPO))


def blocked(*args, **kwargs):
    raise AssertionError("rete non consentita")


urllib.request.urlopen = blocked
cells = json.loads((REPO / "notebooks/fact_checking_senato.ipynb").read_text(encoding="utf-8"))["cells"]
SESSION = {"A1": "pdf_475", "A2": "pdf_475", "B1": "pdf_476", "B2": "srt_senato_1h", "C1": "pdf_476", "C2": "pdf_476"}


def load(folder):
    space = {"__name__": "__main__"}
    for index in (0, 2, 4, 6, 8, 10):
        source = "".join(cells[index]["source"])
        if index == 0:
            source, count = re.subn(r"^SESSION_DIRECTORY = .*$",
                                    lambda m: f"SESSION_DIRECTORY = Path({folder.resolve().as_posix()!r})", source, flags=re.M)
            assert count == 1
        with contextlib.redirect_stdout(io.StringIO()):
            exec(compile(source, f"cella{index}", "exec"), space)
    assert not space["ENABLE_LLM_EXTRACTION"] and not space["ENABLE_LLM_VERDICT"] and not space["SEARCH_ENABLED"]
    return space


queries = json.loads((PREVIOUS / "query_v7.json").read_text(encoding="utf-8"))
store = json.loads((PREVIOUS / "documenti.json").read_text(encoding="utf-8"))
before = {r["chiave"]: r for r in json.loads((PREVIOUS / "esiti_v7.json").read_text(encoding="utf-8"))}
spaces, after, facts = {}, {}, {}
for label, item in queries.items():
    folder = PREVIOUS / "sessioni" / SESSION[label]
    space = spaces.setdefault(folder.name, load(folder))
    with open(folder / "fact_checking_senato.csv", encoding="utf-8-sig", newline="") as handle:
        claim = next(r for r in csv.DictReader(handle) if r["claim_id"] == item["claim_id"])
    facts[label] = space["fact_profile"](claim)
    for key, record in store.items():
        if record["sigla"] == label and "documento" in record:
            document = {**record["documento"], "url": record["url"]}
            result = space["selezione_fonti"].assess(document, facts[label])
            relation = space["classify_evidence"](claim, result["brano"], record["url"], space["session_source_urls"](),
                                                  result, document) if result["accettato"] else ""
            after[key] = {"url": record["url"], "relazione": relation, **result}
selector = spaces["pdf_475"]["selezione_fonti"]

# --- 1. Invarianza: cambia solo la copertura ----------------------------------------------------
FIXED = ("accettato", "categoria", "brano", "inizio", "fine", "relazione")
lines = ["| Insieme | Abbinamenti | Accettati v7 → v8 | Differenze in accettazione, categoria, brano, posizione, relazione |"
         " Candidati con copertura cambiata | «completa» → «parziale» |", "|---|---|---|---|---|---|"]
pairs = {"19 documenti dei sei claim": (before, after)}
for name in ("campione", "cache"):
    old, new = ({(r["claim_id"], r["url"]): r for r in json.loads((SAVED / f"{name}_{v}.json").read_text(encoding="utf-8"))}
                for v in ("v7", "v8"))
    pairs["15 documenti della prova di qualità" if name == "campione" else "cache delle sedute 475 e 476"] = (old, new)
details = []
for name, (old, new) in pairs.items():
    assert set(old) == set(new)
    different = [k for k in old if any(old[k].get(f) != new[k].get(f) for f in FIXED)]
    changed = [k for k in old if old[k]["accettato"] and any(
        old[k][f] != new[k][f] for f in ("parte_coperta", "parte_non_coperta", "copertura"))]
    lowered = [k for k in changed if old[k]["copertura"] == "completa" and new[k]["copertura"] == "parziale"]
    raised = [k for k in old if old[k]["accettato"] and old[k]["copertura"] == "parziale" and new[k]["copertura"] == "completa"]
    assert not raised, raised
    accepted = [sum(r["accettato"] for r in side.values()) for side in (old, new)]
    lines.append(f"| {name} | {len(old)} | {accepted[0]} → {accepted[1]} | {len(different)} | {len(changed)} | {len(lowered)} |")
    if name.startswith("cache"):
        statements = [k for k in old if old[k]["accettato"] and old[k]["tipo"] == "affermazione"]
        kinds = Counter()
        for k in statements:
            opened = new[k]["parte_non_coperta"]
            kinds["candidati da affermazioni"] += 1
            kinds["con attribuzione documentata"] += "attribuzione: " in new[k]["parte_coperta"]
            kinds["con attribuzione aperta"] += "attribuzione: " in opened
            kinds["senza alcuna parte documentata"] += not new[k]["parte_coperta"]
        details = [f"- {key}: {value}" for key, value in kinds.items()]
(OUT / "invarianza.md").write_text("\n".join([*lines, "", *details]) + "\n", encoding="utf-8")
print("\n".join([*lines, *details]))
(OUT / "esiti_v8_sei_claim.json").write_text(json.dumps(after, ensure_ascii=False, indent=1), encoding="utf-8")

# --- 2. I tre documenti di A2 -------------------------------------------------------------------
print("\nCLAIM A2:", facts["A2"]["nucleo"], "\nCONTESTO:", facts["A2"]["contesto"])
for key in ("A2.2", "A2.4", "A2.5"):
    old, new = before[key], after[key]
    print(f"\n===== {key} {new['url']}\nBRANO (invariato: {old['brano'] == new['brano']}): {' '.join(new['brano'].split())}")
    for tag, record in (("PRIMA", old), ("DOPO", new)):
        print(f"  {tag} {record['categoria']} / {record['copertura']}")
        print("    coperto:", record["parte_coperta"] or "(nulla)")
        for part in record["parte_non_coperta"].split(" | "):
            print("    aperto: ", part)
    for line in new["elementi_trovati"]:
        if line.startswith("documentato"):
            print("   ", " ".join(line.split()))

# --- 3. Controlli: fonte che attribuisce esplicitamente l'azione al soggetto corretto -------------
# Stesso claim A2 e stesso contesto reali; le frasi delle «fonti» sono COSTRUITE per il controllo.
# Corpo comune, costruito per superare la selezione: da una fonte all'altra cambia solo la frase sull'autore.
BODY = ("La legge 21 aprile 2023, n. 49, la cosiddetta legge dell'equo compenso, nasce dalla convinzione che un "
        "professionista non debba inseguire il compenso come un favore. ")
WHAT = (" ai disastri causati dai decreti Bersani con l'abolizione delle tariffe professionali, con la legge 21 aprile "
        "2023, n. 49, la cosiddetta legge dell'equo compenso.")
VARIANTS = [
    ("tace sull'autore", "Si è così messo fine" + WHAT),
    ("attribuzione esplicita al soggetto corretto", "È stato il Governo Meloni a mettere fine" + WHAT),
    ("attribuzione a un altro soggetto", "È stato il Parlamento a mettere fine" + WHAT),
    ("solo nominato nella frase vicina", "Si è così messo fine" + WHAT + " Il Governo ha commentato in conferenza stampa."),
    ("promessa, non azione compiuta", "Il Governo ha promesso di mettere fine" + WHAT),
]
CONTROLS = [(name, BODY + sentence) for name, sentence in VARIANTS]
# La sola frase, senza corpo comune: mostra che cosa fa la selezione, invariata, con una fonte breve.
CONTROLS += [("breve: " + name, sentence) for name, sentence in VARIANTS[:2]]
rows = []
for name, text in CONTROLS:
    result = selector.assess({"url": "https://esempio.invalid/controllo", "title": "Controllo costruito", "text": text}, facts["A2"])
    proof = next((" ".join(l.split()) for l in result["elementi_trovati"] if l.startswith("documentato — attribuzione")), "")
    attribution = [p for p in (result["parte_coperta"] + " | " + result["parte_non_coperta"]).split(" | ")
                   if p.startswith(("attribuzione", "identità"))]
    documented = "attribuzione: " in result["parte_coperta"]
    rows.append({"controllo": name, "fonte_costruita": text, "categoria": result["categoria"], "attribuzione_documentata": documented,
                 "righe_attribuzione": attribution, "frase_che_giustifica": proof, "parte_coperta": result["parte_coperta"],
                 "parte_non_coperta": result["parte_non_coperta"]})
    print(f"\n--- controllo: {name} | {result['categoria']} | attribuzione documentata: {documented}")
    print("    fonte:", text)
    for line in attribution:
        print("   ", line)
    print("    giustificazione:", proof or "(nessuna)")
    print("    motivo del selettore:", result["motivo"][:230])
for row, expected in zip(rows[:5], (False, True, False, False, False)):
    assert row["categoria"] == "raccolto" and row["attribuzione_documentata"] is expected, row["controllo"]
    row["riferimento_documentato"] = "riferimento: " in row["parte_coperta"]
    print(f"{row['controllo']}: riferimento documentato {row['riferimento_documentato']} | attribuzione documentata {expected}")
assert [row["riferimento_documentato"] for row in rows[:5]] == [True, True, True, True, False]
(OUT / "controlli_attribuzione.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
