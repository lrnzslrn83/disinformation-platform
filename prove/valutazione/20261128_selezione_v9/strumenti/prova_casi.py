"""Esegue un file di casi con giudizio fissato su una versione congelata. Senza rete, LLM spenti.

    prova_casi.py <radice della versione> <file dei casi .py> <uscita.json>
"""
import contextlib
import importlib.util
import io
import json
import re
import sys
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.dont_write_bytecode = True
OUT = Path(__file__).resolve().parent.parent
REPO = OUT.parents[2]
root, cases_file, output = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(sys.argv[3])
sys.path.insert(0, str(root))


def blocked(*args, **kwargs):
    raise AssertionError("rete non consentita")


urllib.request.urlopen = blocked
cells = json.loads((root / "fact_checking_senato.ipynb").read_text(encoding="utf-8"))["cells"]
space = {"__name__": "__main__"}
session = REPO / "prove/valutazione/20261128_selettore_v7/sessioni/pdf_476"
for index in (0, 2, 4, 6, 8, 10):
    source = "".join(cells[index]["source"])
    if index == 0:
        source = re.sub(r"^SESSION_DIRECTORY = .*$", lambda m: f"SESSION_DIRECTORY = Path({session.as_posix()!r})",
                        source, flags=re.M)
    if index == 2:
        source = source.replace("sys.path.insert(0, str(REPOSITORY_ROOT))", "pass")
    with contextlib.redirect_stdout(io.StringIO()):
        exec(compile(source, f"cella{index}", "exec"), space)
import workers  # noqa: E402
assert Path(workers.__file__).resolve().parent.parent == root, workers.__file__
assert not space["SEARCH_ENABLED"] and not space["ENABLE_LLM_VERDICT"] and not space["ENABLE_LLM_EXTRACTION"]
spec = importlib.util.spec_from_file_location("casi", cases_file)
cases = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cases)


def row_for(claim):
    """Una riga di claim come la scrive l'estrazione: «NOME:» apre l'intervento solo nel PDF."""
    before, core, speaker = " ".join(claim["contesto"]), claim["nucleo"], claim["oratore"]
    text = f"{before} {core}".strip()
    return {"claim_id": "clm_costruito", "citazione": text if speaker else core, "frase_nucleo": core,
            "proposizione": core, "riferimenti_risolti": "[]", "contesto": f"{speaker}: {text}" if speaker else text,
            "oratore": speaker, "atto_in_esame": f"DDL n. {claim['atti'][0]}" if claim["atti"] else ""}


results = []
for item in cases.CASES:
    expected = item["attese"]
    fact = space["fact_profile"](row_for(item["claim"]))
    outcome = space["selezione_fonti"].assess({"url": f"https://esempio.invalid/{item['id']}", "title": item["id"],
                                               "text": item["testo"]}, fact)
    covered = outcome["parte_coperta"].lower()
    stated = (outcome["motivo"] + " " + outcome["parte_non_coperta"]).lower()
    failed = []
    if outcome["accettato"] != expected["candidata"]:
        failed.append(f"candidata: atteso {expected['candidata']}, ottenuto {outcome['accettato']}")
    if expected["candidata"]:
        failed += [f"manca fra le documentate: {part}" for part in expected["documentate"] if part.lower() not in covered]
        if outcome["accettato"]:
            failed += [f"brano senza: {part}" for part in expected["nel_brano"] if part.lower() not in outcome["brano"].lower()]
    failed += [f"documentata ma doveva restare aperta: {part}" for part in expected["aperte"] if part.lower() in covered]
    if expected["numero"] and f"numero {expected['numero']}" not in stated:
        failed.append(f"motivo senza «numero {expected['numero']}»")
    for key, prefix in (("attribuzione", "attribuzione: "), ("riferimento", "riferimento: ")):
        if expected[key] is True and prefix not in covered:
            failed.append(f"{key} non documentata/o")
        if expected[key] is False and prefix in covered:
            failed.append(f"{key} documentata/o a torto")
    results.append({"id": item["id"], "gruppo": item["gruppo"], "nota": item["nota"], "pertinente": expected["pertinente"],
                    "attesa_candidata": expected["candidata"], "candidata": outcome["accettato"],
                    "categoria": outcome["categoria"], "errori": failed, "brano": outcome["brano"],
                    "coperta": outcome["parte_coperta"], "aperta": outcome["parte_non_coperta"], "motivo": outcome["motivo"],
                    "contesto_intervento": fact.get("contesto_intervento"), "contesto": fact["contesto"]})
output.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"{root.name}: casi {len(results)} | tutte le attese rispettate: {sum(not r['errori'] for r in results)} | "
      f"decisione di candidatura attesa: {sum(r['candidata'] == r['attesa_candidata'] for r in results)}")
