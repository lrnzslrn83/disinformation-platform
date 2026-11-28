"""Riesame offline della pipeline (SEARCH_ENABLED=False) su copie: stessi dati, codice vecchio o nuovo.

    riesame.py prepara            crea le copie
    riesame.py esegui <variante>  prima | dopo | umano
    riesame.py confronta
"""
import contextlib
import csv
import io
import json
import re
import shutil
import sys
import urllib.request
from collections import Counter
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.dont_write_bytecode = True
csv.field_size_limit(10**8)
REPO = Path(__file__).resolve().parents[5]
HERE = REPO / "prove/valutazione/20261128_selezione_v9/riesame_locale"  # copie di lavoro, non pubblicate
SOURCE = REPO / "prove/valutazione/20261128_qualita/copie"
FOLDERS = ["2026-11-11_seduta_475_verifica", "20261127_113310"]
AVS = "clm_810eb39c3c1e0f4cfd7e"


def read(path):
    with open(path, encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        return reader.fieldnames, list(reader)


def prepare():
    for variant in ("prima", "dopo", "umano"):
        target = HERE / "riesame" / variant
        shutil.rmtree(target, ignore_errors=True)
        for name in FOLDERS:
            shutil.copytree(SOURCE / name, target / name)
    path = HERE / "riesame/umano" / FOLDERS[0] / "fact_checking_senato.csv"
    header, rows = read(path)
    for row in rows:
        if row["claim_id"] == AVS:
            row.update(stato_revisione="revisionato", esito_umano="evidenza_insufficiente", note_revisore="revisione di prova")
    with open(path, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=header)
        writer.writeheader()
        writer.writerows(rows)
    print("copie pronte")


def run(variant):
    code = REPO / "prove/valutazione/20261128_selettore_v7/congelato/v6" if variant == "prima" else REPO

    def blocked(*args, **kwargs):
        raise AssertionError("rete non consentita")

    urllib.request.urlopen = blocked
    sys.path.insert(0, str(code))
    notebook = code / "fact_checking_senato.ipynb" if variant == "prima" else code / "notebooks/fact_checking_senato.ipynb"
    cells = json.loads(notebook.read_text(encoding="utf-8"))["cells"]
    for name in FOLDERS:
        if variant == "umano" and name != FOLDERS[0]:
            continue
        space = {"__name__": "__main__"}
        for index in (0, 2, 4, 6, 8, 10):
            source = "".join(cells[index]["source"])
            if index == 0:
                directory = str(HERE / "riesame" / variant / name)
                for key, value in (("SESSION_DIRECTORY", f"Path({directory!r})"), ("SEARCH_ENABLED", "False")):
                    source, count = re.subn(rf"^{key} = .*$", lambda m: f"{key} = {value}", source, flags=re.M)
                    assert count == 1
            if index == 2:
                source = source.replace("sys.path.insert(0, str(REPOSITORY_ROOT))", "pass")
            with contextlib.redirect_stdout(io.StringIO()):
                exec(compile(source, f"cella{index}", "exec"), space)
        import workers
        assert Path(workers.__file__).resolve().parent.parent == code.resolve()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            summary = space["run_analysis"]()
        report = summary["riesame_risultati_salvati"]
        print(f"{variant} {name}: stato {summary['status']} | chiamate al provider {summary['chiamate_provider_in_questa_esecuzione']} | "
              f"riesami {dict(Counter(i['azione'] for i in report))} | selettore {space['selezione_fonti'].SELECTOR_VERSION}")
        again = io.StringIO()
        with contextlib.redirect_stdout(again):
            second = space["run_analysis"]()
        print(f"   seconda esecuzione: riesaminati {sum(i['azione'] == 'riesaminato' for i in second['riesame_risultati_salvati'])}")


def compare():
    for name in FOLDERS:
        data = {v: {t: read(HERE / "riesame" / v / name / f"{t}.csv")[1] for t in
                    ("fact_checking_senato", "evidenze_senato", "tentativi_senato")} for v in ("prima", "dopo")}
        original = read(SOURCE / name / "fact_checking_senato.csv")[1]
        for table, key, fields in (("evidenze_senato", "evidence_id", ("relazione", "copertura", "brano_pertinente")),
                                   ("tentativi_senato", "attempt_id", ("outcome",)),
                                   ("fact_checking_senato", "claim_id", ("stato_ricerca", "ricerca_completata", "esito_proposto", "stato_revisione", "esito_umano"))):
            old = {r[key]: r for r in data["prima"][table]}
            new = {r[key]: r for r in data["dopo"][table]}
            different = [k for k in set(old) | set(new)
                         if k not in old or k not in new or any(old[k].get(f) != new[k].get(f) for f in fields)]
            print(f"{name} {table}: righe prima {len(old)}, dopo {len(new)} | diverse fra codice vecchio e nuovo: {len(different)}")
            for k in sorted(different):
                a, b = old.get(k), new.get(k)
                row = b or a
                if table == "evidenze_senato":
                    print(f"   {row['claim_id'][-6:]} {row['url'][:70]}\n      relazione {a['relazione'] if a else '(assente)'} -> "
                          f"{b['relazione'] if b else '(assente)'} | copertura {b['copertura'] if b else '-'} | storico selezioni "
                          f"{len(json.loads(b.get('storico_selezioni') or '[]')) if b else 0}")
                else:
                    print(f"   {row['claim_id'][-6:]} " + " | ".join(f"{f}: {a.get(f) if a else None} -> {b.get(f) if b else None}"
                          for f in fields if not a or not b or a.get(f) != b.get(f)))
        attempts = data["dopo"]["tentativi_senato"]
        reviewed = [r for r in attempts if r.get("versione_selettore") == "9"]
        print(f"   tentativi portati al selettore 9: {len(reviewed)} | con storico_riesami: "
              f"{sum(bool(json.loads(r.get('storico_riesami') or '[]')) for r in reviewed)}")
        claims = {r["claim_id"]: r for r in data["dopo"]["fact_checking_senato"]}
        lost = sum(len(json.loads(r.get("storico_esiti") or "[]")) > len(json.loads(claims[r["claim_id"]].get("storico_esiti") or "[]"))
                   for r in original)
        human = sum((r.get("esito_umano"), r.get("note_revisore"), r.get("stato_revisione")) !=
                    (claims[r["claim_id"]].get("esito_umano"), claims[r["claim_id"]].get("note_revisore"), claims[r["claim_id"]].get("stato_revisione"))
                    for r in original)
        print(f"   claim con storico_esiti accorciato: {lost} | campi di revisione umana cambiati: {human} | claim {len(original)} -> {len(claims)}")
    # La revisione umana di prova: il claim non va toccato.
    folder = HERE / "riesame/umano" / FOLDERS[0]
    claim = next(r for r in read(folder / "fact_checking_senato.csv")[1] if r["claim_id"] == AVS)
    rows = [r for r in read(folder / "evidenze_senato.csv")[1] if r["claim_id"] == AVS]
    tries = [r for r in read(folder / "tentativi_senato.csv")[1] if r["claim_id"] == AVS]
    print("claim con revisione umana di prova: esito_umano", claim["esito_umano"], "| note", claim["note_revisore"],
          "| evidenze", [(r["relazione"], r["versione_selettore"]) for r in rows],
          "| tentativi", [r["versione_selettore"] for r in tries])


if sys.argv[1] == "prepara":
    prepare()
elif sys.argv[1] == "esegui":
    run(sys.argv[2])
else:
    compare()
