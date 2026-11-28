"""Gli stessi testi salvati a una versione congelata. Senza rete, LLM spenti.   valuta.py v6|v7"""
import csv, hashlib, json, sys
sys.path.insert(0, __file__.rsplit("valuta.py", 1)[0]); sys.stdout.reconfigure(encoding="utf-8"); sys.dont_write_bytecode = True
csv.field_size_limit(10**8)
import banco
version = sys.argv[1]
SESSION = {"A1": "pdf_475", "A2": "pdf_475", "B1": "pdf_476", "B2": "srt_senato_1h", "C1": "pdf_476", "C2": "pdf_476"}
queries = json.loads((banco.EVAL / "query_v7.json").read_text(encoding="utf-8"))
store = json.loads((banco.EVAL / "documenti.json").read_text(encoding="utf-8"))
spaces, results, frames = {}, [], {}
for label, item in queries.items():
    folder = banco.EVAL / "sessioni" / SESSION[label]
    if folder.name not in spaces:
        spaces[folder.name] = banco.load(version, folder)
    space = spaces[folder.name]
    with open(folder / "fact_checking_senato.csv", encoding="utf-8-sig", newline="") as handle:
        claim = next(r for r in csv.DictReader(handle) if r["claim_id"] == item["claim_id"])
    selector = space["selezione_fonti"]
    fact = space["fact_profile"](claim)
    if version == "v7":
        from workers import fatto_cercato
        frame = fatto_cercato.build_frame(fact)
        frames[label] = {**frame, "righe": fatto_cercato.describe(frame, fact.get("parlante", ""))}
    for key, record in store.items():
        if record["sigla"] != label or "documento" not in record:
            continue
        document = {**record["documento"], "url": record["url"]}
        assert not selector.unreadable_reason(document["text"])
        a = selector.assess(document, fact)
        relation = space["classify_evidence"](claim, a["brano"], record["url"], space["session_source_urls"](), a, document) if a["accettato"] else ""
        results.append({"chiave": key, "sigla": label, "url": record["url"], "posizione": record["posizione"],
                        "testo_sha": hashlib.sha256(document["text"].encode()).hexdigest(), "relazione": relation,
                        "tipo": a["tipo_verifica"], **{k: a[k] for k in ("accettato", "categoria", "motivo", "brano", "frase_pertinente",
                        "elementi_trovati", "elementi_mancanti", "elementi_incompatibili", "copertura", "parte_coperta", "parte_non_coperta", "inizio", "fine")}})
(banco.EVAL / f"esiti_{version}.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
if frames:
    (banco.EVAL / "regole_v7.json").write_text(json.dumps(frames, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
print(version, "selettore", selector.SELECTOR_VERSION, "| abbinamenti", len(results), "| accettati", sum(r["accettato"] for r in results))
