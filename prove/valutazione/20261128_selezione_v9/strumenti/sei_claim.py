"""I 19 documenti dei sei claim con la versione in <radice>. Senza rete, LLM spenti.   sei_claim.py <radice> <uscita.json>"""
import csv, hashlib, json, sys
sys.path.insert(0, __file__.rsplit("valuta.py", 1)[0]); sys.stdout.reconfigure(encoding="utf-8"); sys.dont_write_bytecode = True
csv.field_size_limit(10**8)
import contextlib, io, re, urllib.request
from pathlib import Path
HERE = Path(__file__).resolve().parent.parent
REPO = HERE.parents[2]
PREVIOUS = REPO / "prove/valutazione/20261128_selettore_v7"
root, target = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
sys.path.insert(0, str(root))
def blocked(*a, **k):
    raise AssertionError("rete non consentita")
urllib.request.urlopen = blocked
cells = json.loads((root / "fact_checking_senato.ipynb").read_text(encoding="utf-8"))["cells"]
def load(folder):
    space = {"__name__": "__main__"}
    for index in (0, 2, 4, 6, 8, 10):
        source = "".join(cells[index]["source"])
        if index == 0:
            source = re.sub(r"^SESSION_DIRECTORY = .*$", lambda m: f"SESSION_DIRECTORY = Path({folder.as_posix()!r})", source, flags=re.M)
        if index == 2:
            source = source.replace("sys.path.insert(0, str(REPOSITORY_ROOT))", "pass")
        with contextlib.redirect_stdout(io.StringIO()):
            exec(compile(source, f"cella{index}", "exec"), space)
    import workers
    assert Path(workers.__file__).resolve().parent.parent == root
    return space
SESSION = {"A1": "pdf_475", "A2": "pdf_475", "B1": "pdf_476", "B2": "srt_senato_1h", "C1": "pdf_476", "C2": "pdf_476"}
queries = json.loads((PREVIOUS / "query_v7.json").read_text(encoding="utf-8"))
store = json.loads((PREVIOUS / "documenti.json").read_text(encoding="utf-8"))
spaces, results = {}, []
for label, item in queries.items():
    folder = PREVIOUS / "sessioni" / SESSION[label]
    if folder.name not in spaces:
        spaces[folder.name] = load(folder)
    space = spaces[folder.name]
    with open(folder / "fact_checking_senato.csv", encoding="utf-8-sig", newline="") as handle:
        claim = next(r for r in csv.DictReader(handle) if r["claim_id"] == item["claim_id"])
    selector = space["selezione_fonti"]
    fact = space["fact_profile"](claim)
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
target.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
print(root.name, "selettore", selector.SELECTOR_VERSION, "| abbinamenti", len(results), "| accettati", sum(r["accettato"] for r in results))
