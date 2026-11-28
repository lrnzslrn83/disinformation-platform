"""Indice Elasticsearch dei claim: mapping, documenti, pubblicazione sicura con alias e ricerche.

Solo libreria standard: lo usano il job Spark (nel container) e i comandi sul computer. Chi cerca usa soltanto
l'alias. Ogni pubblicazione carica un indice nuovo, lo controlla e poi sposta l'alias con un'unica operazione
atomica: finché non succede, resta interrogabile l'ultima versione completa.
"""
from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any, Callable, Iterable

ALIAS = "disinfo-senato-claim"
OWNER = "workers.es_claim"
# La porta esposta da docker-compose è solo su 127.0.0.1: con "localhost" Windows prova prima ::1 e ogni richiesta
# aspetta circa 2 secondi.
LOCAL_URL = "http://127.0.0.1:9200"
BATCH_SIZE = 500
PAGE_SIZE = 1000

# Colonne di vista_claim (vedi spark_elabora_sedute.claim_view) -> tipo in Elasticsearch.
KEYWORD = {"type": "keyword"}
BOOLEAN = {"type": "boolean"}
INTEGER = {"type": "integer"}
# Riferimenti lunghi: restano nel documento e sono filtrabili, senza il limite dei termini di un keyword.
LONG_REFERENCE = {"type": "keyword", "ignore_above": 8000}
VIEW_FIELDS: dict[str, dict[str, Any]] = {
    "seduta_id": KEYWORD, "claim_id": KEYWORD,
    # citazione: ricerca con radici italiane; citazione.esatta: le parole come sono, per cercare una frase.
    "citazione": {"type": "text", "analyzer": "italian",
                  "fields": {"esatta": {"type": "text", "analyzer": "parole_italiane"}}},
    "corrente": BOOLEAN,
    "fonte_claim": KEYWORD, "riferimento_fonte": LONG_REFERENCE, "pagine": LONG_REFERENCE,
    "sottotitolo_ids": LONG_REFERENCE, "timestamp_inizio": KEYWORD, "timestamp_fine": KEYWORD, "parlante": KEYWORD,
    "file_origine": LONG_REFERENCE,
    # Dalla scheda della registrazione; null per le sedute da PDF e per le registrazioni senza scheda.
    "evento_tipo": KEYWORD, "evento_titolo": LONG_REFERENCE, "evento_canale": KEYWORD,
    "registrazione_avviata_il": KEYWORD,
    "percorso_fonte_hdfs": LONG_REFERENCE,
    "ricerca_conclusa": BOOLEAN, "stato_ricerca": KEYWORD, "esito_proposto": KEYWORD, "metodo_esito": KEYWORD,
    "stato_revisione": KEYWORD, "revisione_umana_presente": BOOLEAN, "esito_umano": KEYWORD,
    "note_revisore": {"type": "text", "analyzer": "italian"}, "motivo_riesame": KEYWORD,
    "n_evidenze": INTEGER, "n_evidenze_candidate": INTEGER, "n_evidenze_solo_attribuzione": INTEGER,
    "n_evidenze_ritirate": INTEGER, "n_evidenze_altre_relazioni": INTEGER, "ha_fonte_candidata": BOOLEAN,
    "n_tentativi": INTEGER, "cartella_origine": KEYWORD, "versione_raw": KEYWORD,
}
# Aggiunti dall'indicizzazione per filtri e aggregazioni: derivano soltanto dai valori qui sopra.
DERIVED_FIELDS = {
    "da_revisionare": BOOLEAN,  # non revisione_umana_presente
    "in_coda_di_riesame": BOOLEAN,  # motivo_riesame non vuoto
    "stato_ricerca_filtro": KEYWORD,  # vedi search_state(); stato_ricerca resta com'è, per la tracciabilità
    "pagine_numeri": INTEGER,
    "sottotitoli": KEYWORD,
}

SETTINGS = {
    "number_of_shards": 1,
    "number_of_replicas": 0,  # un solo nodo
    "analysis": {
        "filter": {"elisione_italiana": {"type": "elision", "articles_case": True, "articles": (
            "c l all dall dell nell sull coll pell gl agl dagl degl negl sugl un m t s v d quest quell").split()}},
        "analyzer": {"parole_italiane": {"type": "custom", "tokenizer": "standard",
                                         "filter": ["elisione_italiana", "lowercase"]}},
    },
}


def mappings() -> dict[str, Any]:
    # strict: un campo non previsto è un errore, non un tipo indovinato da Elasticsearch.
    return {"dynamic": "strict", "properties": {**VIEW_FIELDS, **DERIVED_FIELDS}}


def definition_hash() -> str:
    return hashlib.sha256(json.dumps([SETTINGS, mappings()], sort_keys=True).encode()).hexdigest()[:16]


class PublishError(RuntimeError):
    """La pubblicazione non può procedere; l'alias resta dov'era."""


# --- Stato della ricerca ------------------------------------------------------------------------------
# L'unica regola per stato_ricerca_filtro. La usano i documenti, il controllo del job Spark, cerca_claim e (per le
# sole etichette) la dashboard Kibana: nessuno di loro la ricalcola per conto proprio.

NEVER_STARTED = "non_iniziata"
CONCLUDED_UNRECORDED = "conclusa_stato_non_registrato"
ATTEMPTED_UNRECORDED = "tentativi_stato_non_registrato"
UNDETERMINED = "non_determinabile"
# Codice -> etichetta. Gli stati che il notebook scrive restano il codice; uno non elencato si mostra com'è.
SEARCH_STATE_LABELS = {
    "completata": "Completata", "da_completare": "Da completare", "accesso_impedito": "Accesso impedito",
    "errore_provider": "Errore del provider", "documenti_non_recuperati": "Documenti non recuperati",
    "elenco_incompleto": "Elenco incompleto", "non_eseguibile": "Ricerca non eseguibile",
    "errore_llm": "Errore del servizio LLM",
    CONCLUDED_UNRECORDED: "Conclusa (stato non registrato)",
    ATTEMPTED_UNRECORDED: "Con tentativi (stato non registrato)",
    NEVER_STARTED: "Mai iniziata",
    UNDETERMINED: "Non determinabile (dati insufficienti)",
}
# I campi di vista_claim che la regola legge.
SEARCH_STATE_INPUTS = ("stato_ricerca", "ricerca_conclusa", "n_tentativi", "n_evidenze", "metodo_esito",
                       "esito_proposto")


def search_state(row: dict[str, Any]) -> str:
    """Lo stato della ricerca di un claim, dai campi di vista_claim.

    Uno stato scritto resta com'è. Se è vuoto o la colonna manca, nell'ordine: ricerca conclusa; poi tentativi
    salvati; altrimenti "mai iniziata", ma solo se i dati bastano a dirlo. Non bastano quando il formato non ha la
    colonna stato_ricerca (nella vista una ricerca "non conclusa" non si distingue da un dato non registrato),
    quando mancano i valori, o quando restano tracce di un lavoro senza alcun tentativo: evidenze, un metodo di
    esito o un esito proposto diverso da da_verificare.
    """
    written = row["stato_ricerca"]
    if written is not None and written.strip():
        return written
    if row["ricerca_conclusa"] is True:
        return CONCLUDED_UNRECORDED
    attempts = row["n_tentativi"]
    if attempts is not None and attempts > 0:
        return ATTEMPTED_UNRECORDED
    traces = bool(row["n_evidenze"]) or bool(row["metodo_esito"]) or row["esito_proposto"] not in (None, "", "da_verificare")
    if written is None or row["ricerca_conclusa"] is None or attempts is None or row["n_evidenze"] is None or traces:
        return UNDETERMINED
    return NEVER_STARTED


def search_state_label(code: str) -> str:
    return SEARCH_STATE_LABELS.get(code, code)


# --- Documenti ----------------------------------------------------------------------------------------

def document_id(seduta_id: str, claim_id: str) -> str:
    """Stabile e senza ambiguità: seduta_id non può contenere ':'. Oltre i 512 byte di Elasticsearch, un'impronta."""
    value = f"{seduta_id}:{claim_id}"
    return value if len(value.encode("utf-8")) <= 512 else "sha256:" + hashlib.sha256(value.encode()).hexdigest()


def _list(value: str | None, kind: type) -> list | None:
    try:
        parsed = json.loads(value) if value else None
        return [kind(item) for item in parsed] if isinstance(parsed, list) else None
    except (ValueError, TypeError):
        return None  # il valore originale resta comunque nel documento


def build_document(row: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Una riga di vista_claim -> (_id, documento). I valori della vista restano come sono."""
    unknown, missing = set(row) - set(VIEW_FIELDS), set(VIEW_FIELDS) - set(row)
    if unknown or missing:
        raise PublishError(f"vista_claim non corrisponde al mapping (colonne nuove: {sorted(unknown)}; "
                           f"mancanti: {sorted(missing)}): aggiornare VIEW_FIELDS in workers/es_claim.py")
    if not row["seduta_id"] or not row["claim_id"] or ":" in row["seduta_id"]:
        raise PublishError(f"seduta_id o claim_id non utilizzabili: {row['seduta_id']!r}, {row['claim_id']!r}")
    document = {name: row[name] for name in VIEW_FIELDS}
    document.update(
        da_revisionare=not row["revisione_umana_presente"],
        in_coda_di_riesame=bool(row["motivo_riesame"]),
        stato_ricerca_filtro=search_state(row),
        pagine_numeri=_list(row["pagine"], int),
        sottotitoli=_list(row["sottotitolo_ids"], str),
    )
    return document_id(row["seduta_id"], row["claim_id"]), document


def build_documents(rows: Iterable[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    documents: dict[str, dict[str, Any]] = {}
    for row in rows:
        identifier, document = build_document(row)
        if identifier in documents:
            raise PublishError(f"vista_claim ha due righe per {identifier}")
        documents[identifier] = document
    return documents


def content_fingerprint(documents: dict[str, dict[str, Any]]) -> str:
    digest = hashlib.sha256()
    for identifier in sorted(documents):
        line = json.dumps([identifier, documents[identifier]], sort_keys=True, ensure_ascii=False)
        digest.update(line.encode("utf-8", errors="surrogatepass") + b"\n")
    return digest.hexdigest()


# --- Elasticsearch ------------------------------------------------------------------------------------

class Elasticsearch:
    """Le poche chiamate REST che servono."""

    def __init__(self, url: str = LOCAL_URL, timeout: int = 60) -> None:
        self.url, self.timeout = url.rstrip("/"), timeout

    def request(self, method: str, path: str, body: Any = None, missing_ok: bool = False) -> Any:
        """`body`: un oggetto JSON, oppure bytes già in formato NDJSON (per _bulk)."""
        ndjson = isinstance(body, bytes)
        data = body if ndjson else None if body is None else json.dumps(body).encode("utf-8")
        request = urllib.request.Request(self.url + path, data=data, method=method, headers={
            "Content-Type": "application/x-ndjson" if ndjson else "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return json.loads(response.read() or b"{}")
        except urllib.error.HTTPError as error:
            if missing_ok and error.code == 404:
                return None
            detail = error.read().decode("utf-8", errors="replace")[:600]
            raise PublishError(f"Elasticsearch {method} {path}: HTTP {error.code} {detail}") from error
        except (urllib.error.URLError, OSError, ValueError) as error:
            raise PublishError(f"Elasticsearch non raggiungibile ({self.url}): {error}") from error


def physical_prefix(alias: str) -> str:
    """I nomi degli indici non cominciano come l'alias: anche cercando 'alias*' non si leggono vecchie versioni."""
    return "disinfo-versione-" + alias.removeprefix("disinfo-") + "-"


def current_index(es: Any, alias: str) -> str:
    """L'indice dietro l'alias ('' se l'alias non esiste ancora)."""
    found = es.request("GET", f"/_alias/{alias}", missing_ok=True)
    if found is None:
        if es.request("GET", f"/{alias}", missing_ok=True) is not None:
            raise PublishError(f"Esiste un indice chiamato {alias}, non un alias di questo flusso: non lo tocco.")
        return ""
    if len(found) != 1:
        raise PublishError(f"L'alias {alias} punta a più indici ({sorted(found)}): va sistemato a mano.")
    return next(iter(found))


def index_meta(es: Any, index: str) -> dict[str, Any]:
    mapping = es.request("GET", f"/{index}/_mapping")
    return mapping[index]["mappings"].get("_meta") or {}


def read_documents(es: Any, index: str) -> dict[str, dict[str, Any]]:
    """Tutti i documenti dell'indice, su un'istantanea coerente (point in time)."""
    point = es.request("POST", f"/{index}/_pit?keep_alive=2m")["id"]
    documents: dict[str, dict[str, Any]] = {}
    after = None
    try:
        while True:
            query = {"size": PAGE_SIZE, "pit": {"id": point, "keep_alive": "2m"}, "sort": ["_shard_doc"],
                     "track_total_hits": False, **({"search_after": after} if after else {})}
            hits = es.request("POST", "/_search", query)["hits"]["hits"]
            if not hits:
                return documents
            documents.update({hit["_id"]: hit["_source"] for hit in hits})
            after = hits[-1]["sort"]
    finally:
        es.request("DELETE", "/_pit", {"id": point}, missing_ok=True)


def load_index(es: Any, index: str, documents: dict[str, dict[str, Any]]) -> None:
    identifiers = sorted(documents)
    for start in range(0, len(identifiers), BATCH_SIZE):
        lines = []
        for identifier in identifiers[start : start + BATCH_SIZE]:
            lines.append(json.dumps({"create": {"_id": identifier}}))
            lines.append(json.dumps(documents[identifier], ensure_ascii=False))
        answer = es.request("POST", f"/{index}/_bulk", ("\n".join(lines) + "\n").encode("utf-8"))
        if answer.get("errors"):
            failed = [item["create"] for item in answer["items"] if item["create"].get("error")]
            raise PublishError(f"{len(failed)} documenti rifiutati, per esempio {failed[0]['_id']}: "
                               f"{json.dumps(failed[0]['error'])[:400]}")
    es.request("POST", f"/{index}/_refresh")


def changes(old: dict[str, dict[str, Any]], new: dict[str, dict[str, Any]]) -> dict[str, list[str]]:
    shared = old.keys() & new.keys()
    return {
        "aggiunti": sorted(new.keys() - old.keys()),
        "rimossi": sorted(old.keys() - new.keys()),
        "modificati": sorted(i for i in shared if old[i] != new[i]),
        "diventati_storici": sorted(i for i in shared if old[i].get("corrente") and not new[i].get("corrente")),
        "tornati_correnti": sorted(i for i in shared if not old[i].get("corrente") and new[i].get("corrente")),
    }


def managed_indices(es: Any, alias: str) -> dict[str, dict[str, Any]]:
    """Gli indici creati da questo flusso per l'alias, con i loro metadati. Gli altri non vengono toccati."""
    found = es.request("GET", f"/{physical_prefix(alias)}*/_mapping?expand_wildcards=all", missing_ok=True) or {}
    metas = {index: value["mappings"].get("_meta") or {} for index, value in found.items()}
    return {index: meta for index, meta in metas.items() if meta.get("gestito_da") == OWNER and meta.get("alias") == alias}


def cleanup(es: Any, alias: str, keep: Iterable[str]) -> list[str]:
    keep = {name for name in keep if name}
    removed = sorted(set(managed_indices(es, alias)) - keep)
    for index in removed:
        es.request("DELETE", f"/{index}", missing_ok=True)
    return removed


def publish(
    es: Any, alias: str, documents: dict[str, dict[str, Any]], check: Callable[[str], list[str]],
    rebuild: bool = False, allow_removals: bool = False, details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Rende `documents` la versione dietro l'alias. `check(indice)` confronta l'indice con la fonte e restituisce
    le differenze: se ce ne sono, l'alias non si sposta e l'indice nuovo viene tolto.
    """
    if not documents:
        raise PublishError("Nessun documento da pubblicare: l'indice corrente resta com'è.")
    wanted = content_fingerprint(documents)
    current = current_index(es, alias)
    old = read_documents(es, current) if current else {}
    difference = changes(old, documents)
    summary = {name: len(value) for name, value in difference.items()}
    result = {"alias": alias, "documenti": len(documents), "impronta": wanted, "differenze": summary,
              "esempi": {name: value[:10] for name, value in difference.items() if value}}
    unchanged = (current and not rebuild and content_fingerprint(old) == wanted
                 and index_meta(es, current).get("definizione") == definition_hash())
    if unchanged:
        problems = check(current)
        if problems:
            raise PublishError("L'indice corrente non supera il controllo: " + "; ".join(problems[:8]))
        leftovers = sorted(name for name, meta in managed_indices(es, alias).items()
                           if name != current and not meta.get("completo"))
        for name in leftovers:  # caricamenti interrotti: mai stati dietro l'alias
            es.request("DELETE", f"/{name}", missing_ok=True)
        return {**result, "stato": "invariato", "indice": current, "indici_rimossi": leftovers}
    if difference["rimossi"] and not allow_removals:
        sessions = sorted({identifier.split(":", 1)[0] for identifier in difference["rimossi"]})
        raise PublishError(
            f"{len(difference['rimossi'])} documenti dell'indice corrente non sono più nei Parquet (sedute: "
            f"{', '.join(sessions)}; per esempio {', '.join(difference['rimossi'][:5])}). L'alias non è stato spostato. "
            "Se la rimozione è voluta usare --consenti-rimozioni."
        )

    meta = {"gestito_da": OWNER, "alias": alias, "definizione": definition_hash(), "impronta": wanted,
            "documenti": len(documents), "precedente": current, "completo": False,
            "creato_il_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), **(details or {})}
    index = physical_prefix(alias) + datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S%f")
    es.request("PUT", f"/{index}", {"settings": SETTINGS, "mappings": {**mappings(), "_meta": meta}})
    switched = False
    try:
        load_index(es, index, documents)
        es.request("GET", f"/_cluster/health/{index}?wait_for_status=green&timeout=30s")
        if content_fingerprint(read_documents(es, index)) != wanted:
            raise PublishError("I documenti riletti dall'indice nuovo non coincidono con quelli preparati.")
        problems = check(index)
        if problems:
            raise PublishError("L'indice nuovo non supera il controllo: " + "; ".join(problems[:8]))
        es.request("PUT", f"/{index}/_mapping", {"_meta": {**meta, "completo": True}})
        if current_index(es, alias) != current:
            raise PublishError("L'alias è cambiato durante il caricamento: ripetere il comando.")
        actions = [{"remove": {"index": current, "alias": alias}}] if current else []
        es.request("POST", "/_aliases", {"actions": [*actions, {"add": {"index": index, "alias": alias}}]})
        switched = True
    finally:
        if not switched:
            try:
                # Se la risposta allo spostamento si è persa, l'alias può già puntare qui: in quel caso non si tocca.
                if current_index(es, alias) != index:
                    es.request("DELETE", f"/{index}", missing_ok=True)
            except PublishError:
                pass  # Elasticsearch irraggiungibile: l'indice incompleto verrà tolto alla prossima pubblicazione
    # Resta la versione precedente (per tornare indietro a mano); le più vecchie e quelle incomplete si tolgono.
    removed = cleanup(es, alias, [index, current])
    state = "creato" if not current else "ricostruito" if rebuild and content_fingerprint(old) == wanted else "aggiornato"
    return {**result, "stato": state, "indice": index, "precedente": current, "indici_rimossi": removed}


# --- Controlli e ricerche -------------------------------------------------------------------------------

# Le condizioni della query del batch, scritte sui campi originali della vista.
CURRENT = {"term": {"corrente": True}}
GROUPS: dict[str, dict[str, Any]] = {
    "claim_totali": {"match_all": {}},
    "claim_storici": {"term": {"corrente": False}},
    "claim_correnti": CURRENT,
    "correnti_con_fonte_candidata": {"bool": {"filter": [CURRENT, {"term": {"ha_fonte_candidata": True}}]}},
    "correnti_da_revisionare": {"bool": {"filter": [CURRENT, {"term": {"revisione_umana_presente": False}}]}},
    "correnti_in_coda_di_riesame": {"bool": {"filter": [CURRENT, {"exists": {"field": "motivo_riesame"}}],
                                             "must_not": [{"term": {"motivo_riesame": ""}}]}},
}


def counts_by_session(es: Any, index: str) -> tuple[dict[str, dict[str, int]], dict[str, int]]:
    """(conteggi per seduta, conteggi totali) con le aggregazioni di Elasticsearch."""
    filters = {name: {"filter": query} for name, query in GROUPS.items()}
    per_session: dict[str, dict[str, int]] = {}
    after = None
    while True:
        composite = {"size": PAGE_SIZE, "sources": [{"seduta": {"terms": {"field": "seduta_id"}}}],
                     **({"after": after} if after else {})}
        answer = es.request("POST", f"/{index}/_search",
                            {"size": 0, "aggs": {"sedute": {"composite": composite, "aggs": filters}}})
        page = answer["aggregations"]["sedute"]
        for bucket in page["buckets"]:
            per_session[bucket["key"]["seduta"]] = {name: bucket[name]["doc_count"] for name in GROUPS}
        after = page.get("after_key")
        if not page["buckets"] or after is None:
            break
    answer = es.request("POST", f"/{index}/_search", {"size": 0, "track_total_hits": True, "aggs": filters})
    total = {name: answer["aggregations"][name]["doc_count"] for name in GROUPS}
    if total["claim_totali"] != answer["hits"]["total"]["value"]:
        raise PublishError("Il totale dei documenti non coincide con l'aggregazione.")
    return per_session, total


def search_query(
    phrase: str = "", similar: bool = False, session: str = "", search_state: str = "", candidate: bool | None = None,
    to_review: bool | None = None, review_state: str = "", current: bool | None = None,
) -> dict[str, Any]:
    """La query di ricerca: la frase nella citazione (parole in ordine) più i filtri richiesti."""
    filters = [
        {"term": {name: value}} for name, value in (
            ("seduta_id", session or None), ("stato_ricerca_filtro", search_state or None),
            ("ha_fonte_candidata", candidate), ("da_revisionare", to_review),
            ("stato_revisione", review_state or None), ("corrente", current))
        if value is not None
    ]
    must = [{"match_phrase": {("citazione" if similar else "citazione.esatta"): phrase}}] if phrase else []
    return {"bool": {"must": must, "filter": filters}}


def search(es: Any, alias: str, query: dict[str, Any], size: int = 10) -> tuple[int, list[dict[str, Any]]]:
    body = {
        "query": query, "size": size, "track_total_hits": True,
        # Con una frase l'ordine è per pertinenza; a parità, e senza frase, per seduta e claim.
        "sort": ["_score", {"seduta_id": "asc"}, {"claim_id": "asc"}],
    }
    answer = es.request("POST", f"/{alias}/_search", body)
    return answer["hits"]["total"]["value"], [{"_id": h["_id"], **h["_source"]} for h in answer["hits"]["hits"]]


def matching_ids(es: Any, index: str, query: dict[str, Any]) -> set[str]:
    """Tutti gli _id che soddisfano la query."""
    found: set[str] = set()
    after = None
    while True:
        body = {"query": query, "size": PAGE_SIZE, "_source": False,
                "sort": [{"seduta_id": "asc"}, {"claim_id": "asc"}], **({"search_after": after} if after else {})}
        hits = es.request("POST", f"/{index}/_search", body)["hits"]["hits"]
        if not hits:
            return found
        found.update(hit["_id"] for hit in hits)
        after = hits[-1]["sort"]
