"""A2 (claim e contesto reali), fonti costruite SENZA il paragrafo aggiunto nel test della v8. Senza rete.

    a2_controlli.py <radice del codice> <uscita.json>
"""
import contextlib
import csv
import io
import json
import re
import sys
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.dont_write_bytecode = True
csv.field_size_limit(10**8)
OUT = Path(__file__).resolve().parent.parent
REPO = OUT.parents[2]
root, target = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
sys.path.insert(0, str(root))


def blocked(*args, **kwargs):
    raise AssertionError("rete non consentita")


urllib.request.urlopen = blocked
cells = json.loads((root / "fact_checking_senato.ipynb").read_text(encoding="utf-8"))["cells"]
session = REPO / "prove/valutazione/20261128_selettore_v7/sessioni/pdf_475"
space = {"__name__": "__main__"}
for index in (0, 2, 4, 6, 8, 10):
    source = "".join(cells[index]["source"])
    if index == 0:
        source = re.sub(r"^SESSION_DIRECTORY = .*$", lambda m: f"SESSION_DIRECTORY = Path({session.as_posix()!r})",
                        source, flags=re.M)
    if index == 2:
        source = source.replace("sys.path.insert(0, str(REPOSITORY_ROOT))", "pass")
    with contextlib.redirect_stdout(io.StringIO()):
        exec(compile(source, f"cella{index}", "exec"), space)
with open(session / "fact_checking_senato.csv", encoding="utf-8-sig", newline="") as handle:
    claim = next(r for r in csv.DictReader(handle) if r["claim_id"] == "clm_3061a198992b8a994c09")
fact = space["fact_profile"](claim)

OBJECT = " ai disastri causati dai decreti Bersani con l'abolizione delle tariffe professionali"
LAW = ", con la legge 21 aprile 2023, n. 49, la cosiddetta legge dell'equo compenso."
SOURCES = [
    ("attribuzione esplicita", "È stato il Governo Meloni a mettere fine" + OBJECT + LAW, True),
    ("attribuzione esplicita, senza citare la legge", "È stato il Governo Meloni a mettere fine" + OBJECT + ".", True),
    ("autore taciuto", "Si è così messo fine" + OBJECT + LAW, True),
    ("altro autore", "È stato il Parlamento a mettere fine" + OBJECT + LAW, True),
    ("promessa", "Il Governo ha promesso di mettere fine" + OBJECT + LAW, False),
    ("negazione", "Il Governo non ha messo fine" + OBJECT + LAW, False),
    ("stesso verbo, altro fatto", "Il Governo ha messo fine alle polemiche sulle tariffe professionali.", False),
    ("stesso verbo, fatto simile: altri decreti",
     "Il Governo ha messo fine ai disastri causati dai decreti Salvini sulla sicurezza.", False),
]
rows = []
for name, text, expected in SOURCES:
    result = space["selezione_fonti"].assess({"url": "https://esempio.invalid/a2", "title": "Fonte costruita", "text": text}, fact)
    rows.append({"controllo": name, "fonte_costruita": text, "attesa_candidata": expected, "candidata": result["accettato"],
                 "riferimento_documentato": "riferimento: " in result["parte_coperta"],
                 "attribuzione_documentata": "attribuzione: " in result["parte_coperta"],
                 "motivo": result["motivo"][:400], "coperta": result["parte_coperta"], "aperta": result["parte_non_coperta"]})
    r = rows[-1]
    print(f"{name:45} atteso {expected!s:5} candidata {r['candidata']!s:5} riferimento {r['riferimento_documentato']!s:5} "
          f"attribuzione {r['attribuzione_documentata']}")
target.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
