"""Prova di qualità: flusso normale del notebook su copie, un claim alla volta, con registro del budget Tavily.

    prova.py anteprima <area>   query che il flusso userebbe (nessuna rete)
    prova.py a-secco <area>     due giri con provider finto e rete di download finta (su un'area temporanea)
    prova.py cerca <area>       giri reali: al massimo BUDGET richieste HTTP a Tavily in tutto, anche rieseguendo
La selezione del campione vive solo qui: il notebook salvato non viene modificato.
"""
import contextlib
import hashlib
import io
import json
import re
import shutil
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.dont_write_bytecode = True
ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
BUDGET = 10
PDF = "prove/archivio/senato/2026-11-11_seduta_475_verifica"
SRT = "prove/live/senatoweb_runs/20261127_113310"
SAMPLE = [  # ordine dei giri, come in campione.md
    ("PDF-evento", PDF, "clm_cfa7da3aa92e497f00d3"),
    ("SRT-evento", SRT, "clm_8021d25efd7884c3c14d"),
    ("PDF-numero", PDF, "clm_810eb39c3c1e0f4cfd7e"),
    ("SRT-numero", SRT, "clm_cf31d6d8d99eb807c532"),
    ("PDF-decisione", PDF, "clm_f1318727213f1e89e2ed"),
]
mode, area = sys.argv[1], Path(sys.argv[2]).resolve()
LEDGER = area / "chiamate_tavily.json"
CAPTURES = area / "documenti_letti"


def copy_of(folder):
    source, target = ROOT / folder, area / "copie" / Path(folder).name
    if not target.exists():
        target.mkdir(parents=True)
        for name in ("resoconto_ufficiale.pdf", "trascrizione_completa.srt", "fact_checking_senato.csv",
                     "evidenze_senato.csv", "tentativi_senato.csv", "progress.json", "documenti_cache.json"):
            if (source / name).is_file():
                shutil.copy2(source / name, target / name)
        if (source / "documenti_cache").is_dir():
            shutil.copytree(source / "documenti_cache", target / "documenti_cache")
    return target


def notebook(directory, **overrides):
    """Le definizioni del notebook salvato (celle 0, 2, 4, 6, 8, 10); le sostituzioni valgono solo in memoria."""
    cells = json.loads((ROOT / "notebooks/fact_checking_senato.ipynb").read_text(encoding="utf-8"))["cells"]
    space = {"__name__": "__main__"}
    for index in (0, 2, 4, 6, 8, 10):
        source = "".join(cells[index]["source"])
        if index == 0:
            for name, value in {"SESSION_DIRECTORY": f"Path({str(directory)!r})", **overrides}.items():
                source, count = re.subn(rf"^{name} = .*$", lambda m: f"{name} = {value}", source, flags=re.M)
                assert count == 1, name
        with contextlib.redirect_stdout(io.StringIO()):
            exec(compile(source, f"cella{index}", "exec"), space)
    assert space["ENABLE_LLM_VERDICT"] is False and space["ENABLE_LLM_EXTRACTION"] is False
    assert space["SEARCH_PROVIDER"] == "tavily"
    return space


def ledger():
    return json.loads(LEDGER.read_text(encoding="utf-8")) if LEDGER.is_file() else []


def write_ledger(rows):
    LEDGER.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")


def guard(space, label, claim_id, fake=None):
    real = fake or space["request_search_json"]

    def counted(request, provider):
        rows = ledger()
        if len(rows) >= BUDGET:
            raise space["SearchServiceError"]("Budget della prova esaurito: richiesta non inviata.", fatal=True)
        body = json.loads(request.data.decode("utf-8"))  # il corpo non contiene la chiave, che sta nelle intestazioni
        rows.append({"n": len(rows) + 1, "casella": label, "claim_id": claim_id,
                     "il": datetime.now().astimezone().isoformat(timespec="seconds"), "richiesta": body, "esito": "inviata"})
        write_ledger(rows)  # prima dell'invio: conta anche se fallisce
        try:
            payload = real(request, provider)
        except Exception as error:
            rows[-1]["esito"] = f"errore: {type(error).__name__}: {error}"[:400]
            write_ledger(rows)
            raise
        rows[-1]["esito"] = "risposta"
        rows[-1]["risultati"] = [{"titolo": r.get("title"), "url": r.get("url"), "snippet": r.get("content")}
                                 for r in payload.get("results", [])]
        write_ledger(rows)
        return payload

    space["request_search_json"] = counted


def capturing(space, label, claim_id):
    original = space["fetch_document"]

    def fetch(url, title):
        CAPTURES.mkdir(exist_ok=True)
        path = CAPTURES / (hashlib.sha256(url.encode()).hexdigest()[:20] + ".json")
        record = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"url": url, "letture": []}
        from_cache = space["cached_document"](url) is not None
        entry = {"casella": label, "claim_id": claim_id, "da_cache": from_cache,
                 "il": datetime.now().astimezone().isoformat(timespec="seconds")}
        try:
            document = original(url, title)
        except Exception as error:
            entry["errore"] = f"{type(error).__name__}: {error}"[:600]
            record["letture"].append(entry)
            path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
            raise
        record.update(documento=document)
        record["letture"].append(entry)
        path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
        return document

    return fetch


def claim_state(space, claim_id):
    claims, evidence, attempts = space["load_state"](space["RUN_DIRECTORY"])
    claim = next(c for c in claims if c["claim_id"] == claim_id)
    return claim, [e for e in evidence if e["claim_id"] == claim_id], [a for a in attempts if a["claim_id"] == claim_id]


def run_one(label, folder, claim_id, fake_search=None, fake_fetch=None):
    space = notebook(copy_of(folder), SEARCH_ENABLED="True", MAX_PROVIDER_CALLS_PER_RUN="1")
    original_pending = space["pending_claims"]
    space["pending_claims"] = lambda claims, attempts, evidence=(): [
        c for c in original_pending(claims, attempts, evidence) if c["claim_id"] == claim_id]
    guard(space, label, claim_id, fake_search)
    if fake_fetch:
        space["fetch_document"] = fake_fetch
    output = io.StringIO()
    before = len(ledger())
    with contextlib.redirect_stdout(output):
        summary = space["run_analysis"](fetch_function=capturing(space, label, claim_id))
    claim, evidence, attempts = claim_state(space, claim_id)
    print(f"{label}: stato esecuzione {summary['status']} | nuove richieste {len(ledger()) - before} "
          f"(totale {len(ledger())}/{BUDGET}) | ricerche del claim {len(attempts)} | evidenze {len(evidence)} | "
          f"concluso {claim.get('ricerca_completata')} | stato_ricerca {claim.get('stato_ricerca')!r}")
    for attempt in attempts:
        print("   ", attempt["strategia"], "->", attempt["outcome"])
    with (area / "esecuzioni.log").open("a", encoding="utf-8") as handle:
        handle.write(f"\n===== {label} {datetime.now().isoformat(timespec='seconds')}\n{output.getvalue()}")
    return claim


if mode == "anteprima":
    for label, folder, claim_id in SAMPLE:
        space = notebook(copy_of(folder), SEARCH_ENABLED="False")
        with contextlib.redirect_stdout(io.StringIO()):
            claims, _, source, _ = space["load_session"](space["load_state"](space["RUN_DIRECTORY"])[0])
        claim = next(c for c in claims if c["claim_id"] == claim_id)
        base, warnings = space["build_query"](claim)
        print(f"== {label} {claim_id} | avvisi: {warnings} | elenco di persone: {bool(space['list_parts'](claim)[1])}")
        for strategy, query, _ in space["build_search_strategies"](claim):
            print(f"   {strategy:22} [{len(query)}] {query}")
        fact = space["fact_profile"](claim)
        print("   fatto cercato dal selettore:", json.dumps({k: v for k, v in fact.items() if v and k not in ("riferimento",)}, ensure_ascii=False)[:900])
else:
    def blocked(*args, **kwargs):
        raise AssertionError("rete non consentita nella prova a secco")

    fake = fake_fetch = None
    if mode == "a-secco":
        urllib.request.urlopen = blocked

        def fake(request, provider):
            return {"results": [{"title": "finto", "url": "https://esempio.invalid/doc", "content": "x"}]}

        def fake_fetch(url, title):
            raise RuntimeError("download finto non riuscito")
    else:
        assert mode == "cerca"
    for round_number in range(1, 6):
        print(f"--- giro {round_number}")
        progressed = False
        for label, folder, claim_id in SAMPLE:
            if len(ledger()) >= BUDGET:
                break
            space = notebook(copy_of(folder), SEARCH_ENABLED="False")
            claim, _, attempts = claim_state(space, claim_id)
            if space["is_search_complete"](claim) or space["is_reviewed"](claim):
                print(f"{label}: già concluso dal flusso, nessuna nuova chiamata")
                continue
            before = len(ledger())
            run_one(label, folder, claim_id, fake, fake_fetch)
            progressed |= len(ledger()) > before
        if len(ledger()) >= BUDGET or not progressed:
            break
    print(f"RICHIESTE TAVILY TOTALI: {len(ledger())}/{BUDGET}")
