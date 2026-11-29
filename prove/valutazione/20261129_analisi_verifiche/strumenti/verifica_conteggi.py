"""ID e conteggi per categoria e per minuto in CSV, Parquet ed Elasticsearch, con logiche scritte a parte
(non usa le regole di workers/es_claim.py).

    verifica_conteggi.py <cartella della seduta> <file con i 16 ID pubblicati in precedenza>
"""
import collections
import csv
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
csv.field_size_limit(10**8)
session = Path(sys.argv[1])
published = set(Path(sys.argv[2]).read_text().split())


def rows(name):
    with open(session / name, encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


claims, evidence, attempts = rows("fact_checking_senato.csv"), rows("evidenze_senato.csv"), rows("tentativi_senato.csv")
seduta = claims[0]["seduta_id"]
suspended = {"da_completare", "accesso_impedito", "errore_provider", "documenti_non_recuperati", "errore_llm"}


def category(candidate, verifiable, state, searches, complete):
    if candidate:
        return "Con fonte candidata"
    if verifiable == "non_verificabile":
        return "Non verificabile dal contesto"
    if state in suspended or (searches and not complete):
        return "In sospeso (errore o limite)"
    return "Cercato senza fonte utile" if searches else "Non ancora esaminato"


from_csv, minutes_csv = {}, collections.Counter()
for claim in claims:
    own = claim["claim_id"]
    from_csv[own] = category(any(e["claim_id"] == own and e["relazione"] == "candidata" for e in evidence),
                             claim["verificabilita"], claim["stato_ricerca"],
                             sum(a["claim_id"] == own for a in attempts), claim["ricerca_completata"] == "true")
    hours, mins, rest = claim["timestamp_inizio"].split(":")
    minutes_csv[int(hours) * 60 + int(mins) + 1] += 1

query = f"""SELECT concat('R|', claim_id, '|', CASE WHEN ha_fonte_candidata THEN 'Con fonte candidata'
 WHEN verificabilita = 'non_verificabile' THEN 'Non verificabile dal contesto'
 WHEN stato_ricerca IN ('da_completare','accesso_impedito','errore_provider','documenti_non_recuperati','errore_llm')
      OR (n_tentativi > 0 AND NOT ricerca_conclusa) THEN 'In sospeso (errore o limite)'
 WHEN n_tentativi > 0 THEN 'Cercato senza fonte utile' ELSE 'Non ancora esaminato' END, '|',
 CAST(floor((CAST(split(timestamp_inizio, ':')[0] AS INT) * 3600 + CAST(split(timestamp_inizio, ':')[1] AS INT) * 60
 + CAST(replace(split(timestamp_inizio, ':')[2], ',', '.') AS DOUBLE)) / 60) + 1 AS INT))
 FROM parquet.`/disinformation/processed/senato/vista_claim` WHERE seduta_id = '{seduta}' AND corrente"""
output = subprocess.run(
    ["docker", "exec", "disinfo-spark-master", "/opt/spark/bin/spark-sql", "--master", "spark://spark-master:7077",
     "--conf", "spark.sql.sources.partitionColumnTypeInference.enabled=false", "-S", "-e", " ".join(query.split())],
    capture_output=True, text=True, encoding="utf-8", errors="replace", env={**os.environ, "MSYS_NO_PATHCONV": "1"})
parquet = [line.split("|") for line in output.stdout.splitlines() if line.startswith("R|")]
from_parquet = {item[1]: item[2] for item in parquet}
minutes_parquet = collections.Counter(int(item[3]) for item in parquet)


def search(body):
    request = urllib.request.Request("http://127.0.0.1:9200/disinfo-senato-claim/_search", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(request, timeout=60))


base = {"bool": {"filter": [{"term": {"seduta_id": seduta}}, {"term": {"corrente": True}}]}}
hits = search({"size": 100, "query": base})["hits"]["hits"]
documents = {h["_source"]["claim_id"]: h["_source"] for h in hits}
from_es = {key: value["categoria_verifica"] for key, value in documents.items()}
minutes_es = collections.Counter(value["minuto_inizio"] for value in documents.values())

print("seduta:", seduta)
print("ID: CSV", len(from_csv), "| Parquet", len(from_parquet), "| Elasticsearch", len(from_es),
      "| identici fra loro:", set(from_csv) == set(from_parquet) == set(from_es),
      "| identici ai 16 pubblicati prima:", set(from_csv) == published)
print("categoria uguale claim per claim nelle tre fonti:", from_csv == from_parquet == from_es)
names = ["Con fonte candidata", "Cercato senza fonte utile", "Non verificabile dal contesto",
         "In sospeso (errore o limite)", "Non ancora esaminato"]
print(f"{'categoria':32} CSV  Parquet  ES")
for name in names:
    values = [sum(v == name for v in side.values()) for side in (from_csv, from_parquet, from_es)]
    print(f"{name:32} {values[0]:3} {values[1]:8} {values[2]:3}")
print(f"{'TOTALE':32} {len(from_csv):3} {len(from_parquet):8} {len(from_es):3}")
length = {value["registrazione_minuti"] for value in documents.values()}
print("durata nell'indice (minuti):", length)
series = [[side.get(m, 0) for m in range(1, 11)] for side in (minutes_csv, minutes_parquet, minutes_es)]
print("claim per minuto 1..10:", series[0], "| uguali nelle tre fonti:", series[0] == series[1] == series[2],
      "| somma", sum(series[0]))
totals = [sum(a["claim_id"] == k for a in attempts) for k in from_csv]
print("tentativi uguali (CSV/ES):", all(documents[k]["n_tentativi"] == sum(a["claim_id"] == k for a in attempts) for k in from_csv),
      "| candidate uguali:", all(documents[k]["n_evidenze_candidate"] == sum(e["claim_id"] == k and e["relazione"] == "candidata" for e in evidence) for k in from_csv),
      "| esiti umani nell'indice:", sum(bool(d["esito_umano"]) for d in documents.values()))
# Provenienza per claim distinti: dal registro nei CSV, dai conteggi nel Parquet, dalla voce nell'indice.
candidate_rows = [e for e in evidence if e["relazione"] == "candidata"]
accepted = collections.defaultdict(list)
for attempt in attempts:
    for entry in json.loads(attempt["risultati"] or "[]"):
        if entry["stato"] == "raccolto":
            accepted[attempt["claim_id"], entry["url"]].append(entry.get("aperto_dopo_il_limite"))
automatic_pairs = [(e["claim_id"], e["url"]) for e in candidate_rows
                   if (e["claim_id"], e["url"]) in accepted or e["confronto"] != "lettura dell'agente"]
with_candidate = {e["claim_id"] for e in candidate_rows}
auto_csv = {k for k, _ in automatic_pairs}
normal_csv = {k for k, u in automatic_pairs if not accepted.get((k, u)) or None in accepted[k, u]}
query = f"""SELECT concat('O|', claim_id, '|', CASE WHEN n_candidate_automatiche > 0 THEN 'A' ELSE 'L' END)
 FROM parquet.`/disinformation/processed/senato/vista_claim`
 WHERE seduta_id = '{seduta}' AND corrente AND ha_fonte_candidata"""
output = subprocess.run(
    ["docker", "exec", "disinfo-spark-master", "/opt/spark/bin/spark-sql", "--master", "spark://spark-master:7077",
     "-S", "-e", " ".join(query.split())],
    capture_output=True, text=True, encoding="utf-8", errors="replace", env={**os.environ, "MSYS_NO_PATHCONV": "1"})
origin_parquet = dict(line.split("|")[1:] for line in output.stdout.splitlines() if line.startswith("O|"))
origin_es = {k: ("A" if v["provenienza_candidate"] == "Almeno una candidatura automatica" else "L")
             for k, v in documents.items() if v.get("provenienza_candidate")}
origin_csv = {k: "A" if k in auto_csv else "L" for k in with_candidate}
print("provenienza uguale claim per claim (CSV/Parquet/ES):", origin_csv == origin_parquet == origin_es,
      "| claim con candidata", len(origin_es), "| con almeno una automatica", sum(v == "A" for v in origin_es.values()),
      "| solo lettura", sum(v == "L" for v in origin_es.values()),
      "| automatiche nel flusso normale (senza pagine oltre il limite)", len(normal_csv))
print("fonti: totali", len(candidate_rows), "| automatiche", len(automatic_pairs),
      "| in indice", sum(d["n_candidate_automatiche"] for d in documents.values()),
      "+", sum(d["n_candidate_solo_lettura"] for d in documents.values()), "sola lettura")
(session / "controllo/analisi/conteggi_verificati.json").write_text(json.dumps(
    {"per_categoria": {n: sum(v == n for v in from_es.values()) for n in names}, "per_minuto": series[2],
     "claim": {k: from_es[k] for k in sorted(from_es)},
     "provenienza": {"con_automatica": sum(v == "A" for v in origin_es.values()),
                     "solo_lettura": sum(v == "L" for v in origin_es.values()),
                     "automatiche_nel_flusso_normale": len(normal_csv)}}, ensure_ascii=False, indent=1), encoding="utf-8")
