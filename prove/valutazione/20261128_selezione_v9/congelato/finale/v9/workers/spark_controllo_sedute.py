"""Job PySpark: legge da HDFS le sedute correnti e ne controlla conteggi, righe e riferimenti.

Si invia al cluster con workers/archivio_hdfs.py (spark-submit nel container disinfo-spark-master). Non riceve
dati dal computer: tutto ciò che riporta è ricalcolato da HDFS. Usa solo funzioni native di Spark.

Letture: un CSV alla volta. Le sedute hanno schemi diversi e, leggendo più file insieme, Spark applicherebbe a
tutti le colonne del primo, disallineando i campi senza errori.
"""
import argparse
import json
from functools import reduce

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

MARKER = "@@CONTROLLO_SEDUTE@@"
SEPARATOR = "\u001f"
TABLES = {
    "claim": ("fact_checking_senato.csv", "claim_id"),
    "evidenze": ("evidenze_senato.csv", "evidence_id"),
    "tentativi": ("tentativi_senato.csv", "attempt_id"),
}


def line_separator(spark: SparkSession, path: str) -> str:
    """Il fine riga dei record, letto dall'intestazione (Python scrive "\\r\\n")."""
    head = (spark.read.format("binaryFile").load(path)
            .select(F.decode(F.substring("content", 1, 65536), "UTF-8")).first()[0])
    return "\r\n" if head.split("\n", 1)[0].endswith("\r") else "\n"


def read_csv(spark: SparkSession, path: str) -> DataFrame:
    """CSV come li scrive Python: campi su più righe e virgolette raddoppiate. Tutte le colonne sono testo.

    lineSep va dichiarato: lasciato indovinare, Spark trasforma in silenzio i "\\r\\n" dentro i campi in "\\n"
    (succede per esempio alle pagine HTML riportate nei motivi di errore). FAILFAST: una riga malformata ferma il
    job invece di essere letta a metà. Un file con la sola intestazione produce una tabella vuota con le sue colonne.
    """
    return (
        spark.read.option("header", True).option("multiLine", True).option("quote", '"').option("escape", '"')
        # Il valore predefinito è il carattere NUL, e il lettore cancellerebbe i NUL presenti nei campi (per esempio
        # il testo binario di un PDF letto male in una vecchia evidenza). Si indica un carattere di uso privato.
        .option("charToEscapeQuoteEscaping", "\ue000")
        .option("encoding", "UTF-8").option("lineSep", line_separator(spark, path)).option("mode", "FAILFAST")
        .csv(path)
    )


def text(table: DataFrame, name: str):
    """La colonna come testo ('' se vuota o assente, come nei formati precedenti)."""
    return F.coalesce(F.col(name), F.lit("")) if name in table.columns else F.lit("")


def grouped(table: DataFrame, name: str) -> dict:
    rows = table.groupBy(text(table, name).alias("valore")).count().collect()
    return {row["valore"]: row["count"] for row in sorted(rows, key=lambda row: row["valore"])}


def session_counts(claims: DataFrame, evidence: DataFrame, attempts: DataFrame) -> dict:
    current_flag = F.lower(F.when(text(claims, "presente_nell_ultima_estrazione") == "", "true")
                           .otherwise(text(claims, "presente_nell_ultima_estrazione"))) != "false"
    current = claims.filter(current_flag)
    current_ids = current.select("claim_id").distinct()
    reviewed = ~text(claims, "stato_revisione").isin("", "da_revisionare")
    filled = lambda table, name: table.filter(~text(table, name).isin("", "[]")).count()
    total, active = claims.count(), current.count()
    return {
        "claim": total, "claim_correnti": active, "claim_storici": total - active,
        "evidenze": evidence.count(),
        "evidenze_di_claim_correnti": evidence.join(current_ids, "claim_id", "left_semi").count(),
        "tentativi": attempts.count(),
        "tentativi_di_claim_correnti": attempts.join(current_ids, "claim_id", "left_semi").count(),
        "claim_correnti_aperti": current.filter(
            (F.lower(text(current, "ricerca_completata")) != "true")
            & text(current, "stato_revisione").isin("", "da_revisionare")).count(),
        "claim_revisionati": claims.filter(reviewed).count(),
        "claim_con_storico_esiti": filled(claims, "storico_esiti"),
        "evidenze_con_storico_selezioni": filled(evidence, "storico_selezioni"),
        "tentativi_con_storico_riesami": filled(attempts, "storico_riesami"),
        "stato_ricerca_claim_correnti": grouped(current, "stato_ricerca"),
        "relazione_evidenze": grouped(evidence, "relazione"),
        "esito_tentativi": grouped(attempts, "outcome"),
    }


def row_digests(table: DataFrame) -> list:
    joined = F.concat_ws(SEPARATOR, *[F.coalesce(F.col(name), F.lit("")) for name in table.columns])
    return sorted(row[0] for row in table.select(F.sha2(joined, 256)).collect())


def keys(table: DataFrame, *names: str) -> DataFrame:
    return table.select(*[text(table, name).alias(name) for name in names])


def session_integrity(folder: str, frames: dict, every_claim: DataFrame) -> dict:
    """Righe in errore per ogni regola: 0 ovunque è l'esito atteso."""
    claims = keys(frames["claim"], "seduta_id", "claim_id")
    checks = {}
    for table, (_, key) in TABLES.items():
        rows = frames[table]
        checks[f"{table}_con_seduta_id_diverso_dalla_cartella"] = rows.filter(text(rows, "seduta_id") != folder).count()
        checks[f"{table}_con_{key}_vuoto"] = rows.filter(text(rows, key) == "").count()
        checks[f"{table}_con_{key}_ripetuto"] = keys(rows, key).groupBy(key).count().filter("count > 1").count()
    for table in ("evidenze", "tentativi"):
        # Il riferimento vale solo se il claim è della stessa seduta: si confrontano insieme seduta_id e claim_id.
        orphans = keys(frames[table], "seduta_id", "claim_id").join(claims, ["seduta_id", "claim_id"], "left_anti")
        checks[f"{table}_senza_claim_nella_stessa_seduta"] = orphans.count()
        elsewhere = every_claim.filter(F.col("cartella") != folder).select("claim_id").distinct()
        checks[f"{table}_che_puntano_a_claim_di_altre_sedute"] = orphans.join(elsewhere, "claim_id", "left_semi").count()
    evidence = frames["evidenze"]
    linked = keys(evidence, "seduta_id", "claim_id", "attempt_ids").select(
        "seduta_id", "claim_id", F.explode(F.from_json("attempt_ids", "array<string>")).alias("attempt_id"))
    known = keys(frames["tentativi"], "seduta_id", "claim_id", "attempt_id")
    checks["evidenze_collegate_a_tentativi_di_altri_claim_o_inesistenti"] = linked.join(
        known, ["seduta_id", "claim_id", "attempt_id"], "left_anti").count()
    return checks


# --- Lettura delle sedute correnti (usata anche da spark_elabora_sedute.py) -----------------------------

def list_directory(spark: SparkSession, path: str) -> list:
    """Il contenuto di una cartella HDFS ([] se non esiste)."""
    hadoop = spark._jvm.org.apache.hadoop.fs
    filesystem = hadoop.FileSystem.get(spark._jsc.hadoopConfiguration())
    target = hadoop.Path(path)
    return list(filesystem.listStatus(target)) if filesystem.exists(target) else []


def session_folders(spark: SparkSession, root: str) -> list:
    """Le sedute correnti: una sottocartella per seduta_id, scoperte a ogni esecuzione."""
    return sorted(item.getPath().getName() for item in list_directory(spark, root) if item.isDirectory())


def file_hashes(spark: SparkSession, folder_path: str) -> dict:
    binary = spark.read.format("binaryFile").load(f"{folder_path}/*")
    return {
        row["path"].rsplit("/", 1)[1]: row["sha"]
        for row in binary.select("path", F.sha2("content", 256).alias("sha")).collect()
    }


def read_manifest(spark: SparkSession, folder_path: str) -> dict:
    return json.loads(spark.read.text(f"{folder_path}/manifest.json", wholetext=True).first()[0])


def manifest_mismatches(hashes: dict, manifest: dict, folder: str) -> int:
    """File assenti o diversi da quelli dichiarati, più 1 se il manifest è di un'altra seduta."""
    return sum(hashes.get(name) != item["sha256"] for name, item in manifest["file"].items()) + (
        manifest["seduta_id"] != folder)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True, help="cartella HDFS con una sottocartella per seduta")
    root = parser.parse_args().root.rstrip("/")
    spark = SparkSession.builder.appName("controllo-sedute-senato").getOrCreate()
    spark.sparkContext.setLogLevel("ERROR")

    folders = session_folders(spark, root)
    frames = {
        folder: {table: read_csv(spark, f"{root}/{folder}/{name}").cache() for table, (name, _) in TABLES.items()}
        for folder in folders
    }
    every_claim = reduce(DataFrame.unionByName, [
        keys(frames[folder]["claim"], "seduta_id", "claim_id").withColumn("cartella", F.lit(folder))
        for folder in folders
    ]).cache()

    sessions = {}
    for folder in folders:
        content = list_directory(spark, f"{root}/{folder}")
        hashes = file_hashes(spark, f"{root}/{folder}")
        manifest = read_manifest(spark, f"{root}/{folder}")
        integrity = session_integrity(folder, frames[folder], every_claim)
        integrity["file_diversi_dal_manifest"] = manifest_mismatches(hashes, manifest, folder)
        sessions[folder] = {
            "versione": manifest["versione"], "cartella_di_origine": manifest["cartella"],
            "file": hashes, "sottocartelle": sorted(i.getPath().getName() for i in content if i.isDirectory()),
            "conteggi": session_counts(*[frames[folder][table] for table in TABLES]),
            "tabelle": {
                name: {"colonne": frames[folder][table].columns, "righe": row_digests(frames[folder][table])}
                for table, (name, _) in TABLES.items()
            },
            "integrita": integrity,
        }

    distinct = every_claim.select("seduta_id", "cartella").distinct()
    report = {
        "applicazione": spark.sparkContext.applicationId, "master": spark.sparkContext.master, "spark": spark.version,
        "radice": root, "sedute": sessions,
        "tra_sedute": {
            "claim_ripetuti_per_seduta_id_e_claim_id": every_claim.groupBy("seduta_id", "claim_id").count()
            .filter("count > 1").count(),
            "seduta_id_presenti_in_piu_cartelle": distinct.groupBy("seduta_id").count().filter("count > 1").count(),
        },
    }
    print(MARKER + json.dumps(report, ensure_ascii=False))
    spark.stop()


if __name__ == "__main__":
    main()
