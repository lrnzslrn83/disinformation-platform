"""Valuta abbinamenti claim-documento salvati con una versione del codice (notebook + workers). Senza rete.

    banco.py <radice del codice> <insieme: campione | cache> <uscita.json>
"""
import contextlib
import csv
import hashlib
import io
import json
import re
import sys
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.dont_write_bytecode = True
csv.field_size_limit(10**8)
REPO = Path(__file__).resolve().parents[4]
code_root, which, output = Path(sys.argv[1]).resolve(), sys.argv[2], Path(sys.argv[3])
sys.path.insert(0, str(code_root))


def blocked(*args, **kwargs):
    raise AssertionError("rete non consentita")


urllib.request.urlopen = blocked
sha = lambda text: hashlib.sha256(text.encode()).hexdigest()
notebook_path = (code_root / "fact_checking_senato.ipynb" if (code_root / "fact_checking_senato.ipynb").is_file()
                 else code_root / "notebooks" / "fact_checking_senato.ipynb")


def notebook(directory):
    cells = json.loads(notebook_path.read_text(encoding="utf-8"))["cells"]
    space = {"__name__": "__main__"}
    for index in (0, 2, 4, 6, 8, 10):
        source = "".join(cells[index]["source"])
        if index == 0:
            source, count = re.subn(r"^SESSION_DIRECTORY = .*$", lambda m: f"SESSION_DIRECTORY = Path({str(directory)!r})", source, flags=re.M)
            assert count == 1
        if index == 2:  # il codice dei worker è quello della radice indicata, non quello del repository
            source = source.replace("sys.path.insert(0, str(REPOSITORY_ROOT))", "pass")
        with contextlib.redirect_stdout(io.StringIO()):
            exec(compile(source, f"cella{index}", "exec"), space)
    import workers
    assert Path(workers.__file__).resolve().parent.parent == code_root, workers.__file__
    return space


def table(directory, name):
    path = directory / name
    return list(csv.DictReader(open(path, encoding="utf-8-sig", newline=""))) if path.is_file() else []


def pairs():
    """(cartella, claim_id, url, documento). campione: i 15 letti nella prova; cache: gli altri già salvati."""
    evaluation = REPO / "prove/valutazione/20261128_qualita"
    if which == "campione":
        for folder in sorted((evaluation / "copie").iterdir()):
            seen = set()
            for attempt in table(folder, "tentativi_senato.csv"):
                if attempt["started_at_utc"] < "2026-11-28T19:2":  # solo le ricerche della prova
                    continue
                for entry in json.loads(attempt["risultati"] or "[]"):
                    if entry["stato"] in ("scartato", "raccolto") and (attempt["claim_id"], entry["url"]) not in seen:
                        seen.add((attempt["claim_id"], entry["url"]))
                        record = json.loads((evaluation / "documenti_letti" / (sha(entry["url"])[:20] + ".json")).read_text(encoding="utf-8"))
                        yield folder, attempt["claim_id"], entry["url"], record["documento"]
        return
    used = set()
    for result in pairs_of_sample():
        used.add(result)
    done = set()
    for name in ("2026-11-11_seduta_475_verifica", "2026-11-17_seduta_476"):
        folder = REPO / "prove/archivio/senato" / name
        legacy_path = folder / "documenti_cache.json"
        legacy = json.loads(legacy_path.read_text(encoding="utf-8")) if legacy_path.is_file() else {}
        for attempt in table(folder, "tentativi_senato.csv"):
            entries = json.loads(attempt.get("risultati") or "[]") or [{"url": u} for u in json.loads(attempt.get("result_urls") or "[]")]
            for entry in entries:
                key = (attempt["claim_id"], entry.get("url"))
                if not key[1] or key in done or key in used:
                    continue
                path = folder / "documenti_cache" / f"{sha(key[1])}.json"
                document = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else legacy.get(sha(key[1]))
                if not document or document.get("url") != key[1] or not str(document.get("text") or "").strip():
                    continue
                done.add(key)
                yield folder, key[0], key[1], document


def pairs_of_sample():
    evaluation = REPO / "prove/valutazione/20261128_qualita"
    rows = csv.DictReader(open(evaluation / "giudizi.csv", encoding="utf-8-sig", newline=""))
    return [(row["claim_id"], row["url"]) for row in rows]


spaces, claims, results = {}, {}, []
for folder, claim_id, url, document in pairs():
    if folder not in spaces:
        spaces[folder] = notebook(folder)
        space = spaces[folder]
        saved = table(folder, "fact_checking_senato.csv")
        claims[folder] = {c["claim_id"]: c for c in saved}
    space = spaces[folder]
    claim = claims[folder].get(claim_id)
    if not claim:
        continue
    if space["selezione_fonti"].unreadable_reason(str(document.get("text") or "")):
        continue
    fact = space["fact_profile"](claim)
    assessment = space["selezione_fonti"].assess({**document, "url": url}, fact)
    relation = ""
    if assessment["accettato"]:
        relation = space["classify_evidence"](claim, assessment["brano"], url, space["session_source_urls"](), assessment, document)
    results.append({
        "cartella": folder.name, "claim_id": claim_id, "url": url, "titolo": str(document.get("title") or "")[:200],
        "citazione": claim.get("citazione", ""), "nucleo": fact["nucleo"], "contesto": fact["contesto"],
        "parlante": claim.get("oratore") or claim.get("parlante") or "", "tipo": "decisione" if fact["decisione"] else
        "evento" if fact["evento"] else "affermazione", "versione": space["selezione_fonti"].SELECTOR_VERSION,
        "relazione": relation, **{k: assessment[k] for k in (
            "accettato", "categoria", "motivo", "brano", "elementi_trovati", "elementi_mancanti",
            "elementi_incompatibili", "copertura", "parte_coperta", "parte_non_coperta", "inizio", "fine")},
    })
output.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"{which}: abbinamenti valutati {len(results)} | accettati {sum(r['accettato'] for r in results)} | selettore {results[0]['versione']}")
