"""Job batch PySpark: dalle sedute correnti su HDFS (raw) alle tabelle Parquet elaborate.

Si invia al cluster con workers/elabora_hdfs.py. Legge solo da HDFS e scopre da sé le sedute sotto
<base>/raw/senato/. La lettura dei CSV, i manifest e i controlli di riferimento sono quelli già verificati in
spark_controllo_sedute.py. Usa solo funzioni native di Spark.

    <base>/processed/senato/<tabella>/seduta_id=<id>/*.parquet
    tabella: claim, evidenze, tentativi (tutte le colonne dei CSV) e vista_claim (una riga per claim)

Una seduta si riscrive solo se il risultato calcolato dai dati raw è diverso da quello già salvato; le altre non
vengono toccate. I dati elaborati sono derivati: si possono sempre ricostruire da raw.
"""
import argparse
import hashlib
import json
import sys
from functools import reduce

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from spark_controllo_sedute import (
    TABLES, file_hashes, keys, list_directory, manifest_mismatches, read_csv, read_manifest, row_digests,
    session_folders, session_integrity, text,
)

MARKER = "@@ELABORAZIONE_SEDUTE@@"
VIEW = "vista_claim"
PARTITION = "seduta_id="

# Schema stabile: le stesse colonne per tutte le sedute, di qualsiasi formato. Una colonna assente nel CSV è null
# (una presente e vuota è ""); una colonna sconosciuta non si perde e finisce in `altre_colonne`. Così una lettura
# normale della tabella non scarta colonne a seconda della seduta da cui Spark prende lo schema.
COLUMNS = {
    "claim": """schema_version claim_id claim_key fonte_claim claim_type parlante sottotitolo_id sottotitolo_ids
        timestamp_inizio timestamp_fine timestamp_occurrenze citazione contesto oggetto_decisione esito_decisione
        organo_decisione passaggi_collegati proposizione modalita_fatto parti_escluse riferimenti_risolti
        copertura_elenco minuto_riascolto domanda_verifica modalita occorrenze passaggi_estrazione metodo_estrazione
        esito_proposto motivazione_esito avviso_query ricerca_completata stato_ricerca fonti_inaccessibili
        riscontro_pdf_locale metodo_esito stato_revisione esito_umano note_revisore presente_nell_ultima_estrazione
        estratto_il_utc aggiornato_il_utc fonte_intervento file_origine pagina pagine oratore identita_parlante
        creato_il_utc data_seduta frase_nucleo frammenti_citazione atto_in_esame titolo_atto titolo_sezione
        tipo_estrazione tipo_decisione avviso_estrazione storico_esiti evento_tipo evento_titolo evento_canale
        registrazione_avviata_il verificabilita motivo_apertura""".split(),
    "evidenze": """schema_version claim_id evidence_id attempt_ids url titolo ente fonte_ufficiale tipo_documento
        riferimento_preciso brano_pertinente relazione score_rilevanza note_validazione content_hash recuperato_il_utc
        versione_selettore frase_pertinente pagina_documento inizio_nel_testo fine_nel_testo contesto_documento
        copertura parte_coperta parte_non_coperta elementi_trovati elementi_mancanti confronto idonea_arresto
        storico_selezioni voci_elenco""".split(),
    "tentativi": """schema_version claim_id attempt_id tentativo strategia query provider started_at_utc
        finished_at_utc outcome motivo result_urls risultati ripetizioni errori_precedenti versione_selettore
        storico_riesami riesaminato_il_utc""".split(),
}
SORT_KEYS = {"claim": "claim_id", "evidenze": "evidence_id", "tentativi": "attempt_id", VIEW: "claim_id"}


class InvalidInput(Exception):
    """La seduta non si può elaborare: i dati elaborati in precedenza restano come sono."""


def describe_error(error: Exception) -> str:
    return (str(error) if isinstance(error, InvalidInput) else f"{type(error).__name__}: {error}")[:600]


# --- Costruzione delle tabelle -----------------------------------------------------------------------

def canonical_table(raw: DataFrame, table: str, version: str) -> DataFrame:
    """Il CSV con lo schema stabile della tabella. I valori restano testo, come nel file."""
    columns = COLUMNS[table]
    present = lambda name: F.coalesce(F.col(f"`{name}`"), F.lit(""))
    unknown = [name for name in raw.columns if name not in columns and name != "seduta_id"]
    extra = (F.create_map(*[part for name in unknown for part in (F.lit(name), present(name))]) if unknown
             else F.from_json(F.lit("{}"), "map<string,string>"))
    return raw.select(
        *[(present(name) if name in raw.columns else F.lit(None).cast("string")).alias(name) for name in columns],
        extra.cast("map<string,string>").alias("altre_colonne"),
        F.lit(version).alias("versione_raw"),
    )


def optional(table: DataFrame, name: str):
    """null se la colonna non c'è nel formato della seduta oppure è vuota."""
    return F.when(text(table, name) != "", text(table, name))


# Il marcatore delle candidature tenute leggendo i documenti (colonna "confronto" dell'evidenza).
AGENT_READING = "lettura dell'agente"


def candidate_origins(evidence: DataFrame, attempts: DataFrame) -> DataFrame:
    """Per claim: quante candidature sono automatiche, quante solo lette dall'agente, e il dettaglio leggibile.

    La decisione automatica si legge dal registro dei tentativi (voce "raccolto" per quell'indirizzo): è quella che il
    selettore ha scritto, anche se brano e copertura dell'evidenza sono stati poi riscritti leggendo la pagina. Non è
    una revisione umana, che resta in stato_revisione ed esito_umano.
    """
    schema = "array<struct<url:string,stato:string,aperto_dopo_il_limite:string>>"
    accepted = (
        attempts.select(F.col("claim_id"), F.explode(F.from_json(text(attempts, "risultati"), schema)).alias("voce"))
        .where(F.col("voce.stato") == "raccolto")
        .groupBy("claim_id", F.col("voce.url").alias("url"))
        # 1 solo se OGNI accettazione è avvenuta su una pagina aperta a mano oltre il limite del flusso normale.
        .agg(F.min(F.when(F.col("voce.aperto_dopo_il_limite").isNotNull(), 1).otherwise(0)).alias("solo_oltre_limite"))
    )
    rows = evidence.where(text(evidence, "relazione") == "candidata").select(
        "claim_id", text(evidence, "url").alias("url"), text(evidence, "confronto").alias("confronto"),
        text(evidence, "parte_coperta").alias("coperta"), text(evidence, "parte_non_coperta").alias("aperta"),
    ).join(accepted, ["claim_id", "url"], "left")
    read = F.col("confronto") == AGENT_READING
    reading_only = F.col("solo_oltre_limite").isNull() & read
    origin = (
        F.when(reading_only, "Solo lettura dell'agente (il selettore automatico non l'aveva accettata)")
        .when(F.col("solo_oltre_limite") == 1,
              "Selettore automatico, ma su una pagina oltre il limite di documenti, aperta a mano: "
              "il flusso normale non l'avrebbe letta")
        .otherwise("Selettore automatico")
    )
    rewritten = F.when(read & ~reading_only, "; brano e parti qui sotto sono stati riscritti dall'agente").otherwise("")
    detail = F.concat(
        F.lit("PROVENIENZA: "), origin, rewritten, F.lit("\nFONTE: "), F.col("url"),
        F.lit("\nDOCUMENTATO: "), F.col("coperta"), F.lit("\nAPERTO: "), F.col("aperta"))
    return rows.groupBy("claim_id").agg(
        F.sum(F.when(reading_only, 0).otherwise(1)).alias("n_candidate_automatiche"),
        F.sum(F.when(reading_only, 1).otherwise(0)).alias("n_candidate_solo_lettura"),
        F.concat_ws("\n\n", F.transform(F.sort_array(F.collect_list(F.struct(
            reading_only.alias("ordine"), F.col("url").alias("indirizzo"), detail.alias("testo")))),
            lambda item: item["testo"])).alias("candidature_dettaglio"),
    )


def claim_view(claims: DataFrame, evidence: DataFrame, attempts: DataFrame, folder: str, root: str,
               manifest: dict) -> DataFrame:
    """Una riga per claim, con le regole di fact_checking_senato.ipynb (is_active, is_reviewed, review_reason).

    Evidenze e tentativi si aggregano ciascuno per claim PRIMA del collegamento: unirli ai claim uno dopo l'altro
    moltiplicherebbe le righe (2 evidenze e 3 tentativi darebbero 6 righe e conteggi sbagliati).
    """
    relation = lambda *values: F.sum(F.when(text(evidence, "relazione").isin(*values), 1).otherwise(0))
    evidence_counts = evidence.groupBy("claim_id").agg(
        F.count(F.lit(1)).alias("n_evidenze"),
        relation("candidata").alias("n_evidenze_candidate"),
        relation("solo_attribuzione").alias("n_evidenze_solo_attribuzione"),
        relation("ritirata").alias("n_evidenze_ritirate"),
    )
    attempt_counts = attempts.groupBy("claim_id").agg(F.count(F.lit(1)).alias("n_tentativi"))
    # Gli indirizzi delle sole fonti candidate, in ordine stabile: una riga per fonte.
    candidate_sources = evidence.where(text(evidence, "relazione") == "candidata").groupBy("claim_id").agg(
        F.concat_ws("\n", F.sort_array(F.collect_set(text(evidence, "url")))).alias("fonti_candidate"))

    source_kind = (
        F.when(text(claims, "fonte_claim").isin("pdf", "srt"), text(claims, "fonte_claim"))
        .when((text(claims, "pagine") != "") | (text(claims, "pagina") != ""), "pdf")
        .when(~text(claims, "sottotitolo_ids").isin("", "[]") | (text(claims, "sottotitolo_id") != ""), "srt")
    )
    source_path = F.lit(None).cast("string")
    for source in manifest.get("fonti", []):
        source_path = F.when(F.col("fonte_claim") == source["tipo"], f"{root}/{folder}/{source['file']}").otherwise(source_path)
    pages = F.regexp_replace(
        F.coalesce(optional(claims, "pagine"), optional(claims, "pagina"), F.lit("")), r"[\[\] ]", "")
    reference = (
        F.when((source_kind == "pdf") & (pages != ""), F.concat(F.lit("PDF, pagine "), pages))
        .when(source_kind == "srt", F.concat_ws(
            " ", F.lit("SRT,"), optional(claims, "timestamp_inizio"), F.lit("-"), optional(claims, "timestamp_fine")))
    )

    current = F.lower(F.when(text(claims, "presente_nell_ultima_estrazione") == "", "true")
                      .otherwise(text(claims, "presente_nell_ultima_estrazione"))) != "false"
    complete = F.lower(text(claims, "ricerca_completata")) == "true"
    reviewed = (~text(claims, "stato_revisione").isin("", "da_revisionare")) | (text(claims, "esito_umano") != "")
    reason = (
        F.when(reviewed, "")
        .when(text(claims, "stato_ricerca") == "accesso_impedito", "accesso_impedito_a_fonte_decisiva")
        .when(~complete, "")
        .when(text(claims, "metodo_esito") == "", "esito_automatico_precedente")
        .when(text(claims, "esito_proposto") == "da_verificare", "fonti_candidate_da_leggere")
        .otherwise("")
    )
    # "" = la colonna c'è ed è vuota; null = il formato della seduta non ha la colonna: non si inventa uno stato.
    # (Il lettore CSV restituisce null anche per un campo vuoto: va riportato a "".)
    as_saved = lambda name: (text(claims, name) if name in claims.columns else F.lit(None).cast("string")).alias(name)
    base = claims.select(
        F.col("claim_id"),
        text(claims, "citazione").alias("citazione"),
        current.alias("corrente"),
        source_kind.alias("fonte_claim"),
        reference.alias("riferimento_fonte"),
        optional(claims, "pagine").alias("pagine"),
        optional(claims, "sottotitolo_ids").alias("sottotitolo_ids"),
        optional(claims, "timestamp_inizio").alias("timestamp_inizio"),
        optional(claims, "timestamp_fine").alias("timestamp_fine"),
        F.coalesce(optional(claims, "oratore"), optional(claims, "parlante")).alias("parlante"),
        optional(claims, "file_origine").alias("file_origine"),
        *[optional(claims, name).alias(name) for name in
          ("evento_tipo", "evento_titolo", "evento_canale", "registrazione_avviata_il")],
        # Analisi delle verifiche: null nelle sedute che non l'hanno.
        optional(claims, "verificabilita").alias("verificabilita"),
        optional(claims, "motivo_apertura").alias("motivo_apertura"),
        complete.alias("ricerca_conclusa"),
        as_saved("stato_ricerca").alias("stato_ricerca"),
        optional(claims, "esito_proposto").alias("esito_proposto"),
        optional(claims, "metodo_esito").alias("metodo_esito"),
        as_saved("stato_revisione").alias("stato_revisione"),
        reviewed.alias("revisione_umana_presente"),
        optional(claims, "esito_umano").alias("esito_umano"),
        optional(claims, "note_revisore").alias("note_revisore"),
        reason.alias("motivo_riesame"),
    )
    counted = (
        base.join(evidence_counts, "claim_id", "left").join(attempt_counts, "claim_id", "left")
        .join(candidate_sources, "claim_id", "left")
        .join(candidate_origins(evidence, attempts), "claim_id", "left")
        .fillna(0, ["n_candidate_automatiche", "n_candidate_solo_lettura"])
        .fillna(0, ["n_evidenze", "n_evidenze_candidate", "n_evidenze_solo_attribuzione", "n_evidenze_ritirate",
                    "n_tentativi"])
    )
    return counted.select(
        *[F.col(name) for name in base.columns],
        source_path.alias("percorso_fonte_hdfs"),
        "n_evidenze", "n_evidenze_candidate", "n_evidenze_solo_attribuzione", "n_evidenze_ritirate",
        (F.col("n_evidenze") - F.col("n_evidenze_candidate") - F.col("n_evidenze_solo_attribuzione")
         - F.col("n_evidenze_ritirate")).alias("n_evidenze_altre_relazioni"),
        (F.col("n_evidenze_candidate") > 0).alias("ha_fonte_candidata"),
        "fonti_candidate", "n_candidate_automatiche", "n_candidate_solo_lettura", "candidature_dettaglio",
        "n_tentativi",
        F.lit(manifest["cartella"]).alias("cartella_origine"),
        F.lit(manifest["versione"]).alias("versione_raw"),
    )


def fingerprint(table: DataFrame) -> dict:
    """Impronta del contenuto, indipendente dall'ordine delle righe e dalla divisione in file."""
    row = F.to_json(F.struct(*[F.col(name) for name in table.columns]), {"ignoreNullFields": "false"})
    digests = sorted(item[0] for item in table.select(F.sha2(row, 256)).collect())
    return {"righe": len(digests), "impronta": hashlib.sha256("\n".join(digests).encode()).hexdigest()}


# --- HDFS ---------------------------------------------------------------------------------------------

class Hdfs:
    def __init__(self, spark: SparkSession) -> None:
        self.spark = spark
        self.hadoop = spark._jvm.org.apache.hadoop.fs
        self.fs = self.hadoop.FileSystem.get(spark._jsc.hadoopConfiguration())

    def path(self, value: str):
        return self.hadoop.Path(value)

    def exists(self, value: str) -> bool:
        return self.fs.exists(self.path(value))

    def move(self, source: str, destination: str) -> None:
        # Se la destinazione esistesse, la cartella finirebbe al suo interno.
        if self.exists(destination):
            raise RuntimeError(f"destinazione già presente: {destination}")
        self.fs.mkdirs(self.path(destination.rsplit("/", 1)[0]))
        if not self.fs.rename(self.path(source), self.path(destination)):
            raise RuntimeError(f"spostamento non riuscito: {source} -> {destination}")

    def remove(self, value: str, inside: str) -> None:
        if not value.startswith(inside + "/"):
            raise RuntimeError(f"cancellazione fuori da {inside}: {value}")
        self.fs.delete(self.path(value), True)

    def data_files(self, value: str) -> list:
        """Nomi, byte e ora di modifica: mostrano se una partizione è stata riscritta."""
        return sorted(
            [item.getPath().getName(), item.getLen(), item.getModificationTime()]
            for item in list_directory(self.spark, value) if item.getPath().getName().endswith(".parquet"))


def partition(processed: str, table: str, folder: str) -> str:
    return f"{processed}/{table}/{PARTITION}{folder}"


def stored_fingerprint(spark: SparkSession, hdfs: Hdfs, path: str, columns: list) -> dict:
    """L'impronta di ciò che è già salvato; {} se manca, ha un altro schema o non si legge."""
    if not hdfs.exists(path):
        return {}
    try:
        spark.catalog.refreshByPath(path)
        saved = spark.read.parquet(path)
        return fingerprint(saved) if saved.columns == columns else {}
    except Exception:  # file mancanti o rovinati: la partizione si ricostruisce da raw
        return {}


# --- Blocco: un solo job alla volta scrive i dati elaborati o li legge per pubblicarli ------------------

def lock_path(base: str) -> str:
    return f"{base}/staging/senato_elaborati.lock"


def acquire_lock(hdfs: Hdfs, base: str) -> None:
    """Usato dal batch e da spark_indicizza_sedute.py: nessuno legge mentre le partizioni vengono sostituite."""
    lock = lock_path(base)
    hdfs.fs.mkdirs(hdfs.path(f"{base}/staging"))
    if hdfs.exists(lock) or not hdfs.fs.createNewFile(hdfs.path(lock)):
        print(f"BLOCCO_PRESENTE {lock}", file=sys.stderr)
        raise SystemExit(3)


def release_lock(hdfs: Hdfs, base: str) -> None:
    hdfs.fs.delete(hdfs.path(lock_path(base)), False)


# --- Elaborazione di una seduta ------------------------------------------------------------------------

def load_session(spark: SparkSession, root: str, folder: str) -> dict:
    path = f"{root}/{folder}"
    manifest = read_manifest(spark, path)
    if manifest_mismatches(file_hashes(spark, path), manifest, folder):
        raise InvalidInput("i file su HDFS non corrispondono al manifest")
    frames = {table: read_csv(spark, f"{path}/{name}").cache() for table, (name, _) in TABLES.items()}
    for frame in frames.values():
        frame.count()  # un CSV malformato fa fallire qui, e solo per questa seduta (FAILFAST)
    for table, frame in frames.items():
        missing = {"seduta_id", "claim_id", TABLES[table][1]} - set(frame.columns)
        if missing:
            raise InvalidInput(f"{TABLES[table][0]}: mancano le colonne {sorted(missing)}")
    return {"manifest": manifest, "frames": frames}


def process_session(spark: SparkSession, hdfs: Hdfs, folder: str, session: dict, every_claim: DataFrame,
                    root: str, processed: str, staging: str, rebuild: bool) -> dict:
    frames, manifest = session["frames"], session["manifest"]
    broken = {name: count for name, count in session_integrity(folder, frames, every_claim).items() if count}
    if broken:
        raise InvalidInput("riferimenti non validi: " + json.dumps(broken))
    expected = {table: canonical_table(frames[table], table, manifest["versione"]) for table in TABLES}
    expected[VIEW] = claim_view(
        frames["claim"], frames["evidenze"], frames["tentativi"], folder, root, manifest)
    expected = {name: frame.coalesce(1).sortWithinPartitions(SORT_KEYS[name]).cache() for name, frame in expected.items()}
    wanted = {name: fingerprint(frame) for name, frame in expected.items()}
    if wanted[VIEW]["righe"] != frames["claim"].count():
        raise InvalidInput("la vista non ha una riga per claim")

    existed = any(hdfs.exists(partition(processed, name, folder)) for name in expected)
    stale = [
        name for name, frame in expected.items()
        if rebuild or stored_fingerprint(spark, hdfs, partition(processed, name, folder), frame.columns) != wanted[name]
    ]
    if stale:
        # Prima si scrive e si rilegge tutto in staging; solo dopo si sostituiscono le partizioni.
        for name in stale:
            target = partition(f"{staging}/nuove", name, folder)
            expected[name].write.mode("errorifexists").parquet(target)
            if fingerprint(spark.read.parquet(target)) != wanted[name]:
                raise RuntimeError(f"{name}: i dati riletti dallo staging non coincidono con quelli calcolati")
        if read_manifest(spark, f"{root}/{folder}")["versione"] != manifest["versione"]:
            raise InvalidInput("la seduta è stata ricaricata durante l'elaborazione: ripetere il job")
        for name in stale:
            final, old = partition(processed, name, folder), partition(f"{staging}/precedenti", name, folder)
            replacing = hdfs.exists(final)
            if replacing:
                hdfs.move(final, old)
            try:
                hdfs.move(partition(f"{staging}/nuove", name, folder), final)
            except Exception:
                if replacing:
                    hdfs.move(old, final)  # la partizione precedente torna al suo posto
                raise
            spark.catalog.refreshByPath(final)
    return {
        "stato": ("aggiornata" if existed else "creata") if stale else "invariata",
        "tabelle_riscritte": stale, "versione_raw": manifest["versione"], "cartella_origine": manifest["cartella"],
    }


# --- Verifica e query ----------------------------------------------------------------------------------

def verify_session(spark: SparkSession, hdfs: Hdfs, folder: str, session: dict, processed: str) -> dict:
    """Confronta ciò che è salvato con i CSV raw. Ogni valore è un numero di errori."""
    frames, checks = session["frames"], {}
    saved = {name: spark.read.parquet(partition(processed, name, folder)) for name in [*TABLES, VIEW]}
    for table, (name, _) in TABLES.items():
        # Si ricompongono le colonne del CSV, nell'ordine del CSV: ogni riga deve tornare identica.
        known = set(COLUMNS[table])
        rebuilt = saved[table].select(*[
            F.lit(folder).alias(column) if column == "seduta_id"
            else F.col(f"`{column}`") if column in known
            else F.col("altre_colonne")[column].alias(column)
            for column in frames[table].columns
        ])
        mine, theirs = row_digests(frames[table]), row_digests(rebuilt)
        checks[f"{table}_righe_diverse_dal_csv"] = 0 if mine == theirs else max(1, len(set(mine) ^ set(theirs)))
    view = saved[VIEW]
    rows = view.count()
    checks["vista_claim_ripetuti"] = rows - view.select("claim_id").distinct().count()
    claim_ids = keys(frames["claim"], "claim_id")
    checks["vista_claim_mancanti_o_in_piu"] = (
        claim_ids.join(view, "claim_id", "left_anti").count() + view.join(claim_ids, "claim_id", "left_anti").count())
    for table, column in (("evidenze", "n_evidenze"), ("tentativi", "n_tentativi")):
        # Conteggi ricalcolati dal raw, claim per claim, compresi quelli a zero.
        expected = claim_ids.join(
            keys(frames[table], "claim_id").groupBy("claim_id").count(), "claim_id", "left").fillna(0, ["count"])
        checks[f"vista_{column}_diversi_dal_raw"] = expected.join(view.select("claim_id", column), "claim_id").filter(
            F.col("count") != F.col(column)).count()
    return checks


QUERY = """
SELECT seduta_id,
       count(*)                                                 AS claim_totali,
       count_if(NOT corrente)                                   AS claim_storici,
       count_if(corrente)                                       AS claim_correnti,
       count_if(corrente AND ha_fonte_candidata)                AS correnti_con_fonte_candidata,
       count_if(corrente AND NOT revisione_umana_presente)      AS correnti_da_revisionare,
       count_if(corrente AND motivo_riesame <> '')              AS correnti_in_coda_di_riesame
FROM vista_claim
GROUP BY seduta_id
ORDER BY seduta_id
"""

# Le stesse domande poste direttamente ai CSV raw, senza passare dalla vista.
RAW_QUERY = """
WITH candidati AS (
    SELECT DISTINCT seduta_id, claim_id FROM raw_evidenze WHERE relazione = 'candidata'
),
c AS (
    SELECT r.*, k.claim_id IS NOT NULL AS con_candidata,
           lower(presente_nell_ultima_estrazione) <> 'false' AS e_corrente,
           stato_revisione IN ('', 'da_revisionare') AND esito_umano = '' AS senza_revisione
    FROM raw_claim r LEFT JOIN candidati k ON r.seduta_id = k.seduta_id AND r.claim_id = k.claim_id
)
SELECT seduta_id,
       count(*)                                    AS claim_totali,
       count_if(NOT e_corrente)                    AS claim_storici,
       count_if(e_corrente)                        AS claim_correnti,
       count_if(e_corrente AND con_candidata)      AS correnti_con_fonte_candidata,
       count_if(e_corrente AND senza_revisione)    AS correnti_da_revisionare,
       count_if(e_corrente AND senza_revisione AND (
           stato_ricerca = 'accesso_impedito'
           OR (lower(ricerca_completata) = 'true' AND (metodo_esito = '' OR esito_proposto = 'da_verificare'))
       ))                                          AS correnti_in_coda_di_riesame
FROM c
GROUP BY seduta_id
ORDER BY seduta_id
"""

REVIEW_REASONS = """
SELECT seduta_id, corrente, motivo_riesame, count(*) AS claim
FROM vista_claim WHERE motivo_riesame <> ''
GROUP BY seduta_id, corrente, motivo_riesame ORDER BY seduta_id, corrente DESC, motivo_riesame
"""

RAW_CLAIM_COLUMNS = ["seduta_id", "claim_id", "presente_nell_ultima_estrazione", "ricerca_completata",
                     "stato_ricerca", "metodo_esito", "esito_proposto", "stato_revisione", "esito_umano"]


def run_queries(spark: SparkSession, processed: str, sessions: dict) -> dict:
    results = {"query": QUERY.strip(), "da_parquet": [], "da_raw": [], "motivi_di_riesame": []}
    if list_directory(spark, f"{processed}/{VIEW}"):
        spark.catalog.refreshByPath(f"{processed}/{VIEW}")
        spark.read.parquet(f"{processed}/{VIEW}").createOrReplaceTempView("vista_claim")
        results["da_parquet"] = [row.asDict() for row in spark.sql(QUERY).collect()]
        results["motivi_di_riesame"] = [row.asDict() for row in spark.sql(REVIEW_REASONS).collect()]
    if sessions:
        union = lambda table, columns: reduce(DataFrame.unionByName, [
            keys(session["frames"][table], *columns) for session in sessions.values()])
        union("claim", RAW_CLAIM_COLUMNS).createOrReplaceTempView("raw_claim")
        union("evidenze", ["seduta_id", "claim_id", "relazione"]).createOrReplaceTempView("raw_evidenze")
        results["da_raw"] = [row.asDict() for row in spark.sql(RAW_QUERY).collect()]
    return results


def view_signature(spark: SparkSession, processed: str, folder: str) -> str:
    """Impronta dei campi calcolati, claim per claim: il chiamante la confronta con le funzioni del notebook."""
    flag = lambda name: F.when(F.col(name), "1").otherwise("0")
    line = F.concat_ws(
        "|", "claim_id", flag("corrente"), flag("ricerca_conclusa"), flag("revisione_umana_presente"),
        "motivo_riesame", flag("ha_fonte_candidata"), F.col("n_evidenze").cast("string"),
        F.col("n_tentativi").cast("string"))
    lines = sorted(row[0] for row in spark.read.parquet(partition(processed, VIEW, folder)).select(line).collect())
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True, help="radice HDFS del progetto")
    parser.add_argument("--rebuild", action="store_true", help="riscrive tutte le sedute anche se invariate")
    parser.add_argument("--check-only", action="store_true", help="non scrive: verifica e interroga")
    parser.add_argument("--remove-missing", action="store_true", help="toglie le sedute elaborate non più in raw")
    options = parser.parse_args()
    base = options.base.rstrip("/")
    root, processed = f"{base}/raw/senato", f"{base}/processed/senato"

    spark = (SparkSession.builder.appName("elaborazione-sedute-senato")
             .config("spark.sql.sources.partitionColumnTypeInference.enabled", "false").getOrCreate())
    spark.sparkContext.setLogLevel("ERROR")
    hdfs = Hdfs(spark)
    folders = session_folders(spark, root)
    if not folders:
        raise SystemExit(f"Nessuna seduta sotto {root}: non modifico i dati elaborati.")

    staging = f"{base}/staging/senato_elaborati/{spark.sparkContext.applicationId}"
    writing = not options.check_only
    if writing:
        acquire_lock(hdfs, base)
    try:
        sessions, outcome = {}, {}
        for folder in folders:
            try:
                sessions[folder] = load_session(spark, root, folder)
            except Exception as error:  # una seduta illeggibile non ferma le altre
                outcome[folder] = {"stato": "errore", "errore": describe_error(error)}
        every_claim = reduce(DataFrame.unionByName, [
            keys(session["frames"]["claim"], "seduta_id", "claim_id").withColumn("cartella", F.lit(folder))
            for folder, session in sessions.items()
        ]).cache() if sessions else None

        for folder, session in list(sessions.items()):
            try:
                if writing:
                    outcome[folder] = process_session(
                        spark, hdfs, folder, session, every_claim, root, processed, staging, options.rebuild)
                else:
                    outcome[folder] = {"stato": "solo_verifica", "versione_raw": session["manifest"]["versione"],
                                       "cartella_origine": session["manifest"]["cartella"]}
            except Exception as error:  # le altre sedute si elaborano comunque; il job lo riporta come errore
                outcome[folder] = {"stato": "errore", "errore": describe_error(error)}
                del sessions[folder]

        # Sedute elaborate che non sono più tra quelle raw: si segnalano, e si tolgono solo su richiesta.
        processed_ids = {
            item.getPath().getName()[len(PARTITION):]
            for table in [*TABLES, VIEW] for item in list_directory(spark, f"{processed}/{table}")
            if item.getPath().getName().startswith(PARTITION)
        }
        missing, removed = sorted(processed_ids - set(folders)), []
        if writing and options.remove_missing:
            for folder in missing:
                for table in [*TABLES, VIEW]:
                    hdfs.remove(partition(processed, table, folder), processed)
            missing, removed = [], missing

        for folder, session in sessions.items():
            absent = [name for name in [*TABLES, VIEW] if not hdfs.exists(partition(processed, name, folder))]
            if absent:
                outcome[folder]["verifica"] = {"tabelle_elaborate_assenti": len(absent)}
                continue
            try:
                outcome[folder]["verifica"] = verify_session(spark, hdfs, folder, session, processed)
                outcome[folder]["firma_vista"] = view_signature(spark, processed, folder)
                outcome[folder]["parquet"] = {
                    name: {"percorso": partition(processed, name, folder),
                           "file": hdfs.data_files(partition(processed, name, folder)),
                           **fingerprint(spark.read.parquet(partition(processed, name, folder)))}
                    for name in [*TABLES, VIEW]
                }
            except Exception as error:
                outcome[folder]["verifica"] = {"verifica_non_eseguibile: " + str(error)[:200]: 1}

        report = {
            "applicazione": spark.sparkContext.applicationId, "master": spark.sparkContext.master,
            "spark": spark.version, "raw": root, "elaborati": processed, "sedute": dict(sorted(outcome.items())),
            "elaborate_non_piu_in_raw": missing, "rimosse": removed,
            "interrogazione": run_queries(spark, processed, sessions),
        }
        print(MARKER + json.dumps(report, ensure_ascii=False))
    finally:
        if writing:
            if hdfs.exists(staging):
                hdfs.remove(staging, f"{base}/staging/senato_elaborati")
            release_lock(hdfs, base)
        spark.stop()


if __name__ == "__main__":
    main()
