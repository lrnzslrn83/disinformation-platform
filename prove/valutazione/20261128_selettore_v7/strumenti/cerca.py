"""Una chiamata Tavily per claim, al massimo 6 in tutto (errori compresi), poi download diretto dei risultati."""
import contextlib, io, json, os, sys
sys.path.insert(0, __file__.rsplit("cerca.py", 1)[0]); sys.stdout.reconfigure(encoding="utf-8"); sys.dont_write_bytecode = True
import banco
LIMIT = 6
ledger_path = banco.EVAL / "chiamate_tavily.json"
queries = json.loads((banco.EVAL / "query_v7.json").read_text(encoding="utf-8"))
space = banco.load("v7", banco.EVAL / "sessioni/srt_senato_1h", network=True)
assert os.environ.get("TAVILY_API_KEY", "").strip(), "chiave assente: nessuna chiamata fatta"
ledger = json.loads(ledger_path.read_text(encoding="utf-8")) if ledger_path.is_file() else []

def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")

for label, item in queries.items():
    if any(entry["sigla"] == label for entry in ledger):
        continue  # mai ripetere
    assert len(ledger) < LIMIT
    strategy, query = item["strategie"][0][:2]
    entry = {"n": len(ledger) + 1, "sigla": label, "claim_id": item["claim_id"], "strategia": strategy, "query": query,
             "inizio_utc": space["utc_now"](), "esito": "avviata", "risultati": []}
    ledger.append(entry)
    save(ledger_path, ledger)  # contata prima di partire
    try:
        entry["risultati"] = space["search_tavily"](query, space["SEARCH_MAX_RESULTS"])
        entry["esito"] = "ok"
    except Exception as error:
        entry["esito"] = f"errore: {type(error).__name__}: {error}"[:300]
    save(ledger_path, ledger)
    print(label, entry["esito"], "| risultati", len(entry["risultati"]))

# Download diretto, una volta per URL: gli stessi testi andranno alle due versioni.
store_path = banco.EVAL / "documenti.json"
store = json.loads(store_path.read_text(encoding="utf-8")) if store_path.is_file() else {}
for entry in ledger:
    for position, result in enumerate(entry["risultati"], 1):
        key = f"{entry['sigla']}.{position}"
        if key in store:
            continue
        record = {"sigla": entry["sigla"], "posizione": position, "url": result["url"], "titolo": result["title"], "snippet": result["snippet"]}
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                record["documento"] = space["fetch_document"](result["url"], result["title"])
        except Exception as error:
            record["errore"] = f"{type(error).__name__}: {error}"[:300]
        store[key] = record
        save(store_path, store)
        doc = record.get("documento")
        print(key, result["url"][:110], "|", f"{len(doc['text'])} caratteri" if doc else record["errore"][:120])
print("chiamate Tavily registrate:", len(ledger))
