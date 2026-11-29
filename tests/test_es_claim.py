"""Documenti, mapping e pubblicazione con un Elasticsearch in memoria (senza Docker). Dati inventati."""
import ast
import json
import re
import unittest
from pathlib import Path

from workers import es_claim as c


def row(claim_id="c1", seduta_id="sen_prova", **values):
    base = dict.fromkeys(c.VIEW_FIELDS)
    base.update(seduta_id=seduta_id, claim_id=claim_id, citazione="Una frase sul porto", corrente=True,
                stato_ricerca="", stato_revisione="da_revisionare", revisione_umana_presente=False, motivo_riesame="",
                ha_fonte_candidata=False, n_evidenze=0, n_tentativi=0)
    base.update(values)
    return base


class VerificationRulesTest(unittest.TestCase):
    def test_each_claim_has_exactly_one_category_so_they_add_up(self):
        cases = [
            (dict(ha_fonte_candidata=True, n_tentativi=2, ricerca_conclusa=True, stato_ricerca="completata"), c.WITH_CANDIDATE),
            (dict(n_tentativi=3, ricerca_conclusa=True, stato_ricerca="completata"), c.SEARCHED_NOTHING),
            (dict(verificabilita="non_verificabile"), c.NOT_VERIFIABLE),
            (dict(n_tentativi=1, ricerca_conclusa=False, stato_ricerca="errore_provider"), c.SUSPENDED),
            (dict(n_tentativi=5, ricerca_conclusa=False, stato_ricerca="da_completare"), c.SUSPENDED),
            (dict(n_tentativi=2, ricerca_conclusa=False, stato_ricerca="accesso_impedito", ha_fonte_candidata=True), c.WITH_CANDIDATE),
            (dict(), c.NOT_EXAMINED),
        ]
        for values, expected in cases:
            self.assertEqual(c.verification_category(row(**values)), expected, values)
        documents = c.build_documents(row(f"c{i}", **values) for i, (values, _) in enumerate(cases))
        self.assertEqual({d["categoria_verifica"] for d in documents.values()} - set(c.CATEGORIES), set())

    def test_the_origin_is_counted_once_per_claim_and_is_not_a_human_review(self):
        self.assertIsNone(c.candidate_origin(row(ha_fonte_candidata=False)))
        mixed = row(ha_fonte_candidata=True, n_candidate_automatiche=1, n_candidate_solo_lettura=4)
        self.assertEqual(c.candidate_origin(mixed), c.WITH_AUTOMATIC)
        read = row(ha_fonte_candidata=True, n_candidate_automatiche=0, n_candidate_solo_lettura=3)
        _, document = c.build_document(read)
        self.assertEqual(document["provenienza_candidate"], c.READING_ONLY)
        self.assertTrue(document["da_revisionare"])
        self.assertIsNone(document["esito_umano"])

    def test_the_reason_and_the_reading_order_never_stand_for_a_verdict(self):
        _, written = c.build_document(row(ha_fonte_candidata=True, motivo_apertura="Resta aperta la data."))
        self.assertEqual((written["motivo_aperto"], written["priorita_revisione"]), ("Resta aperta la data.", 1))
        _, reviewed = c.build_document(row(ha_fonte_candidata=True, revisione_umana_presente=True, esito_umano="supportata"))
        self.assertEqual(reviewed["priorita_revisione"], 9)
        self.assertIn("persona", reviewed["motivo_aperto"])
        self.assertIsNone(written["esito_umano"])

    def test_the_minute_comes_from_the_start_time_and_the_length_from_the_transcript(self):
        for start, minute in (("00:00:00,000", 1), ("00:00:59,990", 1), ("00:01:00,000", 2), ("01:00:05,500", 61)):
            self.assertEqual(c.start_minute(row(fonte_claim="srt", timestamp_inizio=start)), minute)
        self.assertIsNone(c.start_minute(row(fonte_claim="pdf", timestamp_inizio="")))
        srt = """1
00:00:00,000 --> 00:00:05,000
uno

2
00:09:48,000 --> 00:10:00,020
[Musica]
"""
        self.assertEqual(c.source_minutes(srt), 10)  # i minuti senza claim restano nella durata
        self.assertIsNone(c.source_minutes("nessun sottotitolo"))
        _, pdf = c.build_document(row(fonte_claim="pdf"), 10)
        self.assertIsNone(pdf["registrazione_minuti"])


class FakeElasticsearch:
    """Solo le chiamate usate dalla pubblicazione."""

    def __init__(self):
        self.indices, self.aliases, self.fail = {}, {}, ""

    def request(self, method, path, body=None, missing_ok=False):
        name = path.split("?")[0].strip("/")
        if self.fail and self.fail in path and method == "POST":
            self.fail = ""
            raise c.PublishError("guasto simulato")
        if name.startswith("_alias/"):
            alias = name.split("/")[1]
            return {self.aliases[alias]: {}} if alias in self.aliases else None
        if name.endswith("*/_mapping"):
            prefix = name[: -len("*/_mapping")]
            return {i: {"mappings": {"_meta": v["meta"]}} for i, v in self.indices.items() if i.startswith(prefix)} or None
        if name == "_aliases":
            for action in body["actions"]:
                (verb, item), = action.items()
                if verb == "add":
                    self.aliases[item["alias"]] = item["index"]
            return {}
        if name == "_search":
            documents = sorted(self.indices[body["pit"]["id"]]["docs"].items())
            start = body.get("search_after", [0])[0]
            return {"hits": {"hits": [{"_id": k, "_source": v, "sort": [start + n + 1]}
                                      for n, (k, v) in enumerate(documents[start : start + body["size"]])]}}
        if name == "_pit" or name.startswith("_cluster/"):
            return {}
        index, _, action = name.partition("/")
        if method == "PUT" and not action:
            self.indices[index] = {"meta": body["mappings"]["_meta"], "docs": {}}
        elif method == "PUT" and action == "_mapping":
            self.indices[index]["meta"] = body["_meta"]
        elif method == "DELETE":
            self.indices.pop(index, None)
        elif method == "GET" and action == "_mapping":
            return {index: {"mappings": {"_meta": self.indices[index]["meta"]}}}
        elif method == "GET":
            return {} if index in self.indices else None
        elif action == "_pit":
            return {"id": self.aliases.get(index, index)}
        elif action == "_bulk":
            lines = body.decode().strip().split("\n")
            for head, document in zip(lines[::2], lines[1::2]):
                self.indices[index]["docs"][json.loads(head)["create"]["_id"]] = json.loads(document)
            return {"errors": False}
        return {}


class DocumentTest(unittest.TestCase):
    def test_the_mapping_covers_exactly_the_columns_of_the_batch_view(self):
        source = (Path(c.__file__).parent / "spark_elabora_sedute.py").read_text(encoding="utf-8")
        function = next(n for n in ast.parse(source).body if getattr(n, "name", "") == "claim_view")
        text = ast.get_source_segment(source, function)
        aliases = set(re.findall(r'\.alias\("([a-z_0-9]+)"\)', text))
        self.assertLessEqual(aliases, set(c.VIEW_FIELDS), "colonne nuove: aggiungerle a VIEW_FIELDS")
        for name in set(c.VIEW_FIELDS) - {"seduta_id"}:  # seduta_id è la partizione
            self.assertIn(f'"{name}"', text, name)
        self.assertFalse(set(c.VIEW_FIELDS) & set(c.DERIVED_FIELDS))
        self.assertEqual(c.mappings()["dynamic"], "strict")

    def test_types_for_filters_and_search(self):
        properties = c.mappings()["properties"]
        self.assertEqual({properties[n]["type"] for n in ("seduta_id", "claim_id", "stato_ricerca", "stato_revisione",
                                                           "esito_proposto", "esito_umano")}, {"keyword"})
        self.assertEqual({properties[n]["type"] for n in ("corrente", "ha_fonte_candidata", "da_revisionare")}, {"boolean"})
        self.assertEqual({properties[n]["type"] for n in ("n_evidenze", "n_tentativi", "pagine_numeri")}, {"integer"})
        self.assertEqual(properties["citazione"]["type"], "text")

    def test_id_comes_from_both_keys(self):
        self.assertEqual(c.document_id("s1", "c1"), "s1:c1")
        self.assertNotEqual(c.document_id("s1", "c1"), c.document_id("s2", "c1"))
        self.assertLessEqual(len(c.document_id("s1", "x" * 900).encode()), 512)

    def test_view_values_are_kept_and_filters_are_derived(self):
        _, document = c.build_document(row(pagine="[3, 4]", stato_ricerca="", motivo_riesame="fonti_candidate_da_leggere",
                                           esito_proposto="supportata", esito_umano=None))
        # un esito già proposto senza alcun tentativo: non si può dire "mai iniziata"
        self.assertEqual((document["stato_ricerca"], document["stato_ricerca_filtro"]), ("", c.UNDETERMINED))
        self.assertEqual((document["pagine"], document["pagine_numeri"]), ("[3, 4]", [3, 4]))
        self.assertEqual((document["da_revisionare"], document["in_coda_di_riesame"]), (True, True))
        self.assertEqual((document["esito_proposto"], document["esito_umano"]), ("supportata", None))
        self.assertEqual(c.build_document(row(stato_ricerca=None))[1]["stato_ricerca_filtro"], c.UNDETERMINED)

    def test_schema_changes_and_duplicate_rows_are_errors(self):
        for wrong in ({**row(), "colonna_nuova": 1}, {k: v for k, v in row().items() if k != "corrente"},
                      row(claim_id="")):
            with self.assertRaises(c.PublishError):
                c.build_document(wrong)
        with self.assertRaisesRegex(c.PublishError, "due righe"):
            c.build_documents([row(), row()])

    def test_search_filters(self):
        query = c.search_query("porto", session="s1", search_state="completata", candidate=False, to_review=True,
                               current=True)
        self.assertEqual(query["bool"]["must"], [{"match_phrase": {"citazione.esatta": "porto"}}])
        self.assertEqual([next(iter(f["term"].items())) for f in query["bool"]["filter"]], [
            ("seduta_id", "s1"), ("stato_ricerca_filtro", "completata"), ("ha_fonte_candidata", False),
            ("da_revisionare", True), ("corrente", True)])
        self.assertEqual(c.search_query(), {"bool": {"must": [], "filter": []}})

    def test_old_versions_do_not_match_the_alias_name_pattern(self):
        self.assertFalse(c.physical_prefix(c.ALIAS).startswith(c.ALIAS))


class SearchStateTest(unittest.TestCase):
    def state(self, **values):
        base = {"stato_ricerca": "", "ricerca_conclusa": False, "n_tentativi": 0, "n_evidenze": 0,
                "metodo_esito": None, "esito_proposto": "da_verificare"}
        return c.search_state({**base, **values})

    def test_a_written_state_is_kept_whatever_the_other_fields_say(self):
        for written in ("completata", "da_completare", "accesso_impedito", "errore_provider", "uno_stato_futuro"):
            self.assertEqual(self.state(stato_ricerca=written, ricerca_conclusa=True, n_tentativi=4), written)

    def test_without_a_state_concluded_comes_before_attempts(self):
        for empty in ("", "  ", None):
            with self.subTest(empty=empty):
                self.assertEqual(self.state(stato_ricerca=empty, ricerca_conclusa=True, n_tentativi=3), c.CONCLUDED_UNRECORDED)
                self.assertEqual(self.state(stato_ricerca=empty, ricerca_conclusa=True), c.CONCLUDED_UNRECORDED)
                self.assertEqual(self.state(stato_ricerca=empty, n_tentativi=1), c.ATTEMPTED_UNRECORDED)

    def test_never_started_only_when_the_data_can_say_it(self):
        self.assertEqual(self.state(), c.NEVER_STARTED)
        self.assertEqual(self.state(esito_proposto=None), c.NEVER_STARTED)

    def test_insufficient_or_contradictory_information_stays_uncertain(self):
        cases = {
            "formato senza la colonna dello stato": dict(stato_ricerca=None),
            "tentativi non noti": dict(n_tentativi=None),
            "conclusione non nota": dict(ricerca_conclusa=None),
            "evidenze non note": dict(n_evidenze=None),
            "evidenze senza tentativi": dict(n_evidenze=2),
            "metodo di esito senza tentativi": dict(metodo_esito="ricerca_automatica"),
            "esito già proposto senza tentativi": dict(esito_proposto="supportata"),
        }
        for label, values in cases.items():
            with self.subTest(label):
                self.assertEqual(self.state(**values), c.UNDETERMINED)

    def test_the_document_keeps_the_written_value_next_to_the_derived_one(self):
        for written, expected in (("", c.ATTEMPTED_UNRECORDED), (None, c.ATTEMPTED_UNRECORDED), ("completata", "completata")):
            _, document = c.build_document(row(stato_ricerca=written, n_tentativi=2, corrente=False))
            self.assertEqual((document["stato_ricerca"], document["stato_ricerca_filtro"]), (written, expected))

    def test_the_inputs_are_view_columns_and_every_derived_code_has_a_label(self):
        self.assertLessEqual(set(c.SEARCH_STATE_INPUTS), set(c.VIEW_FIELDS))
        for code in (c.NEVER_STARTED, c.CONCLUDED_UNRECORDED, c.ATTEMPTED_UNRECORDED, c.UNDETERMINED):
            self.assertIn(code, c.SEARCH_STATE_LABELS)
        self.assertEqual(c.search_state_label("uno_stato_futuro"), "uno_stato_futuro")

    def test_the_rule_is_written_in_one_place_only(self):
        codes = (c.NEVER_STARTED, c.CONCLUDED_UNRECORDED, c.ATTEMPTED_UNRECORDED, c.UNDETERMINED)
        for path in Path(c.__file__).parent.glob("*.py"):
            if path.name != "es_claim.py":
                text = path.read_text(encoding="utf-8")
                self.assertFalse([code for code in codes if code in text], path.name)


class PublishTest(unittest.TestCase):
    ALIAS = "disinfo-prova"

    def setUp(self):
        self.es = FakeElasticsearch()
        self.documents = c.build_documents(row(f"c{i}") for i in range(1, 4))

    def publish(self, documents=None, check=lambda index: [], **options):
        return c.publish(self.es, self.ALIAS, documents or self.documents, check, **options)

    def visible(self):
        return self.es.indices[self.es.aliases[self.ALIAS]]["docs"]

    def test_same_data_same_documents_no_new_index(self):
        first = self.publish()
        again = self.publish()
        self.assertEqual((first["stato"], again["stato"], again["indice"]), ("creato", "invariato", first["indice"]))
        rebuilt = self.publish(rebuild=True)
        self.assertEqual((rebuilt["stato"], rebuilt["impronta"]), ("ricostruito", first["impronta"]))
        self.assertEqual(self.visible(), self.documents)

    def test_historical_claims_and_removals(self):
        self.publish()
        changed = {**self.documents, "sen_prova:c2": {**self.documents["sen_prova:c2"], "corrente": False}}
        self.assertEqual(self.publish(changed)["differenze"]["diventati_storici"], 1)
        self.assertFalse(self.visible()["sen_prova:c2"]["corrente"])
        smaller = {k: v for k, v in changed.items() if k != "sen_prova:c3"}
        index = self.es.aliases[self.ALIAS]
        with self.assertRaisesRegex(c.PublishError, "consenti-rimozioni"):
            self.publish(smaller)
        self.assertEqual(self.es.aliases[self.ALIAS], index)
        self.assertEqual(self.publish(smaller, allow_removals=True)["differenze"]["rimossi"], 1)
        self.assertNotIn("sen_prova:c3", self.visible())

    def test_any_failure_keeps_the_last_complete_version(self):
        self.publish()
        index, before = self.es.aliases[self.ALIAS], dict(self.es.indices)
        bigger = c.build_documents(row(f"c{i}") for i in range(1, 9))
        for failing, check in (("_bulk", lambda i: []), ("_aliases", lambda i: []), ("", lambda i: ["diverso"])):
            self.es.fail = failing
            with self.subTest(failing or "controllo"), self.assertRaises(c.PublishError):
                self.publish(bigger, check)
            self.assertEqual((self.es.aliases[self.ALIAS], set(self.es.indices)), (index, set(before)))
            self.assertEqual(self.visible(), self.documents)

    def test_a_new_rule_for_a_derived_field_is_a_change_even_with_the_same_source_rows(self):
        old = {key: {**value, "stato_ricerca_filtro": "valore_della_regola_precedente"} for key, value in self.documents.items()}
        first = self.publish(old)
        second = self.publish()  # stesse righe di origine e stesso mapping: cambia solo il campo derivato
        self.assertEqual((second["stato"], second["differenze"]["modificati"]), ("aggiornato", 3))
        self.assertNotEqual(second["indice"], first["indice"])
        self.assertEqual(self.publish()["stato"], "invariato")

    def test_nothing_is_published_from_an_empty_view(self):
        self.publish()
        with self.assertRaises(c.PublishError):
            c.publish(self.es, self.ALIAS, {}, lambda index: [], allow_removals=True)
        self.assertEqual(self.visible(), self.documents)


if __name__ == "__main__":
    unittest.main()
