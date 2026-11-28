"""Ripresa della ricerca per gli elenchi: stato di ogni voce e prossima azione.

Per ogni voce restano distinti tre piani: le query che l'hanno inclusa, i risultati di quelle query davvero letti
e ciò che le fonti raccolte documentano. "Cercata" descrive solo il tentativo. La coda di azioni è l'unico criterio
di ripresa: prima i risultati già pagati e non ancora letti, poi una prima ricerca per ogni voce, infine le
formulazioni alternative per le voci senza fonti utili.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Iterable, Sequence

from workers import affermazioni, selezione_fonti

READ = {"scartato", "raccolto"}  # documenti davvero letti
NEVER_OPENED = {"restituito", "oltre_limite"}
FAILED = {"errore_recupero", "apertura_in_corso"}  # "in corso" resta solo se l'esecuzione si è interrotta
ALTERNATIVE_PREFIX = "alternativa_voce_"
# Riprovare non cambia la risposta: pagina illeggibile o di blocco, accesso negato, documento che non c'è.
PERMANENT_FAILURE = re.compile(
    r"documento illeggibile|pagina di blocco|schermata di accesso|piè di pagina|x-amzn-waf-action|verifica del browser|"
    r"\bHTTP (?:401|403|404|410|451)\b",
    re.I,
)


@dataclass(frozen=True)
class Limits:
    documents: int  # documenti letti per ricerca
    openings: int  # aperture complessive per ricerca, fallite e ripetute comprese
    per_url: int  # aperture dello stesso URL, solo per errori che possono essere temporanei


# --- Aperture ---------------------------------------------------------------------------------------

def openings(entry: dict[str, Any]) -> int:
    """Quante volte l'URL è stato aperto. I registri precedenti non hanno il contatore: si deduce dallo stato."""
    if entry.get("aperture") not in (None, ""):
        return int(entry["aperture"])
    return 1 if entry.get("stato") in READ | FAILED else 0


def retryable(entry: dict[str, Any], limits: Limits) -> bool:
    return (entry.get("stato") in FAILED and not entry.get("non_riaprire") and not PERMANENT_FAILURE.search(str(entry.get("motivo", "")))
            and openings(entry) < limits.per_url)


def openable(log: Sequence[dict[str, Any]], limits: Limits) -> list[int]:
    """Posizioni del registro che si possono ancora aprire: prima gli URL mai aperti, poi gli errori temporanei."""
    if sum(entry.get("stato") in READ for entry in log) >= limits.documents:
        return []
    if sum(openings(entry) for entry in log) >= limits.openings:
        return []
    never = [i for i, entry in enumerate(log) if entry.get("stato") in NEVER_OPENED]
    return never + [i for i, entry in enumerate(log) if retryable(entry, limits)]


def why_not_opened(log: Sequence[dict[str, Any]], limits: Limits) -> str:
    read = sum(entry.get("stato") in READ for entry in log)
    used = sum(openings(entry) for entry in log)
    if read >= limits.documents:
        return f"già letti {read} documenti su un massimo di {limits.documents} per ricerca"
    if used >= limits.openings:
        return f"raggiunto il limite di {limits.openings} aperture per ricerca"
    return "non ancora aperto"


def known_urls(searches: Iterable[dict[str, Any]], attempt_id: str, limits: Limits) -> dict[str, dict[str, str]]:
    """Gli URL già risolti in un'altra ricerca dello stesso claim: letti, oppure da non aprire più.

    Un documento già letto non occupa di nuovo un posto; una pagina di blocco non si ritenta perché un'altra
    ricerca la restituisce. Il limite di aperture dello stesso URL vale per tutto il claim.
    """
    known: dict[str, dict[str, str]] = {}
    used: dict[str, int] = {}
    for row in searches:
        if row.get("attempt_id") == attempt_id:
            continue
        for entry in _json_list(row.get("risultati")):
            url, state = entry.get("url", ""), entry.get("stato")
            used[url] = used.get(url, 0) + openings(entry)
            if state in READ:
                known[url] = {"letto_in": str(row.get("attempt_id", ""))}
            elif state in FAILED and "letto_in" not in known.get(url, {}):
                if entry.get("non_riaprire") or PERMANENT_FAILURE.search(str(entry.get("motivo", ""))) \
                        or used[url] >= limits.per_url:
                    known[url] = {"motivo": str(entry.get("motivo", ""))[:200]}
    return known


# --- Fonti per voce ---------------------------------------------------------------------------------

def _json_list(value: Any) -> list[Any]:
    try:
        parsed = json.loads(value or "[]")
    except (TypeError, json.JSONDecodeError):
        return []
    return parsed if isinstance(parsed, list) else []


def sources_for(entry: dict[str, Any], evidence: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Le fonti collegate alla voce e ciò che il loro brano documenta. L'identità non viene mai data per accertata."""
    sources = []
    for row in evidence:
        linked = _json_list(row.get("voci_elenco"))
        if row.get("relazione") == "ritirata" or entry["numero"] not in linked:
            continue
        found = selezione_fonti.entry_support(entry, str(row.get("brano_pertinente", "")))
        event = [item.split(":", 1)[1].strip() for item in _json_list(row.get("elementi_trovati"))
                 if str(item).startswith("evento:")]
        ambiguous = len(linked) > 1 and not found["nome"]
        sources.append({
            "url": row.get("url", ""), "relazione": row.get("relazione", ""), "copertura": row.get("copertura", ""),
            "documentati": {"nome": found["nome"], "eta": found["cifre"], "luogo": found["luoghi"],
                            "evento": event[0] if event else ""},
            "ambigua_tra_voci": ambiguous,
            # Un brano compatibile con più voci, senza nome, non è un riscontro per nessuna in particolare.
            "utile": row.get("relazione") == "candidata" and not ambiguous,
        })
    return sources


def alternative_query(entry: dict[str, Any], topic: str, limit: int) -> str:
    """Una sola voce, con l'accaduto in testa: una formulazione diversa da provare, non una migliore dimostrata."""
    if not topic:
        return ""
    return affermazioni.cut_words(f"{topic}: {affermazioni.entry_query_text(entry)}", limit)


# --- Coda delle azioni ------------------------------------------------------------------------------

def plan(
    entries: list[dict[str, Any]], topic: str, searches: Sequence[dict[str, Any]], evidence: Sequence[dict[str, Any]],
    limits: Limits, max_searches: int, query_limit: int, skip_reopen: Iterable[str] = (),
) -> list[dict[str, Any]]:
    """La coda, nell'ordine in cui va eseguita. `searches` sono le ricerche a cui il provider ha risposto.

    Le alternative in fondo sono una previsione: valgono per le voci che resteranno senza fonti utili.
    """
    lacking = {e["numero"] for e in entries if not any(s["utile"] for s in sources_for(e, evidence))}
    skip = set(skip_reopen)
    queue: list[dict[str, Any]] = []
    for row in searches:
        log = _json_list(row.get("risultati"))
        positions = openable(log, limits)
        wanted = [e["numero"] for e in entries
                  if e["numero"] in lacking and affermazioni.names_in_query(e, row.get("query", ""))]
        if wanted and positions and row.get("attempt_id") not in skip:
            queue.append({
                "tipo": "apri_salvati", "attempt_id": row["attempt_id"], "strategia": row.get("strategia", ""),
                "voci": wanted, "url": [log[i]["url"] for i in positions], "chiamate": 0,
            })
    slots = max(max_searches - len(searches), 0)
    executed = [str(row.get("query", "")) for row in searches]
    groups, _ = affermazioni.plan_list_queries(entries, topic, executed, slots, query_limit)
    for numbers, query in groups:
        queue.append({"tipo": "prima_ricerca", "strategia": "elenco_voci_" + "_".join(map(str, numbers)),
                      "query": query, "voci": numbers, "chiamate": 1})
    tried = {str(row.get("strategia", "")) for row in searches}
    free = slots - len(groups)
    for entry in entries:
        if free <= 0:
            break
        strategy = f"{ALTERNATIVE_PREFIX}{entry['numero']}"
        query = alternative_query(entry, topic, query_limit)
        # Solo dopo una prima occasione: la voce è in una ricerca eseguita o in una di quelle in coda prima di questa.
        first = any(affermazioni.names_in_query(entry, q) for q in executed + [g[1] for g in groups])
        if entry["numero"] in lacking and first and query and strategy not in tried and query not in executed:
            queue.append({"tipo": "ricerca_alternativa", "strategia": strategy, "query": query,
                          "voci": [entry["numero"]], "chiamate": 1})
            free -= 1
    return queue


def describe(action: dict[str, Any]) -> str:
    voices = ", ".join(map(str, action["voci"]))
    if action["tipo"] == "apri_salvati":
        return (f"aprire senza chiamate al provider i risultati già restituiti da {action['strategia']} "
                f"({len(action['url'])} URL ancora apribili; voci {voices})")
    if action["tipo"] == "prima_ricerca":
        return f"prima ricerca {action['strategia']} (1 chiamata; voci {voices})"
    return f"formulazione alternativa da verificare per la voce {voices} (1 chiamata)"


# --- Stato di ogni voce -----------------------------------------------------------------------------

def coverage(
    entries: list[dict[str, Any]], topic: str, attempts: Sequence[dict[str, Any]], searches: Sequence[dict[str, Any]],
    evidence: Sequence[dict[str, Any]], limits: Limits, max_searches: int, query_limit: int,
) -> list[dict[str, Any]]:
    """`attempts`: tutte le ricerche tentate per il claim; `searches`: quelle a cui il provider ha risposto."""
    queue = plan(entries, topic, searches, evidence, limits, max_searches, query_limit)
    answered = {row.get("attempt_id") for row in searches}
    result = []
    for entry in entries:
        own = [row for row in attempts if affermazioni.names_in_query(entry, row.get("query", ""))]
        queries, read, unreadable, unopened = [], [], [], []
        for row in own:
            queries.append({
                "attempt_id": row.get("attempt_id", ""), "strategia": row.get("strategia", ""),
                "tipo": "alternativa" if str(row.get("strategia", "")).startswith(ALTERNATIVE_PREFIX) else "prima",
                "esito": row.get("outcome", ""), "query": row.get("query", ""),
            })
            log = _json_list(row.get("risultati"))
            for item in log:
                state = item.get("stato")
                if (state in READ or item.get("gia_letto_in")) and item["url"] not in read:
                    read.append(item["url"])
                elif state in FAILED:
                    unreadable.append({"url": item["url"], "motivo": str(item.get("motivo", ""))[:200],
                                       "aperture": openings(item), "riprovabile": retryable(item, limits)})
                elif state in NEVER_OPENED:
                    unopened.append({"url": item["url"], "perche": why_not_opened(log, limits)})
        sources = sources_for(entry, evidence)
        useful = [s for s in sources if s["utile"]]
        candidates = [s["url"] for s in sources if s["relazione"] == "candidata"]
        done = [row for row in own if row.get("attempt_id") in answered]
        mine = [action for action in queue if entry["numero"] in action["voci"]]
        waiting_first = any(action["tipo"] == "prima_ricerca" for action in mine)
        if candidates:
            state = "con_fonte_candidata"
        elif any(row.get("outcome") not in {"documenti_non_recuperati", "documenti_da_recuperare"} for row in done):
            state = "cercata"
        elif done:
            state = "cercata_documenti_non_letti"
        else:
            state = "da_cercare" if waiting_first else "fuori_limite"
        if not candidates:
            identity = ""
        elif any(s["documentati"]["nome"] for s in sources if s["relazione"] == "candidata"):
            identity = "nome presente nella fonte: da verificare"
        else:
            identity = "da accertare"
        if useful:
            support, next_step, reason = "fonte da leggere", "nessuna ricerca: leggere la fonte raccolta", ""
        else:
            support = "nessuno"
            next_step = describe(mine[0]) if mine else "nessuna azione disponibile"
            # I posti rimasti sotto il limite possono essere già assegnati alle voci che precedono in coda.
            ahead = [n for action in queue if action["chiamate"] for n in action["voci"]]
            if done and not mine and ahead and len(searches) < max_searches:
                assigned = ", ".join(map(str, ahead))
                next_step = f"nessuna ricerca assegnata ora: i posti rimasti vanno prima alle voci {assigned}"
            reason = _missing_reason(
                done, read, unreadable, unopened, sources, topic, max_searches, searches, mine, ahead)
        result.append({
            "voce": entry["numero"], "nome": entry["nome"], "testo": affermazioni.entry_query_text(entry),
            "stato": state,
            # 1. le query che l'hanno inclusa
            "in_ricerca_eseguita": bool(done), "ricerche": [row.get("attempt_id", "") for row in done], "query": queries,
            # 2. i risultati di quelle query (condivisi tra le voci della stessa query)
            "documenti_letti": read, "url_non_leggibili": unreadable, "url_non_aperti": unopened,
            # 3. ciò che le fonti documentano
            "fonti": sources, "fonti_candidate": candidates, "riscontro": support, "identita": identity,
            "motivo_senza_riscontro": reason, "prossima_azione": next_step,
        })
    return result


def _missing_reason(done, read, unreadable, unopened, sources, topic, max_searches, searches, mine, ahead) -> str:
    if not done:
        return "non ancora cercata" if mine else f"non entra nel limite di {max_searches} ricerche per claim"
    parts = [f"{len(done)} ricerche con questa voce",
             f"{len(read)} documenti letti, nessuno con un brano utile per la voce" if read else "nessun documento letto"]
    if unreadable:
        parts.append(f"{len(unreadable)} URL non leggibili")
    if unopened:
        parts.append(f"{len(unopened)} URL non aperti ({unopened[0]['perche']})")
    if any(s["ambigua_tra_voci"] for s in sources):
        parts.append("c'è un brano compatibile con più voci, che non permette di scegliere")
    if any(s["relazione"] == "solo_attribuzione" for s in sources):
        parts.append("una fonte riporta soltanto la dichiarazione")
    if not mine:
        tried = any(str(row.get("strategia", "")).startswith(ALTERNATIVE_PREFIX) for row in done)
        if tried:
            parts.append("formulazione alternativa già eseguita")
        elif len(searches) >= max_searches:
            parts.append(f"nessuna alternativa: raggiunto il limite di {max_searches} ricerche per claim")
        elif ahead:
            parts.append(f"nessuna alternativa assegnata ora: le ricerche rimaste sotto il limite di {max_searches} "
                         "sono previste per altre voci")
        elif not topic:
            parts.append("nessuna alternativa: il testo non dice l'accaduto")
        else:
            parts.append("nessuna formulazione diversa disponibile")
    return "; ".join(parts)
