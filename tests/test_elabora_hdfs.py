"""Parte locale dell'elaborazione batch (senza Docker né PySpark), con dati inventati."""
import ast
import json
import unittest
from pathlib import Path

from workers import elabora_hdfs as e

JOB_SOURCE = (Path(e.__file__).parent / "spark_elabora_sedute.py").read_text(encoding="utf-8")


def job_columns():
    """Le colonne dichiarate dal job, lette dal sorgente: PySpark non è installato sul computer."""
    for node in ast.parse(JOB_SOURCE).body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "COLUMNS":
            return {key.value: value.func.value.value.split()
                    for key, value in zip(node.value.keys, node.value.values)}
    raise AssertionError("COLUMNS non trovato")


def notebook_fields():
    wanted = {"CLAIM_FIELDS": "claim", "EVIDENCE_FIELDS": "evidenze", "ATTEMPT_FIELDS": "tentativi"}
    found = {}
    for cell in json.loads(e.NOTEBOOK.read_text(encoding="utf-8"))["cells"]:
        if cell["cell_type"] == "code":
            for node in ast.parse("".join(cell["source"])).body:
                name = getattr(node.targets[0], "id", "") if isinstance(node, ast.Assign) else ""
                if name in wanted:
                    found[wanted[name]] = ast.literal_eval(node.value)
    return found


class SchemaTest(unittest.TestCase):
    def test_every_column_the_notebook_writes_is_in_the_parquet_schema(self):
        columns, fields = job_columns(), notebook_fields()
        self.assertEqual(set(fields), set(columns))
        for table, names in fields.items():
            missing = set(names) - set(columns[table]) - {"seduta_id"}
            self.assertFalse(missing, f"{table}: aggiungere a COLUMNS in spark_elabora_sedute.py: {sorted(missing)}")
            self.assertEqual(len(columns[table]), len(set(columns[table])))
            # seduta_id viene dalla partizione; i due nomi sono riservati dal job
            self.assertFalse({"seduta_id", "versione_raw", "altre_colonne"} & set(columns[table]))


class NotebookRulesTest(unittest.TestCase):
    def setUp(self):
        self.rules = e.notebook_rules()

    def claim(self, claim_id, **values):
        return {"claim_id": claim_id, "stato_revisione": "da_revisionare", **values}

    def test_counts_follow_the_notebook_including_old_formats(self):
        claims = [
            self.claim("due_e_tre"),
            self.claim("vecchio", presente_nell_ultima_estrazione="", ricerca_completata="true",
                       esito_proposto="supportata"),  # formato precedente: corrente, esito da riesaminare
            self.claim("storico", presente_nell_ultima_estrazione="false", ricerca_completata="true"),
            self.claim("rivisto", stato_revisione="rivista"),
            self.claim("solo_esito_umano", esito_umano="contraddetta", ricerca_completata="true"),
        ]
        evidence = [{"claim_id": "due_e_tre", "relazione": "candidata"}, {"claim_id": "due_e_tre", "relazione": "ritirata"},
                    {"claim_id": "vecchio", "relazione": "supporta"}, {"claim_id": "storico", "relazione": "candidata"}]
        attempts = [{"claim_id": "due_e_tre"}] * 3
        self.assertEqual(e.expected_from_raw(claims, evidence, attempts, self.rules)["conteggi"], {
            "claim_totali": 5, "claim_storici": 1, "claim_correnti": 4,
            "correnti_con_fonte_candidata": 1,  # "supporta" dei formati vecchi non è una candidata
            "correnti_da_revisionare": 2, "correnti_in_coda_di_riesame": 1,
        })

    def test_the_signature_changes_if_a_count_changes_for_a_single_claim(self):
        claims = [self.claim("a"), self.claim("b")]
        one = e.expected_from_raw(claims, [], [{"claim_id": "a"}], self.rules)
        other = e.expected_from_raw(claims, [], [{"claim_id": "b"}], self.rules)
        self.assertEqual(one["conteggi"], other["conteggi"])  # i totali non se ne accorgerebbero
        self.assertNotEqual(one["firma_vista"], other["firma_vista"])


class CompareTest(unittest.TestCase):
    COUNTS = dict.fromkeys(e.COUNTS, 3)

    def report(self, **session):
        row = {"seduta_id": "s1", **self.COUNTS}
        return {
            "sedute": {"s1": {"stato": "invariata", "verifica": {"claim_righe_diverse_dal_csv": 0},
                              "firma_vista": "f", **session}},
            "elaborate_non_piu_in_raw": [], "interrogazione": {"da_parquet": [row], "da_raw": [dict(row)]},
        }

    def problems(self, report):
        return " | ".join(e.compare(report, {"s1": {"conteggi": self.COUNTS, "firma_vista": "f"}}))

    def test_everything_matching(self):
        self.assertEqual(self.problems(self.report()), "")

    def test_each_kind_of_difference_is_reported(self):
        wrong_parquet, wrong_raw, orphan = self.report(), self.report(), self.report()
        wrong_parquet["interrogazione"]["da_parquet"][0]["claim_correnti"] = 4
        wrong_raw["interrogazione"]["da_raw"] = []
        orphan["elaborate_non_piu_in_raw"] = ["s9"]
        cases = {
            "Parquet diverso": wrong_parquet, "CSV raw (Spark SQL) diverso": wrong_raw, "s9: elaborata ma non più": orphan,
            "vista_claim_ripetuti = 2": self.report(verifica={"vista_claim_ripetuti": 2}),
            "claim per claim": self.report(firma_vista="altra"),
            "verifica non eseguita": self.report(verifica={}),
            "CSV malformato (i dati elaborati in precedenza": self.report(stato="errore", errore="CSV malformato"),
        }
        for expected, report in cases.items():
            with self.subTest(expected):
                self.assertIn(expected, self.problems(report))


if __name__ == "__main__":
    unittest.main()
