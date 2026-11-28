"""Parquet su HDFS -> Elasticsearch: batch, poi pubblicazione dei claim dietro un alias stabile.

    python -m workers.indicizza_es

Prima esegue il batch (workers/elabora_hdfs.py): se non è superato, Elasticsearch non viene toccato. Poi invia al
cluster workers/spark_indicizza_sedute.py. Non fa ricerche sul web e non usa LLM.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from workers import archivio_hdfs as archive
from workers import elabora_hdfs, es_claim

JOB = Path(__file__).with_name("spark_indicizza_sedute.py")
MARKER = "@@INDICIZZAZIONE_SEDUTE@@"
SPARK_ES_URL = "http://elasticsearch:9200"  # nome del servizio nella rete di docker-compose
OUTCOMES = {"creato", "aggiornato", "ricostruito", "invariato", "solo_controllo"}
COLUMNS = (("claim_totali", "documenti"), ("claim_storici", "storici"), ("claim_correnti", "correnti"),
           ("correnti_con_fonte_candidata", "con candidata"), ("correnti_da_revisionare", "da revisionare"),
           ("correnti_in_coda_di_riesame", "in coda"))


def run_index_job(
    base: str = archive.DEFAULT_BASE, alias: str = es_claim.ALIAS, spark_es_url: str = SPARK_ES_URL,
    rebuild: bool = False, allow_removals: bool = False, check_only: bool = False,
) -> dict[str, Any]:
    arguments = ["--base", archive.clean_base(base), "--es", spark_es_url, "--alias", alias,
                 *(["--rebuild"] if rebuild else []), *(["--allow-removals"] if allow_removals else []),
                 *(["--check-only"] if check_only else [])]
    return archive.submit_spark(
        [JOB, archive.SPARK_JOB, elabora_hdfs.JOB, Path(es_claim.__file__)], arguments, MARKER,
        environment={"HADOOP_USER_NAME": "hadoop"})  # per il blocco del batch su HDFS


def succeeded(report: dict[str, Any]) -> bool:
    return report["stato"] in OUTCOMES and not report["problemi"]


def print_report(report: dict[str, Any]) -> None:
    print(f"\nINDICIZZAZIONE (applicazione {report['applicazione']} su {report['master']}, Spark {report['spark']})")
    print(f"Fonte: {report['parquet']}/\nAlias (data view in Kibana): {report['alias']}")
    if "indice" in report:
        print(f"Esito: {report['stato'].upper()} | indice {report['indice']} | documenti {report['documenti']}")
        if report.get("precedente"):
            print(f"Versione precedente conservata: {report['precedente']}")
        if report.get("indici_rimossi"):
            print("Indici più vecchi o incompleti rimossi:", ", ".join(report["indici_rimossi"]))
        print("Differenze rispetto alla versione precedente:", json.dumps(report.get("differenze", {})))
        for name, examples in report.get("esempi", {}).items():
            if name in ("rimossi", "diventati_storici", "tornati_correnti"):
                print(f"  {name}, per esempio: {', '.join(examples[:5])}")
    expected, found = report.get("spark_conteggi"), report.get("elasticsearch")
    if expected and found:
        print("\nCONFRONTO attraverso l'alias (Spark sui Parquet / Elasticsearch)")
        print(f"{'seduta':26} {'fonte':14}" + "".join(f"{title:>16}" for _, title in COLUMNS))
        rows = [*sorted(set(expected["per_seduta"]) | set(found["per_seduta"])), "TOTALE"]
        for session in rows:
            for label, values in (("Spark", expected), ("Elasticsearch", found)):
                row = values["totale"] if session == "TOTALE" else values["per_seduta"].get(session)
                print(f"{session:26} {label:14}" + "".join(f"{row[key] if row else '-':>16}" for key, _ in COLUMNS))
        print(f"Filtro 'correnti con fonte candidata': Spark {report['id_correnti_con_candidata']} _id, "
              f"Elasticsearch {found['id_filtrati']}")
        print("\nUn claim senza evidenze per seduta (scelto dai Parquet), cercato con la sua citazione:")
        for sample in found["campioni"]:
            print(f"  {sample['_id']} | {'TROVATO' if sample['trovato_cercando_la_citazione'] else 'NON TROVATO'} | "
                  f"corrente {sample['corrente']} | tentativi {sample['n_tentativi']} | {sample['riferimento_fonte']}")
            print(f"    «{' '.join(sample['citazione'].split())[:160]}»")
    if succeeded(report):
        print("\nSUPERATO: Elasticsearch coincide con Spark per ogni seduta e sul totale.")
    else:
        print(f"\nNON SUPERATO. Dietro l'alias: {report.get('indice_dietro_l_alias') or 'nessun indice'}")
        for problem in report["problemi"]:
            print(" -", problem)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m workers.indicizza_es", description=__doc__.split("\n")[0])
    parser.add_argument("--solo-controllo", action="store_true",
                        help="non scrive nulla: confronta l'alias con i Parquet (senza batch)")
    parser.add_argument("--ricostruisci", action="store_true", help="indice nuovo anche se i documenti non cambiano")
    parser.add_argument("--consenti-rimozioni", action="store_true",
                        help="pubblica anche se alcuni documenti dell'indice corrente non ci sono più")
    parser.add_argument("--hdfs-base", default=archive.DEFAULT_BASE)
    parser.add_argument("--alias", default=es_claim.ALIAS)
    parser.add_argument("--es-da-spark", default=SPARK_ES_URL, help="indirizzo di Elasticsearch visto dal cluster")
    parser.add_argument("--salva-rapporto", help="file locale in cui salvare il rapporto JSON")
    options = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    try:
        if not options.solo_controllo:
            batch, _, problems = elabora_hdfs.run(options.hdfs_base)
            states = ", ".join(f"{session}: {item['stato']}" for session, item in batch["sedute"].items())
            print(f"BATCH {'SUPERATO' if not problems else 'NON SUPERATO'} | {states}")
            if problems:
                for problem in problems:
                    print(" -", problem)
                print("Elasticsearch non è stato toccato.")
                return 1
        report = run_index_job(options.hdfs_base, options.alias, options.es_da_spark, options.ricostruisci,
                               options.consenti_rimozioni, options.solo_controllo)
    except archive.ArchiveError as error:
        print(f"ERRORE: {error}", file=sys.stderr)
        return 2
    print_report(report)
    if options.salva_rapporto:
        Path(options.salva_rapporto).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if succeeded(report) else 1


if __name__ == "__main__":
    sys.exit(main())
