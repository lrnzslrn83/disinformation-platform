"""Ricerche mirate sui claim di una registrazione, con il flusso del notebook (perform_search) e un tetto proprio.

    cerca.py <cartella della seduta> <piano.json> [--solo-anteprima]

Il piano è un elenco di {"claim_id", "fatto", "n", "query", "motivo"}. Una ricerca già salvata (stesso claim,
strategia, query e provider) si riusa senza chiamare Tavily. Ogni chiamata è registrata PRIMA di partire, errori
compresi: al massimo 5 per claim e 80 in tutto. LLM spenti. I claim revisionati da una persona non si toccano.
"""
import contextlib
import io
import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent.parent
REPO = HERE.parents[2]
PER_CLAIM, TOTAL = 5, 80
session = Path(sys.argv[1]).resolve()
plan = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
preview = "--solo-anteprima" in sys.argv
sys.path.insert(0, str(REPO))
cells = json.loads((REPO / "notebooks/fact_checking_senato.ipynb").read_text(encoding="utf-8"))["cells"]
space = {"__name__": "__main__"}
for index in (0, 2, 4, 6, 8, 10):
    source = "".join(cells[index]["source"])
    if index == 0:
        for name, value in (("SESSION_DIRECTORY", f"Path({session.as_posix()!r})"), ("CLAIM_SOURCE", '"srt"'),
                            ("SEARCH_PROVIDER", '"tavily"')):
            source, count = re.subn(rf"^{name} = .*$", lambda m: f"{name} = {value}", source, flags=re.M)
            assert count == 1, name
    with contextlib.redirect_stdout(io.StringIO()):
        exec(compile(source, f"cella{index}", "exec"), space)
assert not space["ENABLE_LLM_EXTRACTION"] and not space["ENABLE_LLM_VERDICT"]

ledger_path = HERE / "chiamate_tavily.json"
ledger = json.loads(ledger_path.read_text(encoding="utf-8")) if ledger_path.is_file() else []


def write_ledger() -> None:
    ledger_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=1), encoding="utf-8")


claims, evidence, attempts = space["load_state"](session)
by_id = {c["claim_id"]: c for c in claims}
assert len(claims) == 16 and all(item["claim_id"] in by_id for item in plan)
if not preview:
    backup = space["backup_outputs"](session)
    print("copia dei CSV:", backup.name if backup else "-")
reused = made = 0
for item in plan:
    claim = by_id[item["claim_id"]]
    if space["is_reviewed"](claim) or claim.get("esito_umano"):
        print(f"{item['fatto']}: claim revisionato da una persona, non toccato")
        continue
    strategy, query = f"verifica_{item['fatto']}_{item['n']}", item["query"]
    saved = space["saved_attempts"](attempts, item["claim_id"], strategy, query, "tavily")
    if saved and space["saved_results"](saved[-1]) and saved[-1].get("outcome") in space["COMPLETED_OUTCOMES"]:
        reused += 1
        print(f"{item['fatto']}.{item['n']} riusata: {saved[-1]['outcome']}")
        continue
    own = sum(entry["claim_id"] == item["claim_id"] for entry in ledger)
    if preview:
        print(f"{item['fatto']}.{item['n']} ({own} chiamate già fatte per il claim): {query}")
        continue

    def search(text: str, limit: int, item=item, strategy=strategy) -> list:
        count = sum(entry["claim_id"] == item["claim_id"] for entry in ledger)
        if count >= PER_CLAIM or len(ledger) >= TOTAL:
            raise space["SearchServiceError"]("tetto di chiamate autorizzate raggiunto", fatal=True)
        entry = {"n": len(ledger) + 1, "claim_id": item["claim_id"], "fatto": item["fatto"], "strategia": strategy,
                 "query": text, "inizio_utc": space["utc_now"](), "esito": "avviata", "risultati": 0}
        ledger.append(entry)
        write_ledger()
        try:
            results = space["search_tavily"](text, limit)
        except Exception as error:
            entry["esito"] = f"errore: {type(error).__name__}: {error}"[:300]
            write_ledger()
            raise
        entry.update(esito="ok", risultati=len(results))
        write_ledger()
        return results

    def record(attempt: dict, rows: list) -> None:
        space["apply_attempt"](evidence, attempts, attempt, rows)
        space["save_state"](session, claims, evidence, attempts)

    number = 1 + sum(a["claim_id"] == item["claim_id"] and a["strategia"] != strategy for a in attempts)
    with contextlib.redirect_stdout(io.StringIO()):
        attempt, rows, failure = space["perform_search"](
            claim, claim["seduta_id"], number, strategy, query, item["motivo"], "tavily", list(attempts), list(evidence),
            {}, search, space["fetch_document"], list(space["session_source_urls"]()), record, False)
    record(attempt, rows)
    made += 1
    log = json.loads(attempt["risultati"])
    states = {}
    for entry in log:
        states[entry["stato"]] = states.get(entry["stato"], 0) + 1
    print(f"{item['fatto']}.{item['n']}: {attempt['outcome']} | {states}" + (f" | {failure}" if failure else ""))
print(f"ricerche eseguite {made} | riusate {reused} | chiamate Tavily in totale {len(ledger)} su {TOTAL} | per claim "
      f"{max((sum(e['claim_id'] == c for e in ledger) for c in {e['claim_id'] for e in ledger}), default=0)} al massimo su {PER_CLAIM}")
