"""Controlli validi per qualsiasi seduta: leggono i suoi file e scrivono i report nella sua cartella controllo/.

Non modificano claim, evidenze o tentativi e non usano la rete. I report si chiamano controllo_*.csv,
così non sostituiscono la documentazione scritta a mano per una singola verifica.
"""
from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from workers import resoconto_senato, selezione_fonti

FAILED_OUTCOMES = {"errore_provider", "documenti_non_recuperati", "documenti_da_recuperare", "servizio_non_disponibile"}


def _read(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _write(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def check_quotes(session: Path, cue_texts: dict[str, str] | None = None) -> dict[str, int]:
    """Cerca i frammenti di ogni citazione, in ordine, nelle pagine o nei sottotitoli indicati."""
    page_lines: dict[int, list[str]] = {}
    pdf = session / "resoconto_ufficiale.pdf"
    report: list[dict[str, Any]] = []
    for claim in _read(session / "fact_checking_senato.csv"):
        current = str(claim.get("presente_nell_ultima_estrazione") or "true").lower() != "false"
        if claim.get("pagina"):
            if not page_lines and pdf.is_file():
                page_lines = dict(resoconto_senato.read_report(pdf)[0])
            reference = claim.get("pagine") or f"[{claim['pagina']}]"
            found = resoconto_senato.fragments_in_order(
                page_lines, json.loads(reference), resoconto_senato.quote_fragments(claim)
            ) if page_lines else None
            kind = "pdf"
        else:
            reference = claim.get("sottotitolo_ids") or "[]"
            kind = "srt"
            found = None
            if cue_texts:
                text = resoconto_senato.compact(" ".join(cue_texts.get(i, "") for i in json.loads(reference)))
                found = resoconto_senato.compact(claim.get("citazione", "")) in text
        report.append(
            {
                "claim_id": claim["claim_id"], "estrazione": "corrente" if current else "precedente", "fonte": kind,
                "riferimento": reference,
                "esito": "non_verificabile" if found is None else "ritrovata" if found else "non_ritrovata",
                "citazione": claim.get("citazione", ""),
            }
        )
    _write(session / "controllo" / "controllo_citazioni.csv", report,
           ["claim_id", "estrazione", "fonte", "riferimento", "esito", "citazione"])
    return dict(Counter(f"{row['estrazione']}:{row['esito']}" for row in report))


def classify_attempts(session: Path) -> dict[str, int]:
    """Spiega le righe con stessa chiave (claim, strategia, query, provider) senza eliminarle."""
    rows = _read(session / "tentativi_senato.csv")
    groups: dict[tuple[str, ...], list[tuple[str, int, dict[str, str]]]] = defaultdict(list)
    for position, row in enumerate(rows):
        key = tuple(row.get(name, "") for name in ("claim_id", "strategia", "query", "provider"))
        groups[key].append((row.get("started_at_utc", ""), position, row))
    report: list[dict[str, Any]] = []
    for group in groups.values():
        group.sort(key=lambda item: item[:2])
        for (_, _, previous), (_, _, current) in zip(group, group[1:]):
            if previous == current:
                category = "copia_identica"
            elif previous.get("outcome") in FAILED_OUTCOMES:
                failed = current.get("outcome") in FAILED_OUTCOMES
                category = "dopo_errore_ancora_fallito" if failed else "dopo_errore_riuscito"
            else:
                category = "ripetuta_dopo_successo"
            report.append(
                {
                    "categoria": category,
                    **{name: current.get(name, "") for name in ("claim_id", "attempt_id", "strategia", "provider", "query")},
                    "esito_precedente": previous.get("outcome", ""), "esito_riga": current.get("outcome", ""),
                }
            )
    _write(session / "controllo" / "controllo_tentativi.csv", report,
           ["categoria", "claim_id", "attempt_id", "strategia", "provider", "query", "esito_precedente", "esito_riga"])
    return dict(Counter(row["categoria"] for row in report))


def _cached_documents(session: Path) -> dict[str, dict[str, Any]]:
    documents: dict[str, dict[str, Any]] = {}
    legacy = session / "documenti_cache.json"
    if legacy.is_file():
        try:
            content = json.loads(legacy.read_text(encoding="utf-8-sig"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            content = {}
        documents.update({d["url"]: d for d in content.values() if isinstance(d, dict) and d.get("url")})
    for path in sorted((session / "documenti_cache").glob("*.json")):
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        if document.get("url") and path.stem == hashlib.sha256(document["url"].encode("utf-8")).hexdigest():
            documents[document["url"]] = document
    return documents


def check_passages(session: Path) -> dict[str, int]:
    """Il passaggio di ogni evidenza si ritrova nel testo del documento salvato?"""
    evidence = _read(session / "evidenze_senato.csv")
    documents = _cached_documents(session) if evidence else {}
    compacted: dict[str, str] = {}
    report: list[dict[str, str]] = []
    for row in evidence:
        document = documents.get(row.get("url", ""))
        if document is None:
            status = "documento_non_in_cache"
        elif not str(document.get("text") or "").strip():
            status = "in_cache_senza_testo"
        elif row.get("fine_nel_testo"):
            # Evidenze con posizioni: il brano deve ricomporsi esattamente da quel tratto del documento.
            exact = selezione_fonti.passage_at(document, int(row["inizio_nel_testo"]), int(row["fine_nel_testo"]))
            status = "ritrovato_alle_posizioni" if exact == row.get("brano_pertinente") else "posizioni_non_corrispondenti"
        else:
            text = compacted.setdefault(row["url"], resoconto_senato.compact(document["text"]))
            passage = resoconto_senato.compact(row.get("brano_pertinente", ""))
            # Finestre di 40 caratteri: il ritaglio può unire righe non adiacenti.
            windows = [passage[i : i + 40] for i in range(0, max(len(passage) - 39, 1), 40)]
            share = sum(window in text for window in windows) / len(windows)
            status = "ritrovato" if share >= 0.8 else "ritrovato_in_parte" if share > 0.2 else "non_ritrovato"
        report.append({"evidence_id": row["evidence_id"], "claim_id": row["claim_id"], "url": row.get("url", ""),
                       "controllo_passaggio": status})
    _write(session / "controllo" / "controllo_passaggi.csv", report,
           ["evidence_id", "claim_id", "url", "controllo_passaggio"])
    return dict(Counter(row["controllo_passaggio"] for row in report))


SOURCE_FIELDS = [
    "stato", "categoria", "frase_principale", "posizione", "url", "titolo", "motivo", "relazione", "copertura",
    "confronto", "parte_non_coperta", "pagine", "riferimento", "brano", "elementi_mancanti", "elementi_incompatibili",
    "strategia", "query", "provider", "versione_selettore", "claim_id", "attempt_id",
]


def list_sources(session: Path) -> dict[str, int]:
    """Una riga per ogni URL restituito: che fine ha fatto, perché, e il brano esaminato o salvato."""
    claims = {row["claim_id"]: row for row in _read(session / "fact_checking_senato.csv")}
    evidence = {(row["claim_id"], row.get("url", "")): row for row in _read(session / "evidenze_senato.csv")}
    report: list[dict[str, Any]] = []
    for attempt in _read(session / "tentativi_senato.csv"):
        try:
            entries = json.loads(attempt.get("risultati") or "[]")
        except json.JSONDecodeError:
            continue
        claim = claims.get(attempt["claim_id"], {})
        for entry in entries:
            saved = evidence.get((attempt["claim_id"], entry.get("url", ""))) if entry.get("stato") == "raccolto" else None
            saved = saved or {}
            report.append({
                **{key: attempt.get(key, "") for key in ("strategia", "query", "provider", "claim_id", "attempt_id",
                                                         "versione_selettore")},
                **{key: entry.get(key, "") for key in ("stato", "categoria", "posizione", "url", "titolo", "motivo",
                                                       "relazione", "copertura")},
                "frase_principale": claim.get("frase_nucleo") or claim.get("citazione", ""),
                "confronto": saved.get("confronto", ""),
                "parte_non_coperta": saved.get("parte_non_coperta", ""),
                "pagine": saved.get("pagina_documento") or "-".join(map(str, entry.get("pagine") or [])),
                "riferimento": saved.get("riferimento_preciso", ""),
                "brano": saved.get("brano_pertinente") or entry.get("brano_esaminato", ""),
                "elementi_mancanti": " | ".join(entry.get("elementi_mancanti") or []),
                "elementi_incompatibili": " | ".join(entry.get("elementi_incompatibili") or []),
            })
    _write(session / "controllo" / "controllo_fonti.csv", report, SOURCE_FIELDS)
    return dict(Counter(row["stato"] or "registrato_senza_stato" for row in report))


def run_controls(session: Path, cue_texts: dict[str, str] | None = None) -> dict[str, dict[str, int]]:
    session = Path(session)
    return {
        "citazioni": check_quotes(session, cue_texts),
        "tentativi_ripetuti": classify_attempts(session),
        "passaggi_delle_evidenze": check_passages(session),
        "url_restituiti_per_stato": list_sources(session),
    }
