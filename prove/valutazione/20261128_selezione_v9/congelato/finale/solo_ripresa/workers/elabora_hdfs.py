"""Elaborazione batch delle sedute archiviate su HDFS: tabelle Parquet, verifica e conteggi per seduta.

    python -m workers.elabora_hdfs

Lancia workers/spark_elabora_sedute.py sul cluster. Poi ricalcola i conteggi in un terzo modo, applicando ai CSV
raw letti da HDFS le funzioni di fact_checking_senato.ipynb. Non usa cartelle di seduta locali, non fa ricerche
e non usa LLM.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Callable

from workers import archivio_hdfs as archive

JOB = Path(__file__).with_name("spark_elabora_sedute.py")
MARKER = "@@ELABORAZIONE_SEDUTE@@"
NOTEBOOK = archive.REPOSITORY_ROOT / "notebooks" / "fact_checking_senato.ipynb"
RULES = ("is_active", "is_search_complete", "is_reviewed", "review_reason")
COUNTS = ("claim_totali", "claim_storici", "claim_correnti", "correnti_con_fonte_candidata",
          "correnti_da_revisionare", "correnti_in_coda_di_riesame")
CONDITIONS = """Condizioni usate (per seduta; "corrente" ecc. seguono fact_checking_senato.ipynb):
  claim corrente                presente_nell_ultima_estrazione diverso da 'false' (vuoto o assente: corrente)
  con fonte candidata           corrente con almeno un'evidenza con relazione = 'candidata'. Non contano
                                'solo_attribuzione', 'ritirata' né le relazioni dei formati precedenti
                                ('supporta', 'contraddice', ...). Una candidata è da leggere: non è un verdetto
  da revisionare                corrente senza revisione umana: stato_revisione vuoto o 'da_revisionare' ED
                                esito_umano vuoto. Comprende i claim la cui ricerca non è ancora iniziata
  in coda di riesame            sottoinsieme dei precedenti che il notebook mette in da_riesaminare.csv:
                                stato_ricerca = 'accesso_impedito', oppure ricerca conclusa
                                (ricerca_completata = 'true') senza metodo_esito (esito automatico precedente)
                                o con esito_proposto = 'da_verificare' (fonti da leggere)
  ricerca conclusa ed esito     ricerca_conclusa ed esito_proposto sono automatici; il solo verdetto è esito_umano"""


def notebook_rules(notebook: Path = NOTEBOOK) -> dict[str, Callable[..., Any]]:
    """Le funzioni del notebook, prese dal suo codice: se la semantica cambia lì, il confronto lo rileva."""
    functions = []
    for cell in json.loads(notebook.read_text(encoding="utf-8"))["cells"]:
        if cell["cell_type"] == "code":
            functions += [node for node in ast.parse("".join(cell["source"])).body
                          if isinstance(node, ast.FunctionDef) and node.name in RULES]
    if sorted(node.name for node in functions) != sorted(RULES):
        raise archive.ArchiveError(f"In {notebook.name} non trovo una sola definizione di ognuna di: {', '.join(RULES)}")
    namespace: dict[str, Any] = {"Any": Any}
    code = "from __future__ import annotations\n" + "\n\n".join(ast.unparse(node) for node in functions)
    exec(compile(code, notebook.name, "exec"), namespace)
    return {name: namespace[name] for name in RULES}


def expected_from_raw(
    claims: list[dict[str, str]], evidence: list[dict[str, str]], attempts: list[dict[str, str]],
    rules: dict[str, Callable[..., Any]],
) -> dict[str, Any]:
    """Conteggi della seduta e impronta dei campi calcolati claim per claim, con le regole del notebook."""
    counts = dict.fromkeys(COUNTS, 0)
    lines = []
    for claim in claims:
        claim_id = claim["claim_id"]
        own = [row for row in evidence if row["claim_id"] == claim_id]
        tried = sum(row["claim_id"] == claim_id for row in attempts)
        current = bool(rules["is_active"](claim))
        reviewed = bool(rules["is_reviewed"](claim) or claim.get("esito_umano"))
        reason = rules["review_reason"](claim)
        candidate = any(row.get("relazione") == "candidata" for row in own)
        counts["claim_totali"] += 1
        counts["claim_storici"] += not current
        counts["claim_correnti"] += current
        counts["correnti_con_fonte_candidata"] += current and candidate
        counts["correnti_da_revisionare"] += current and not reviewed
        counts["correnti_in_coda_di_riesame"] += current and bool(reason)
        flags = [claim_id, current, bool(rules["is_search_complete"](claim)), reviewed]
        lines.append("|".join([claim_id, *("1" if v else "0" for v in flags[1:]), reason,
                               "1" if candidate else "0", str(len(own)), str(tried)]))
    return {"conteggi": counts, "firma_vista": hashlib.sha256("\n".join(sorted(lines)).encode("utf-8")).hexdigest()}


def read_raw(hdfs: Any, root: str, seduta_id: str) -> list[list[dict[str, str]]]:
    tables = []
    for name, _, _ in archive.TABLES.values():
        data = hdfs.read(f"{root}/{seduta_id}/{name}")
        if data is None:
            raise archive.ArchiveError(f"{root}/{seduta_id}/{name} non c'è più.")
        tables.append(archive.parse_csv(data, name)[1])
    return tables


def compare(report: dict[str, Any], expected: dict[str, dict[str, Any]]) -> list[str]:
    """Tutto ciò che non torna. `expected`: per seduta, il risultato di expected_from_raw."""
    problems = []
    queries = report["interrogazione"]
    from_parquet = {row["seduta_id"]: row for row in queries["da_parquet"]}
    from_raw = {row["seduta_id"]: row for row in queries["da_raw"]}
    for seduta_id, session in report["sedute"].items():
        if session["stato"] == "errore":
            kept = "i dati elaborati in precedenza, se c'erano, sono rimasti" if seduta_id in from_parquet else "non è stata elaborata"
            problems.append(f"{seduta_id}: {session['errore']} ({kept})")
            continue
        checks = session.get("verifica", {})
        problems += [f"{seduta_id}: {name} = {value}" for name, value in checks.items() if value]
        if not checks:
            problems.append(f"{seduta_id}: verifica non eseguita")
        rules = expected.get(seduta_id)
        if rules is None:
            problems.append(f"{seduta_id}: manca il confronto con le regole del notebook")
            continue
        for source, rows in (("Parquet", from_parquet), ("CSV raw (Spark SQL)", from_raw)):
            row = rows.get(seduta_id, {})
            different = {key: (row.get(key), value) for key, value in rules["conteggi"].items() if row.get(key) != value}
            if different:
                problems.append(f"{seduta_id}: {source} diverso dalle regole del notebook (letto, atteso): {different}")
        if session.get("firma_vista") != rules["firma_vista"]:
            problems.append(f"{seduta_id}: i campi della vista, claim per claim, non coincidono con le regole del notebook")
    problems += [f"{seduta_id}: elaborata ma non più tra le sedute raw (usare --rimuovi-sedute-assenti se è voluto)"
                 for seduta_id in report["elaborate_non_piu_in_raw"]]
    return problems


def print_report(report: dict[str, Any], expected: dict[str, dict[str, Any]], problems: list[str]) -> None:
    print(f"Applicazione {report['applicazione']} su {report['master']}, Spark {report['spark']}")
    print(f"Input:  {report['raw']}/\nOutput: {report['elaborati']}/")
    for seduta_id, session in report["sedute"].items():
        print(f"\n{seduta_id}: {session['stato'].upper()}"
              + (f" | riscritte: {', '.join(session['tabelle_riscritte'])}" if session.get("tabelle_riscritte") else "")
              + (f" | da {session['cartella_origine']}" if session.get("cartella_origine") else ""))
        if session.get("errore"):
            print("  errore:", session["errore"])
        for name, table in session.get("parquet", {}).items():
            size = sum(item[1] for item in table["file"])
            print(f"  {name:12} {table['righe']:>6} righe  impronta {table['impronta'][:16]}  "
                  f"{len(table['file'])} file, {size:>9} byte  {table['percorso']}")
        wrong = sum(bool(value) for value in session.get("verifica", {}).values())
        if session.get("verifica"):
            print(f"  verifica con il raw: {len(session['verifica'])} controlli, {wrong} non superati")
    if report["rimosse"]:
        print("\nSedute elaborate rimosse perché non più in raw:", ", ".join(report["rimosse"]))

    queries = report["interrogazione"]
    print("\nQUERY SPARK sulla vista Parquet:\n" + queries["query"])
    print(f"\n{'seduta_id':26} {'fonte':14} " + " ".join(f"{name.replace('correnti_', 'c_'):>22}" for name in COUNTS))
    rows = {
        "Parquet": {row["seduta_id"]: row for row in queries["da_parquet"]},
        "raw Spark SQL": {row["seduta_id"]: row for row in queries["da_raw"]},
        "regole notebook": {key: value["conteggi"] for key, value in expected.items()},
    }
    for seduta_id in sorted(set().union(*rows.values())):
        for label, table in rows.items():
            row = table.get(seduta_id)
            print(f"{seduta_id:26} {label:14} " + " ".join(
                f"{row[name] if row else '-':>22}" for name in COUNTS))
    print("(c_ = tra i claim correnti)\n\n" + CONDITIONS)
    if queries["motivi_di_riesame"]:
        print("\nMotivi di riesame (anche dei claim storici, che il notebook tiene in coda):")
        for row in queries["motivi_di_riesame"]:
            print(f"  {row['seduta_id']}  {'correnti' if row['corrente'] else 'storici ':8}  "
                  f"{row['motivo_riesame']}: {row['claim']}")
    if problems:
        print(f"\nELABORAZIONE NON SUPERATA ({len(problems)}):")
        for problem in problems:
            print(" -", problem)
    else:
        print("\nELABORAZIONE SUPERATA: Parquet uguale ai CSV raw riga per riga; conteggi uguali da Parquet, da SQL "
              "sul raw e con le regole del notebook.")


def run(base: str = archive.DEFAULT_BASE, rebuild: bool = False, check_only: bool = False,
        remove_missing: bool = False, hdfs: Any = None) -> tuple[dict[str, Any], dict[str, Any], list[str]]:
    base = archive.clean_base(base)
    arguments = ["--base", base, *(["--rebuild"] if rebuild else []), *(["--check-only"] if check_only else []),
                 *(["--remove-missing"] if remove_missing else [])]
    # I dati stanno in cartelle dell'utente HDFS "hadoop", come l'archivio: il job scrive con la stessa identità.
    report = archive.submit_spark(
        [JOB, archive.SPARK_JOB], arguments, MARKER, environment={"HADOOP_USER_NAME": "hadoop"})
    hdfs = hdfs or archive.DockerHdfs()
    rules = notebook_rules()
    expected = {
        seduta_id: expected_from_raw(*read_raw(hdfs, report["raw"], seduta_id), rules)
        for seduta_id, session in report["sedute"].items() if session["stato"] != "errore"
    }
    return report, expected, compare(report, expected)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m workers.elabora_hdfs", description=__doc__.split("\n")[0])
    parser.add_argument("--hdfs-base", default=archive.DEFAULT_BASE, help="radice HDFS (predefinita: %(default)s)")
    parser.add_argument("--solo-query", action="store_true", help="non scrive: verifica i Parquet e li interroga")
    parser.add_argument("--ricostruisci", action="store_true", help="riscrive tutte le sedute, anche se invariate")
    parser.add_argument("--rimuovi-sedute-assenti", action="store_true",
                        help="toglie i dati elaborati delle sedute che non sono più in raw")
    parser.add_argument("--salva-rapporto", help="file locale in cui salvare il rapporto JSON")
    options = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    try:
        report, expected, problems = run(
            options.hdfs_base, options.ricostruisci, options.solo_query, options.rimuovi_sedute_assenti)
    except archive.ArchiveError as error:
        print(f"ERRORE: {error}", file=sys.stderr)
        return 2
    print_report(report, expected, problems)
    if options.salva_rapporto:
        Path(options.salva_rapporto).write_text(
            json.dumps({**report, "regole_notebook": expected, "problemi": problems}, ensure_ascii=False, indent=2),
            encoding="utf-8")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
