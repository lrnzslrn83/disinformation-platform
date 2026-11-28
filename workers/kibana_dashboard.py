"""Dashboard Kibana dei claim del Senato: generazione, installazione e apertura.

    python -m workers.kibana_dashboard            installa o aggiorna e stampa i collegamenti
    python -m workers.kibana_dashboard --apri     e apre la dashboard nel browser
    python -m workers.kibana_dashboard --genera   riscrive kibana/senato_claim.ndjson da questo modulo

Gli oggetti hanno ID fissi: reinstallare li sovrascrive, senza copie. Si importa il file NDJSON del repository
(formato dei saved object di Kibana 9.5), importabile anche da Stack Management > Saved Objects. La dashboard legge
soltanto l'alias Elasticsearch: nuove versioni dell'indice e nuove sedute compaiono da sole.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
import uuid
import webbrowser
from pathlib import Path
from typing import Any

from workers import es_claim

KIBANA_URL = "http://127.0.0.1:5601"  # la porta esposta da docker-compose è solo su 127.0.0.1
EXPORT_FILE = Path(__file__).resolve().parents[1] / "kibana" / "senato_claim.ndjson"
SUPPORTED_VERSION = "9.5"
DATA_VIEW = es_claim.ALIAS  # id della data view uguale al nome dell'alias
PREFIX = "disinfo-senato"
# Versioni di migrazione dei saved object in Kibana 9.5.6, lette da un'esportazione della stessa installazione.
MIGRATION = {"index-pattern": "8.0.0", "lens": "10.1.0", "search": "10.13.0", "dashboard": "10.3.0"}

# I due insiemi: ogni pannello porta il proprio filtro, quindi filtri e ricerche della dashboard possono solo
# restringerlo. Non c'è un modo di mescolare per errore correnti e storici sotto la stessa etichetta.
SETS = {
    "correnti": {"current": True, "title": "CLAIM CORRENTI", "metric": "Claim correnti", "other": "storici",
                 "other_label": "claim storici"},
    "storici": {"current": False, "title": "CLAIM STORICI", "metric": "Claim storici", "other": "correnti",
                "other_label": "claim correnti"},
}
DASHBOARD_ID = {name: f"{PREFIX}-claim-{name}" for name in SETS}


# Campi calcolati da Kibana solo per le etichette: leggono i campi della vista Spark, senza nuove regole. Un valore
# non previsto resta visibile com'è.
RUNTIME_FIELDS = {
    "fonte_candidata_etichetta": "if (doc['ha_fonte_candidata'].size() > 0) { emit(doc['ha_fonte_candidata'].value "
                                 "? 'Con fonte candidata' : 'Senza fonte candidata') }",
    "esito_umano_etichetta": "emit(doc['esito_umano'].size() > 0 ? doc['esito_umano'].value : 'Nessun esito umano')",
    "insieme_etichetta": "if (doc['corrente'].size() > 0) { emit(doc['corrente'].value ? 'Corrente' : 'Storico') }",
}
LABELS = {
    "citazione": "Citazione", "seduta_id": "Seduta o registrazione",
    "evento_tipo": "Tipo evento", "evento_titolo": "Evento", "evento_canale": "Canale",
    "registrazione_avviata_il": "Registrazione avviata il", "cartella_origine": "Cartella di origine",
    "riferimento_fonte": "Pagina PDF o timestamp SRT", "n_evidenze": "Evidenze (tutte)",
    "n_evidenze_candidate": "Di cui candidate", "n_tentativi": "Tentativi", "stato_revisione": "Stato revisione",
    "stato_ricerca_filtro": "Stato ricerca", "stato_ricerca": "Stato ricerca scritto all'origine",
    "fonte_candidata_etichetta": "Fonte candidata",
    "esito_umano_etichetta": "Esito umano", "insieme_etichetta": "Insieme", "claim_id": "ID claim",
    "esito_proposto": "Esito proposto (automatico)", "percorso_fonte_hdfs": "Fonte su HDFS", "parlante": "Parlante",
}
TABLE_COLUMNS = (  # (campo, larghezza in pixel): fisse, così su schermi stretti la citazione resta leggibile
    ("citazione", 480), ("seduta_id", 180), ("evento_titolo", 220), ("riferimento_fonte", 190), ("n_evidenze", 95),
    ("n_evidenze_candidate", 100), ("n_tentativi", 90), ("stato_revisione", 130), ("stato_ricerca_filtro", 150),
    ("esito_umano_etichetta", 150), ("insieme_etichetta", 90),
)
CONTROLS = (  # (campo, titolo, larghezza)
    ("seduta_id", "Seduta o registrazione", "large"), ("stato_ricerca_filtro", "Stato ricerca", "medium"),
    ("fonte_candidata_etichetta", "Fonte candidata", "medium"), ("stato_revisione", "Stato revisione", "medium"),
    ("esito_umano_etichetta", "Esito umano", "medium"),
)
# Campi di Elasticsearch senza i quali la dashboard non può funzionare.
REQUIRED_FIELDS = {
    "seduta_id", "claim_id", "citazione", "corrente", "ha_fonte_candidata", "da_revisionare", "in_coda_di_riesame",
    "stato_ricerca_filtro", "stato_ricerca", "stato_revisione", "esito_umano", "riferimento_fonte", "n_evidenze",
    "n_evidenze_candidate", "n_tentativi", "cartella_origine",
}


def compact(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def saved_object(kind: str, identifier: str, attributes: dict, references: list | None = None) -> dict:
    return {"type": kind, "id": identifier, "attributes": attributes, "references": references or [],
            "coreMigrationVersion": "8.8.0", "typeMigrationVersion": MIGRATION[kind], "managed": False}


def data_view() -> dict:
    return saved_object("index-pattern", DATA_VIEW, {
        "title": es_claim.ALIAS,  # esattamente l'alias, senza asterisco e senza campo temporale
        "name": "Claim del Senato (alias fact-checking)",
        "fieldAttrs": compact({name: {"customLabel": label} for name, label in LABELS.items()}),
        "runtimeFieldMap": compact({name: {"type": "keyword", "script": {"source": source}}
                                    for name, source in RUNTIME_FIELDS.items()}),
        # Solo etichette: il codice di stato_ricerca_filtro lo scrive l'indicizzatore (es_claim.search_state). Un codice
        # non elencato si vede com'è.
        "fieldFormatMap": compact({"stato_ricerca_filtro": {"id": "static_lookup", "params": {
            "lookupEntries": [{"key": code, "value": label} for code, label in es_claim.SEARCH_STATE_LABELS.items()],
            "unknownKeyValue": ""}}}),
        "sourceFilters": "[]", "allowHidden": False,
    })


def set_filter(current: bool, reference: str, key: str = "index") -> dict:
    """Il filtro salvato dell'insieme (corrente = true/false). `reference`: nome del riferimento alla data view."""
    return {
        "$state": {"store": "appState"},
        "meta": {"alias": None, "disabled": False, "negate": False, "type": "phrase", "key": "corrente",
                 "field": "corrente", "params": {"query": current}, key: reference},
        "query": {"match_phrase": {"corrente": current}},
    }


# --- Pannelli Lens ------------------------------------------------------------------------------------

def count_column(label: str, kql: str = "") -> dict:
    """Conteggio dei documenti: un documento per claim, quindi ogni claim conta una volta anche con più fonti."""
    column = {"label": label, "customLabel": True, "dataType": "number", "operationType": "count",
              "isBucketed": False, "scale": "ratio", "sourceField": "___records___", "params": {"emptyAsNull": False}}
    if kql:
        column["filter"] = {"language": "kuery", "query": kql}
    return column


def terms_column(field: str, label: str, order_by: str, size: int) -> dict:
    return {"label": label, "customLabel": True, "dataType": "string", "operationType": "terms", "isBucketed": True,
            "scale": "ordinal", "sourceField": field,
            "params": {"size": size, "orderBy": {"type": "column", "columnId": order_by}, "orderDirection": "desc",
                       "otherBucket": True, "missingBucket": False, "parentFormat": {"id": "terms"}}}


def lens(identifier: str, title: str, kind: str, visualization: dict, columns: dict, current: bool,
         description: str = "") -> dict:
    layer, filter_reference = "layer1", "filter-index-pattern-0"
    return saved_object("lens", identifier, {
        "title": title, "description": description, "visualizationType": kind, "version": 1,
        "state": {
            "visualization": visualization, "query": {"language": "kuery", "query": ""},
            "filters": [set_filter(current, filter_reference)],
            "datasourceStates": {"formBased": {"layers": {layer: {
                "columns": columns, "columnOrder": list(columns), "incompleteColumns": {}, "sampling": 1}}}},
            "internalReferences": [], "adHocDataViews": {},
        },
    }, [{"type": "index-pattern", "id": DATA_VIEW, "name": f"indexpattern-datasource-layer-{layer}"},
        {"type": "index-pattern", "id": DATA_VIEW, "name": filter_reference}])


def metric(set_name: str, key: str, title: str, kql: str, subtitle: str, color: str) -> dict:
    return lens(
        f"{PREFIX}-{set_name}-kpi-{key}", title, "lnsMetric",
        {"layerId": "layer1", "layerType": "data", "metricAccessor": "valore", "subtitle": subtitle, "color": color},
        {"valore": count_column(title, kql)}, SETS[set_name]["current"])


def distribution(set_name: str, key: str, title: str, field: str) -> dict:
    """Una tabella e non un grafico: con valori come 1.173 e 2 le barre piccole sarebbero invisibili e senza numero."""
    columns = {"gruppo": terms_column(field, LABELS[field], "claim", 20), "claim": count_column("Claim")}
    visualization = {"layerId": "layer1", "layerType": "data",
                     "columns": [{"columnId": "gruppo"}, {"columnId": "claim", "width": 130}]}
    return lens(f"{PREFIX}-{set_name}-distribuzione-{key}", title, "lnsDatatable", visualization, columns,
                SETS[set_name]["current"])


def sessions_table(set_name: str) -> dict:
    columns = {
        "seduta": terms_column("seduta_id", "Seduta", "claim", 1000),
        "claim": count_column(SETS[set_name]["metric"]),
        "candidata": count_column("Con fonte candidata", "ha_fonte_candidata: true"),
        "revisione": count_column("Da revisionare", "da_revisionare: true"),
        "coda": count_column("In coda di riesame", "in_coda_di_riesame: true"),
    }
    visualization = {"layerId": "layer1", "layerType": "data",
                     "columns": [{"columnId": name} for name in columns], "paging": {"enabled": True, "size": 10}}
    return lens(f"{PREFIX}-{set_name}-per-seduta", f"Riepilogo per seduta ({SETS[set_name]['title'].lower()})",
                "lnsDatatable", visualization, columns, SETS[set_name]["current"])


def claim_table(set_name: str) -> dict:
    reference = "kibanaSavedObjectMeta.searchSourceJSON.index"
    filter_reference = "kibanaSavedObjectMeta.searchSourceJSON.filter[0].meta.index"
    source = {"query": {"language": "kuery", "query": ""}, "indexRefName": reference,
              "filter": [set_filter(SETS[set_name]["current"], filter_reference, "indexRefName")]}
    columns = [name for name, _ in TABLE_COLUMNS]
    # Dalla 9.5 le impostazioni di una ricerca salvata stanno nelle schede di Discover (una sola, con ID stabile).
    tab = {
        "columns": columns,
        "sort": [["seduta_id", "asc"]], "rowHeight": 5, "headerRowHeight": 2, "rowsPerPage": 25, "sampleSize": 500,
        "grid": {"columns": {name: {"width": width} for name, width in TABLE_COLUMNS if width}},
        "hideChart": True, "isTextBasedQuery": False, "timeRestore": False,
        "kibanaSavedObjectMeta": {"searchSourceJSON": compact(source)},
    }
    identifier = f"{PREFIX}-{set_name}-tabella"
    attributes = {
        "title": f"Claim uno per uno ({SETS[set_name]['title'].lower()})", "description": "",
        "tabs": [{"id": str(uuid.uuid5(uuid.NAMESPACE_URL, identifier)), "label": "Claim", "attributes": tab}],
    }
    return saved_object("search", identifier, attributes, [
        {"type": "index-pattern", "id": DATA_VIEW, "name": reference},
        {"type": "index-pattern", "id": DATA_VIEW, "name": filter_reference}])


# --- Dashboard ------------------------------------------------------------------------------------------

def banner(set_name: str) -> str:
    this = SETS[set_name]
    return "\n".join([
        f"## Stai consultando: **{this['title']}**  ·  [Passa ai {this['other_label']} →]"
        f"(/app/dashboards#/view/{DASHBOARD_ID[this['other']]})",
        "Un claim conta **una volta**, anche con più fonti. **Fonte candidata** = una fonte da leggere, non una prova. "
        "**Stato ricerca** = a che punto è la ricerca automatica; «stato non registrato» indica ricerche fatte quando "
        "lo stato non veniva scritto. **Esito umano** = l'unico verdetto di una persona. "
        "**Da revisionare** = nessuna revisione umana (anche se non ancora cercato); **in coda di riesame** = il "
        "sottoinsieme che il notebook mette in `da_riesaminare.csv`.",
        "Il selettore del tempo di Kibana in alto **non ha effetto**: i dati non hanno un campo temporale. "
        "La barra in alto cerca nella citazione, per esempio `citazione : \"parole da cercare\"`. Per leggere un claim "
        "per intero apri la riga della tabella con l'icona a sinistra. La tabella mostra al massimo 500 righe: "
        "restringi con i filtri.",
    ])


def metrics(set_name: str) -> list[dict]:
    subtitle = f"tra i claim {set_name} selezionati"
    return [
        metric(set_name, "claim", SETS[set_name]["metric"], "", "nella selezione attuale", "#BFDBFF"),
        metric(set_name, "candidata", "Con almeno una fonte candidata", "ha_fonte_candidata: true", subtitle, "#B6E0D3"),
        metric(set_name, "revisionare", "Da revisionare", "da_revisionare: true", subtitle, "#FCD883"),
        metric(set_name, "coda", "In coda di riesame", "in_coda_di_riesame: true", subtitle, "#F6B3B0"),
    ]


def dashboard(set_name: str) -> list[dict]:
    """La dashboard di un insieme, preceduta dagli oggetti che usa."""
    kpi = metrics(set_name)
    charts = [
        distribution(set_name, "ricerca", "Stato della ricerca", "stato_ricerca_filtro"),
        distribution(set_name, "fonte", "Presenza di una fonte candidata", "fonte_candidata_etichetta"),
        distribution(set_name, "esito", "Esito umano", "esito_umano_etichetta"),
    ]
    by_session, table = sessions_table(set_name), claim_table(set_name)
    layout = [(item, 12 * n, 8, 12, 7) for n, item in enumerate(kpi)]
    layout += [(item, 16 * n, 15, 16, 9) for n, item in enumerate(charts)]
    layout += [(by_session, 0, 24, 48, 9), (table, 0, 33, 48, 30)]

    panels = [{"type": "markdown", "panelIndex": "avviso", "gridData": {"i": "avviso", "x": 0, "y": 0, "w": 48, "h": 8},
               "embeddableConfig": {"content": banner(set_name), "settings": {"open_links_in_new_tab": False},
                                    "hidePanelTitles": True, "hide_title": True}}]
    references = []
    for item, x, y, width, height in layout:
        index = item["id"].removeprefix(f"{PREFIX}-{set_name}-")
        # Negli indicatori il nome è già dentro il riquadro: il titolo del pannello lo ripeterebbe.
        config = {"hidePanelTitles": True, "hide_title": True} if index.startswith("kpi-") else {}
        panels.append({"type": item["type"], "panelIndex": index, "panelRefName": f"panel_{index}",
                       "gridData": {"i": index, "x": x, "y": y, "w": width, "h": height}, "embeddableConfig": config})
        references.append({"type": item["type"], "id": item["id"], "name": f"{index}:panel_{index}"})

    pinned = {}
    for order, (field, title, width) in enumerate(CONTROLS):
        # ID stabile del controllo: rigenerare il file non crea controlli diversi.
        control = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{PREFIX}/{set_name}/{field}"))
        pinned[control] = {
            "order": order, "type": "options_list_control", "width": width, "grow": False,
            "config": {"dataViewRefName": f"{control}:optionsListDataView", "field_name": field, "title": title,
                       "selected_options": [], "exclude": False, "exists_selected": False, "single_select": False,
                       "search_technique": "wildcard", "sort": {"by": "_key", "direction": "asc"},
                       "ignore_validations": False, "run_past_timeout": False, "use_global_filters": True,
                       "values_source": "field"},
        }
        references.append({"type": "index-pattern", "id": DATA_VIEW, "name": f"{control}:optionsListDataView"})

    page = saved_object("dashboard", DASHBOARD_ID[set_name], {
        "title": f"Senato · Fact-checking · {SETS[set_name]['title']}",
        "description": f"Claim del Senato, insieme: {set_name}. Legge l'alias {es_claim.ALIAS}.",
        "panelsJSON": compact(panels), "pinned_panels": {"panels": pinned},
        "optionsJSON": compact({"useMargins": True, "syncColors": False, "syncCursor": True, "syncTooltips": False,
                                "hidePanelTitles": False, "hidePanelBorders": False, "autoApplyFilters": True}),
        "timeRestore": False,
        "kibanaSavedObjectMeta": {"searchSourceJSON": compact(
            {"query": {"language": "kuery", "query": ""}, "filter": []})},
    }, references)
    return [*kpi, *charts, by_session, table, page]


def objects() -> list[dict]:
    return [data_view(), *dashboard("correnti"), *dashboard("storici")]


def ndjson(items: list[dict]) -> str:
    return "".join(compact(item) + "\n" for item in items)


# --- Kibana ---------------------------------------------------------------------------------------------

class KibanaError(RuntimeError):
    pass


def call(url: str, method: str = "GET", body: bytes | None = None, content_type: str = "application/json") -> Any:
    request = urllib.request.Request(url, data=body, method=method,
                                     headers={"kbn-xsrf": "disinfo", "Content-Type": content_type})
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            return json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as error:
        raise KibanaError(f"Kibana {method} {url}: HTTP {error.code} "
                          f"{error.read().decode('utf-8', errors='replace')[:600]}") from error


def wait_for_kibana(base: str, seconds: int) -> None:
    """Dopo l'avvio del container Kibana impiega anche un minuto o due."""
    deadline = time.monotonic() + seconds
    while True:
        try:
            if call(f"{base}/api/status")["status"]["overall"]["level"] == "available":
                return
        except (KibanaError, urllib.error.URLError, OSError, KeyError, ValueError):
            pass
        if time.monotonic() > deadline:
            raise KibanaError(f"Kibana non è disponibile su {base} dopo {seconds} secondi. Avviarlo con: "
                              "docker compose up -d elasticsearch kibana")
        time.sleep(5)


def check_alias(es: Any) -> int:
    """L'alias deve esistere e avere i campi usati dalla dashboard. Restituisce il numero di claim."""
    if not es_claim.current_index(es, es_claim.ALIAS):
        raise KibanaError(f"L'alias {es_claim.ALIAS} non esiste: eseguire prima python -m workers.indicizza_es")
    fields = es.request("GET", f"/{es_claim.ALIAS}/_field_caps?fields=*")["fields"]
    missing = REQUIRED_FIELDS - set(fields)
    if missing:
        raise KibanaError(f"Nell'indice mancano i campi {sorted(missing)}: eseguire python -m workers.indicizza_es")
    return es.request("GET", f"/{es_claim.ALIAS}/_count")["count"]


def import_file(base: str, path: Path) -> dict:
    boundary = "disinfo" + uuid.uuid4().hex
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{path.name}\"\r\n"
            "Content-Type: application/ndjson\r\n\r\n").encode() + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    return call(f"{base}/api/saved_objects/_import?overwrite=true", "POST", body,
                f"multipart/form-data; boundary={boundary}")


def installed(base: str) -> dict[str, list[str]]:
    """Per tipo, gli ID degli oggetti di questo flusso presenti in Kibana (per accorgersi di eventuali copie)."""
    titles = {item["attributes"]["title"] for item in objects()}
    found: dict[str, list[str]] = {}
    for kind in MIGRATION:
        page = call(f"{base}/api/saved_objects/_find?type={kind}&per_page=1000")
        found[kind] = sorted(item["id"] for item in page["saved_objects"]
                             if item["id"].startswith(PREFIX) or item["attributes"].get("title") in titles)
    return found


def install(base: str = KIBANA_URL, path: Path = EXPORT_FILE, es: Any = None, wait: int = 240) -> dict[str, Any]:
    wait_for_kibana(base, wait)
    claims = check_alias(es or es_claim.Elasticsearch())
    items = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    answer = import_file(base, path)
    if not answer.get("success") or answer.get("successCount") != len(items):
        raise KibanaError("Importazione non riuscita: " + json.dumps(answer.get("errors", answer))[:900])
    expected: dict[str, list[str]] = {kind: sorted(i["id"] for i in items if i["type"] == kind) for kind in MIGRATION}
    found = installed(base)
    if found != expected:
        raise KibanaError(f"Oggetti presenti diversi da quelli del file (copie o residui?): {found}")
    return {"oggetti": len(items), "per_tipo": {kind: len(ids) for kind, ids in found.items()}, "claim": claims}


def dashboard_url(base: str, set_name: str = "correnti") -> str:
    return f"{base}/app/dashboards#/view/{DASHBOARD_ID[set_name]}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m workers.kibana_dashboard", description=__doc__.split("\n")[0])
    parser.add_argument("--genera", action="store_true", help="riscrive il file NDJSON dal codice, senza installare")
    parser.add_argument("--apri", action="store_true", help="apre la dashboard dei claim correnti nel browser")
    parser.add_argument("--kibana-url", default=KIBANA_URL)
    parser.add_argument("--attesa", type=int, default=240, help="secondi di attesa per l'avvio di Kibana")
    options = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    if options.genera:
        EXPORT_FILE.parent.mkdir(exist_ok=True)
        EXPORT_FILE.write_text(ndjson(objects()), encoding="utf-8", newline="\n")
        print(f"Scritto {EXPORT_FILE} ({len(objects())} oggetti)")
        return 0
    try:
        result = install(options.kibana_url, wait=options.attesa)
        version = call(f"{options.kibana_url}/api/saved_objects/_find?type=config&per_page=10")["saved_objects"]
    except (KibanaError, es_claim.PublishError, OSError) as error:
        print(f"ERRORE: {error}", file=sys.stderr)
        return 2
    versions = [item["id"] for item in version]
    if versions and not any(v.startswith(SUPPORTED_VERSION) for v in versions):
        print(f"AVVISO: oggetti preparati per Kibana {SUPPORTED_VERSION}; versione rilevata: {', '.join(versions)}")
    print(f"Installati o aggiornati {result['oggetti']} oggetti, senza copie: {result['per_tipo']}")
    print(f"Claim nell'alias {es_claim.ALIAS}: {result['claim']}")
    print(f"Dashboard claim correnti: {dashboard_url(options.kibana_url)}")
    print(f"Dashboard claim storici:  {dashboard_url(options.kibana_url, 'storici')}")
    if options.apri:
        webbrowser.open(dashboard_url(options.kibana_url))
    return 0


if __name__ == "__main__":
    sys.exit(main())
