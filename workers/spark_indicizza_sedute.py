"""Job PySpark: pubblica in Elasticsearch la vista_claim Parquet di tutte le sedute.

Si invia al cluster con workers/indicizza_es.py. Tiene il blocco del batch per tutta la durata: il batch non può
sostituire partizioni mentre si legge, e due pubblicazioni non si sovrappongono. Prima di leggere controlla che i
Parquet siano proprio quelli che il batch produrrebbe dai dati raw attuali; altrimenti non pubblica. I valori attesi
per il confronto con Elasticsearch si calcolano con Spark sui Parquet.
"""
import argparse
import json
from functools import reduce

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

import es_claim
from spark_controllo_sedute import keys, list_directory, session_folders, session_integrity
from spark_elabora_sedute import (
    PARTITION, QUERY, VIEW, Hdfs, acquire_lock, claim_view, describe_error, fingerprint, load_session, partition,
    release_lock, stored_fingerprint,
)

MARKER = "@@INDICIZZAZIONE_SEDUTE@@"


def verify_inputs(spark: SparkSession, hdfs: Hdfs, root: str, processed: str) -> list:
    """Perché i Parquet non si possono pubblicare ([] se sono quelli attesi per tutte le sedute raw)."""
    folders = session_folders(spark, root)
    names = [item.getPath().getName() for item in list_directory(spark, f"{processed}/{VIEW}")]
    published = {name[len(PARTITION):] for name in names if name.startswith(PARTITION)}
    problems = [f"contenuto inatteso in {VIEW}: {name}" for name in names
                if not name.startswith((PARTITION, "_", "."))]
    if not folders:
        return [f"nessuna seduta sotto {root}"]
    problems += [f"{s}: seduta raw senza partizione elaborata (eseguire il batch)" for s in set(folders) - published]
    problems += [f"{s}: partizione elaborata di una seduta che non è in raw" for s in published - set(folders)]
    if problems:
        return sorted(problems)
    sessions = {}
    for folder in folders:
        try:
            sessions[folder] = load_session(spark, root, folder)
        except Exception as error:
            problems.append(f"{folder}: {describe_error(error)}")
    if problems:
        return problems
    every_claim = reduce(DataFrame.unionByName, [
        keys(session["frames"]["claim"], "seduta_id", "claim_id").withColumn("cartella", F.lit(folder))
        for folder, session in sessions.items()
    ]).cache()
    for folder, session in sessions.items():
        try:
            broken = {name: n for name, n in session_integrity(folder, session["frames"], every_claim).items() if n}
            if broken:
                problems.append(f"{folder}: riferimenti non validi: {json.dumps(broken)}")
                continue
            frames = session["frames"]
            expected = claim_view(frames["claim"], frames["evidenze"], frames["tentativi"], folder, root,
                                  session["manifest"]).coalesce(1).sortWithinPartitions("claim_id")
            saved = stored_fingerprint(spark, hdfs, partition(processed, VIEW, folder), expected.columns)
            if saved != fingerprint(expected):
                problems.append(f"{folder}: la partizione di {VIEW} manca, non si legge o non corrisponde ai dati raw "
                                "(eseguire il batch)")
        except Exception as error:
            problems.append(f"{folder}: {describe_error(error)}")
    return problems


def transcript_minutes(spark: SparkSession, view: DataFrame) -> dict:
    """{seduta_id: minuti} dalle trascrizioni archiviate su HDFS: anche i minuti finali senza claim contano."""
    sources = view.where(F.col("fonte_claim") == "srt").select("seduta_id", "percorso_fonte_hdfs").distinct().collect()
    minutes = {}
    for row in sources:
        if row["percorso_fonte_hdfs"]:
            text = spark.sparkContext.wholeTextFiles(row["percorso_fonte_hdfs"]).collect()[0][1]
            value = es_claim.source_minutes(text)
            if value:
                minutes[row["seduta_id"]] = value
    return minutes


def category_distribution(groups: list) -> list:
    """[seduta, categoria, claim] dai gruppi di valori di origine."""
    totals: dict = {}
    for group in groups:
        values = group.asDict()
        key = (values["seduta_id"], es_claim.verification_category(values))
        totals[key] = totals.get(key, 0) + values["count"]
    return sorted([session, category, count] for (session, category), count in totals.items())


def origin_distribution(groups: list) -> list:
    """[seduta, provenienza o None, claim] dai gruppi di valori di origine."""
    totals: dict = {}
    for group in groups:
        values = group.asDict()
        key = (values["seduta_id"], es_claim.candidate_origin(values))
        totals[key] = totals.get(key, 0) + values["count"]
    return [[session, origin, count] for (session, origin), count in totals.items()]


def state_distribution(groups: list) -> list:
    """[seduta, stato, claim] dai gruppi di valori di origine."""
    totals: dict = {}
    for group in groups:
        values = group.asDict()
        key = (values["seduta_id"], es_claim.search_state(values))
        totals[key] = totals.get(key, 0) + values["count"]
    return sorted([session, state, count] for (session, state), count in totals.items())


def expected_from_parquet(spark: SparkSession, view: DataFrame) -> dict:
    """Tutto ciò con cui si confronta Elasticsearch, calcolato da Spark sui Parquet."""
    view.createOrReplaceTempView("vista_claim")
    per_session = {}
    for row in spark.sql(QUERY).collect():
        values = row.asDict()
        per_session[values.pop("seduta_id")] = values
    total_query = QUERY.replace("SELECT seduta_id,", "SELECT", 1).split("GROUP BY")[0]
    total = spark.sql(total_query).first().asDict()
    candidates = sorted(
        es_claim.document_id(row["seduta_id"], row["claim_id"]) for row in
        spark.sql("SELECT seduta_id, claim_id FROM vista_claim WHERE corrente AND ha_fonte_candidata").collect())
    # Per ogni seduta un claim senza evidenze, scelto dai dati (corrente e con una frase abbastanza lunga, se c'è).
    samples = [row.asDict() for row in spark.sql("""
        SELECT seduta_id, claim_id, citazione, corrente, n_tentativi, riferimento_fonte, percorso_fonte_hdfs FROM (
            SELECT *, row_number() OVER (PARTITION BY seduta_id
                       ORDER BY corrente DESC, length(citazione) >= 40 DESC, claim_id) AS posizione
            FROM vista_claim WHERE n_evidenze = 0 AND trim(citazione) <> ''
        ) WHERE posizione = 1 ORDER BY seduta_id""").collect()]
    distributions = {
        # Stato della ricerca: Spark raggruppa i valori di origine nei Parquet; il codice di ogni gruppo viene
        # dalla stessa regola usata per i documenti (es_claim.search_state).
        "stato_ricerca_filtro": state_distribution(
            view.groupBy("seduta_id", *es_claim.SEARCH_STATE_INPUTS).count().collect()),
        "categoria_verifica": category_distribution(
            view.groupBy("seduta_id", *es_claim.CATEGORY_INPUTS).count().collect()),
        "provenienza_candidate": origin_distribution(
            view.groupBy("seduta_id", *es_claim.ORIGIN_INPUTS).count().collect()),
        "stato_revisione": sorted(
            [row["seduta_id"], row["stato_revisione"], row["count"]]
            for row in view.groupBy("seduta_id", "stato_revisione").count().collect()),
    }
    return {"per_seduta": per_session, "totale": total, "id_correnti_con_candidata": candidates,
            "campioni_senza_evidenze": samples, "distribuzioni": distributions}


def es_distribution(es, index: str, field: str) -> list:
    rows, after = [], None
    while True:
        composite = {"size": es_claim.PAGE_SIZE, "sources": [
            {"seduta": {"terms": {"field": "seduta_id"}}},
            {"valore": {"terms": {"field": field, "missing_bucket": True}}}], **({"after": after} if after else {})}
        page = es.request("POST", f"/{index}/_search", {"size": 0, "aggs": {"d": {"composite": composite}}})
        page = page["aggregations"]["d"]
        rows += [[b["key"]["seduta"], b["key"]["valore"], b["doc_count"]] for b in page["buckets"]]
        after = page.get("after_key")
        if not page["buckets"] or after is None:
            return sorted(rows, key=lambda row: (row[0], row[1] is not None, row[1] or "", row[2]))


def compare_index(es, index: str, expected: dict) -> tuple:
    """(differenze, ciò che Elasticsearch risponde) rispetto ai valori calcolati con Spark."""
    problems = []
    per_session, total = es_claim.counts_by_session(es, index)
    for session in sorted(set(per_session) | set(expected["per_seduta"])):
        spark_values, es_values = expected["per_seduta"].get(session), per_session.get(session)
        if spark_values != es_values:
            problems.append(f"{session}: Spark {spark_values}, Elasticsearch {es_values}")
    if total != expected["totale"]:
        problems.append(f"totale: Spark {expected['totale']}, Elasticsearch {total}")
    wanted = set(expected["id_correnti_con_candidata"])
    # La ricerca filtrata, con la stessa query che usa workers/cerca_claim.py.
    filtered = es_claim.matching_ids(es, index, es_claim.search_query(current=True, candidate=True))
    if filtered != wanted:
        problems.append(f"filtro correnti con fonte candidata: {len(filtered - wanted)} in più, {len(wanted - filtered)} mancanti")
    review = es_claim.matching_ids(es, index, es_claim.search_query(current=True, to_review=True))
    if len(review) != expected["totale"]["correnti_da_revisionare"]:
        problems.append(f"filtro da revisionare: {len(review)} invece di {expected['totale']['correnti_da_revisionare']}")
    for name, rows in expected["distribuzioni"].items():
        spark_rows = sorted(rows, key=lambda row: (row[0], row[1] is not None, row[1] or "", row[2]))
        if es_distribution(es, index, name) != spark_rows:
            problems.append(f"distribuzione di {name} per seduta diversa da Spark")
    samples = []
    for sample in expected["campioni_senza_evidenze"]:
        identifier = es_claim.document_id(sample["seduta_id"], sample["claim_id"])
        query = es_claim.search_query(phrase=sample["citazione"], session=sample["seduta_id"])
        query["bool"]["filter"].append({"term": {"n_evidenze": 0}})
        found = identifier in es_claim.matching_ids(es, index, query)
        samples.append({**sample, "_id": identifier, "trovato_cercando_la_citazione": found})
        if not found:
            problems.append(f"{identifier}: claim senza evidenze non reperibile cercando la sua citazione")
    return problems, {"per_seduta": per_session, "totale": total, "id_filtrati": len(filtered), "campioni": samples}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True, help="radice HDFS del progetto")
    parser.add_argument("--es", required=True, help="indirizzo di Elasticsearch visto dal cluster")
    parser.add_argument("--alias", required=True)
    parser.add_argument("--rebuild", action="store_true", help="indice nuovo anche se i documenti non cambiano")
    parser.add_argument("--allow-removals", action="store_true")
    parser.add_argument("--check-only", action="store_true", help="confronta l'alias con i Parquet senza pubblicare")
    options = parser.parse_args()
    base = options.base.rstrip("/")
    root, processed = f"{base}/raw/senato", f"{base}/processed/senato"

    spark = (SparkSession.builder.appName("indicizzazione-sedute-senato")
             .config("spark.sql.sources.partitionColumnTypeInference.enabled", "false").getOrCreate())
    spark.sparkContext.setLogLevel("ERROR")
    hdfs = Hdfs(spark)
    es = es_claim.Elasticsearch(options.es)
    report = {"applicazione": spark.sparkContext.applicationId, "master": spark.sparkContext.master,
              "spark": spark.version, "parquet": f"{processed}/{VIEW}", "alias": options.alias,
              "stato": "non_pubblicato", "problemi": []}
    acquire_lock(hdfs, base)
    try:
        report["problemi"] = verify_inputs(spark, hdfs, root, processed)
        if not report["problemi"]:
            spark.catalog.refreshByPath(f"{processed}/{VIEW}")
            view = spark.read.parquet(f"{processed}/{VIEW}").cache()  # le partizioni si scoprono da sole
            durations = transcript_minutes(spark, view)
            documents = es_claim.build_documents((row.asDict() for row in view.toLocalIterator()), durations)
            report["minuti_trascrizione"] = durations
            if len(documents) != view.count():
                raise es_claim.PublishError("documenti preparati e righe della vista non coincidono")
            expected = expected_from_parquet(spark, view)
            report["spark_conteggi"] = {key: expected[key] for key in ("per_seduta", "totale")}
            report["id_correnti_con_candidata"] = len(expected["id_correnti_con_candidata"])
            report["distribuzione_stato_ricerca"] = expected["distribuzioni"]["stato_ricerca_filtro"]
            report["distribuzione_categoria_verifica"] = expected["distribuzioni"]["categoria_verifica"]
            if options.check_only:
                current = es_claim.current_index(es, options.alias)
                if not current:
                    raise es_claim.PublishError(f"l'alias {options.alias} non esiste ancora")
                saved = es_claim.read_documents(es, current)
                difference = es_claim.changes(saved, documents)
                report.update(stato="solo_controllo", indice=current, documenti=len(documents),
                              differenze={name: len(value) for name, value in difference.items()})
                if saved != documents:
                    report["problemi"].append("i documenti dell'alias non coincidono con i Parquet attuali")
            else:
                report.update(es_claim.publish(
                    es, options.alias, documents, lambda index: compare_index(es, index, expected)[0],
                    options.rebuild, options.allow_removals,
                    details={"fonte": report["parquet"],
                             "versioni_raw": sorted({d["versione_raw"] for d in documents.values()})}))
            # Controllo finale attraverso l'alias, cioè ciò che vede chi cerca.
            problems, answers = compare_index(es, options.alias, expected)
            report["problemi"] += problems
            report["elasticsearch"] = answers
    except Exception as error:  # l'alias non si è spostato: lo dice il rapporto
        report["problemi"].append(f"{type(error).__name__}: {error}"[:1500])
    finally:
        try:
            report["indice_dietro_l_alias"] = es_claim.current_index(es, options.alias)
        except es_claim.PublishError as error:
            report["indice_dietro_l_alias"] = None
            report["problemi"].append(str(error)[:600])
        release_lock(hdfs, base)
        print(MARKER + json.dumps(report, ensure_ascii=False))
        spark.stop()


if __name__ == "__main__":
    main()
