"""Cerca nei claim di tutte le sedute indicizzati in Elasticsearch.

    python -m workers.cerca_claim "trasporto pubblico locale"
    python -m workers.cerca_claim --correnti --fonte-candidata si

La frase si cerca con le parole nello stesso ordine; --simili accetta anche le forme con la stessa radice.
Legge soltanto Elasticsearch, attraverso l'alias.
"""
from __future__ import annotations

import argparse
import json
import sys

from workers import es_claim


def describe_hit(number: int, hit: dict) -> str:
    verdict = hit.get("esito_umano") or "nessuno"
    return "\n".join([
        f"{number}. {hit['_id']}",
        f"   corrente: {'sì' if hit['corrente'] else 'no (storico)'} | ricerca: "
        f"{es_claim.search_state_label(hit['stato_ricerca_filtro'])} [{hit['stato_ricerca_filtro']}], stato scritto "
        f"all'origine: {'colonna assente' if hit['stato_ricerca'] is None else hit['stato_ricerca'] or 'vuoto'} | fonte candidata: "
        f"{'sì' if hit['ha_fonte_candidata'] else 'no'} | evidenze {hit['n_evidenze']} (candidate "
        f"{hit['n_evidenze_candidate']}) | tentativi {hit['n_tentativi']}",
        f"   revisione: {hit.get('stato_revisione') or 'non registrata'} | verdetto umano: {verdict} | esito proposto "
        f"(automatico): {hit.get('esito_proposto') or '-'}",
        f"   fonte: {hit.get('riferimento_fonte') or 'riferimento non disponibile'} | {hit.get('percorso_fonte_hdfs') or '-'}",
        f"   «{' '.join(hit['citazione'].split())[:300]}»",
    ])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m workers.cerca_claim", description=__doc__.split("\n")[0])
    parser.add_argument("frase", nargs="?", default="", help="parole da cercare nella citazione, in quest'ordine")
    parser.add_argument("--simili", action="store_true", help="accetta forme con la stessa radice (analisi italiana)")
    parser.add_argument("--seduta", default="", help="seduta_id")
    parser.add_argument("--stato-ricerca", default="", help="un codice: " + "; ".join(
        f"{code} = {label}" for code, label in es_claim.SEARCH_STATE_LABELS.items()))
    parser.add_argument("--fonte-candidata", choices=("si", "no"))
    parser.add_argument("--da-revisionare", choices=("si", "no"), help="si = senza revisione umana")
    parser.add_argument("--stato-revisione", default="", help="valore di stato_revisione, per esempio da_revisionare")
    which = parser.add_mutually_exclusive_group()
    which.add_argument("--correnti", action="store_true")
    which.add_argument("--storici", action="store_true")
    parser.add_argument("--limite", type=int, default=10)
    parser.add_argument("--mostra-query", action="store_true", help="stampa la query JSON (utile in Kibana Dev Tools)")
    parser.add_argument("--es-url", default=es_claim.LOCAL_URL)
    parser.add_argument("--alias", default=es_claim.ALIAS)
    options = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    flag = {"si": True, "no": False, None: None}
    query = es_claim.search_query(
        options.frase, options.simili, options.seduta, options.stato_ricerca, flag[options.fonte_candidata],
        flag[options.da_revisionare], options.stato_revisione,
        True if options.correnti else False if options.storici else None)
    try:
        total, hits = es_claim.search(es_claim.Elasticsearch(options.es_url), options.alias, query,
                                      max(min(options.limite, 1000), 0))
    except es_claim.PublishError as error:
        print(f"ERRORE: {error}", file=sys.stderr)
        return 2
    if options.mostra_query:
        print(f"GET {options.alias}/_search\n" + json.dumps({"query": query}, ensure_ascii=False, indent=2))
    print(f"Trovati {total} claim in {options.alias}; mostrati {len(hits)}.")
    for number, hit in enumerate(hits, start=1):
        print(describe_hit(number, hit))
    return 0


if __name__ == "__main__":
    sys.exit(main())
