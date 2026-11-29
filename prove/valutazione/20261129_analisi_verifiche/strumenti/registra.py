"""Scrive nei CSV le candidature lette e il motivo di apertura, con le funzioni del notebook. Nessuna ricerca.

    registra.py <cartella della seduta> [--prova]
Ripetibile: la seconda esecuzione non cambia nulla. I claim con revisione umana non si toccano. La decisione del
selettore resta nel registro dei tentativi; se una riga cambia, la scelta precedente va in storico_selezioni.
"""
import contextlib
import importlib.util
import io
import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent.parent
REPO = HERE.parents[2]
session = Path(sys.argv[1]).resolve()
dry = "--prova" in sys.argv
sys.path.insert(0, str(REPO))


def module(name):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


reading, classes = module("candidature"), module("classificazione")
cells = json.loads((REPO / "notebooks/fact_checking_senato.ipynb").read_text(encoding="utf-8"))["cells"]
space = {"__name__": "__main__"}
for index in (0, 2, 4, 6, 8, 10):
    source = "".join(cells[index]["source"])
    if index == 0:
        source = re.sub(r"^SESSION_DIRECTORY = .*$", lambda m: f"SESSION_DIRECTORY = Path({session.as_posix()!r})",
                        source, flags=re.M)
    with contextlib.redirect_stdout(io.StringIO()):
        exec(compile(source, f"cella{index}", "exec"), space)
claims, evidence, attempts = space["load_state"](session)
before = json.dumps([claims, evidence], ensure_ascii=False, sort_keys=True)
by_id = {c["claim_id"]: c for c in claims}
assert set(by_id) == {c["claim_id"] for c in classes.CLAIMS} == set(reading.MOTIVI) and len(by_id) == 16
reviewed = {c["claim_id"] for c in claims if space["is_reviewed"](c) or c.get("esito_umano")}
selector = space["selezione_fonti"]
flat = lambda value: " ".join(str(value).split())
kept_urls = set()

for claim_id, sources in reading.CANDIDATURE.items():
    claim = by_id[claim_id]
    own = [a for a in attempts if a["claim_id"] == claim_id]
    if claim_id in reviewed:
        print("revisionato da una persona, non toccato:", claim_id)
        continue
    for part, passage, documented, opened in sources:
        found = {}
        for attempt in own:
            for entry in json.loads(attempt["risultati"] or "[]"):
                if part in entry["url"] and entry["stato"] in ("scartato", "raccolto"):
                    found.setdefault(entry["url"], []).append((attempt, entry))
        assert found, (claim_id, part, "non è fra i documenti letti di questo claim")
        url = sorted(found, key=len)[0]
        document = space["saved_document"](url)
        assert document, (url, "documento non salvato")
        text = flat(document["text"])
        pieces = [flat(piece) for piece in passage.split(" […] ")]
        missing = [piece for piece in pieces if piece not in text]
        assert not missing, (url, "brano non presente parola per parola", missing[0][:90])
        start = text.index(pieces[0])
        chosen_attempt, entry = found[url][0]
        decision = "accettato" if entry["stato"] == "raccolto" else f"scartato ({entry.get('motivo', '')[:170]})"
        old = next((r for r in evidence if r["claim_id"] == claim_id and r["url"] == url), None)
        row = {
            "schema_version": space["SCHEMA_VERSION"], "seduta_id": claim["seduta_id"], "claim_id": claim_id,
            "evidence_id": old["evidence_id"] if old else space["make_evidence_id"](claim_id, url),
            "attempt_ids": space["stable_list"](a["attempt_id"] for a, _ in found[url]),
            "url": url, "titolo": str(document.get("title") or entry.get("titolo", "")),
            "ente": space["agency_for"](url), "fonte_ufficiale": str(space["is_official_domain"](url)).lower(),
            "tipo_documento": "PDF" if "pdf" in str(document.get("content_type", "")).lower() else "HTML",
            "riferimento_preciso": f"carattere {start} del testo acquisito (spazi normalizzati)",
            "brano_pertinente": passage, "relazione": "candidata", "score_rilevanza": "",
            "note_validazione": "Candidata dalla lettura dell'agente, non è una revisione umana né un verdetto. "
                                f"Selettore v{selector.SELECTOR_VERSION}: {decision}.",
            "content_hash": str(document.get("content_hash") or ""),
            "recuperato_il_utc": str(document.get("fetched_at_utc") or ""),
            "versione_selettore": selector.SELECTOR_VERSION, "frase_pertinente": pieces[0], "pagina_documento": "",
            "inizio_nel_testo": str(start), "fine_nel_testo": str(start + len(pieces[0])), "contesto_documento": "",
            "copertura": "parziale", "parte_coperta": documented, "parte_non_coperta": opened,
            "elementi_trovati": json.dumps([documented], ensure_ascii=False),
            "elementi_mancanti": json.dumps([opened], ensure_ascii=False),
            "confronto": "lettura dell'agente", "idonea_arresto": "no", "voci_elenco": "",
        }
        kept_urls.add((claim_id, url))
        if old is None:
            evidence.append(row)
        else:
            row["storico_selezioni"] = old.get("storico_selezioni", "")
            if any(old.get(k, "") != row.get(k, "") for k in ("brano_pertinente", "relazione", "copertura", "parte_coperta")):
                space["keep_previous_selection"](old, row)
            evidence[evidence.index(old)] = row

# Candidature del selettore che la lettura non conferma: ritirate, con la scelta precedente nello storico.
for index, old in enumerate(evidence):
    if old["relazione"] != "ritirata" and (old["claim_id"], old["url"]) not in kept_urls and old["claim_id"] not in reviewed:
        new = {**old, "relazione": "ritirata", "idonea_arresto": "no",
               "note_validazione": "Ritirata dopo la lettura dell'agente: nessun brano documenta una parte del claim."}
        space["keep_previous_selection"](old, new)
        evidence[index] = new
        print("ritirata:", old["claim_id"][-6:], old["url"][:100])

kinds = {c["claim_id"]: c for c in classes.CLAIMS}
for claim in claims:
    claim_id = claim["claim_id"]
    if claim_id in reviewed:
        continue
    claim["verificabilita"] = kinds[claim_id]["verificabilita"]
    claim["motivo_apertura"] = reading.MOTIVI[claim_id]
    own = [a for a in attempts if a["claim_id"] == claim_id]
    if not own:
        assert claim["verificabilita"] == "non_verificabile", claim_id
        continue
    rows = [r for r in evidence if r["claim_id"] == claim_id]
    state = space["claim_outcome"](claim, rows, own, [a["outcome"] for a in own], None, False, False)
    state.pop("tetto_raggiunto", None)
    candidates = sum(r["relazione"] == "candidata" for r in rows)
    if state["ricerca_completata"] == "true":
        state["motivazione_esito"] = (
            f"Ricerca mirata conclusa ({len(own)} ricerche). Fonti candidate dopo la lettura dell'agente: {candidates}. "
            "Nessun verdetto: serve la revisione umana. " + reading.MOTIVI[claim_id])
    changed = any(claim.get(k, "") != str(v) for k, v in state.items())
    claim.update(state)
    if changed:
        claim["aggiornato_il_utc"] = space["utc_now"]()

check = space["check_consistency"](claims, evidence, attempts)
print("coerenza: problemi strutturali", check["strutturali"], "| errori", check["errori"])
assert not check["strutturali"] and not check["errori"]
changed = json.dumps([claims, evidence], ensure_ascii=False, sort_keys=True) != before
print("modifiche:", changed, "| evidenze", len(evidence), "| candidate",
      sum(r["relazione"] == "candidata" for r in evidence), "| ritirate", sum(r["relazione"] == "ritirata" for r in evidence))
if changed and not dry:
    print("copia dei CSV:", space["backup_outputs"](session).name)
    space["save_state"](session, claims, evidence, attempts)
for claim in sorted(claims, key=lambda c: c["timestamp_inizio"]):
    rows = [r for r in evidence if r["claim_id"] == claim["claim_id"] and r["relazione"] == "candidata"]
    print(f"{claim['claim_id'][-6:]} {claim.get('verificabilita', ''):16} tentativi {sum(a['claim_id'] == claim['claim_id'] for a in attempts)} "
          f"candidate {len(rows)} | stato_ricerca '{claim.get('stato_ricerca', '')}' esito_proposto '{claim.get('esito_proposto', '')}' "
          f"esito_umano '{claim.get('esito_umano', '')}'")
