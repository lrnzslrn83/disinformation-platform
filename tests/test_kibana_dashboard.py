"""Oggetti Kibana della dashboard (senza Docker)."""
import json
import re
import unittest

from workers import es_claim
from workers import kibana_dashboard as k


class SavedObjectsTest(unittest.TestCase):
    def setUp(self):
        self.items = [json.loads(line) for line in k.EXPORT_FILE.read_text(encoding="utf-8").splitlines()]
        self.by_key = {(item["type"], item["id"]): item for item in self.items}

    def test_the_file_in_the_repository_is_what_the_code_generates(self):
        self.assertEqual(k.EXPORT_FILE.read_text(encoding="utf-8"), k.ndjson(k.objects()),
                         "rigenerare con: python -m workers.kibana_dashboard --genera")

    def test_ids_are_unique_and_every_reference_is_in_the_file(self):
        self.assertEqual(len(self.by_key), len(self.items))
        for item in self.items:
            self.assertTrue(item["id"].startswith(k.PREFIX), item["id"])
            self.assertEqual(item["typeMigrationVersion"], k.MIGRATION[item["type"]])
            for reference in item["references"]:
                self.assertIn((reference["type"], reference["id"]), self.by_key, reference)

    def test_the_data_view_is_exactly_the_alias_without_a_time_field(self):
        attributes = self.by_key["index-pattern", k.DATA_VIEW]["attributes"]
        self.assertEqual(attributes["title"], es_claim.ALIAS)
        self.assertNotIn("*", attributes["title"])
        self.assertNotIn("timeFieldName", attributes)
        self.assertNotIn("fields", attributes)  # i campi li legge Kibana dall'indice del momento

    def test_every_panel_carries_the_filter_of_its_set(self):
        for set_name, definition in k.SETS.items():
            dashboard = self.by_key["dashboard", k.DASHBOARD_ID[set_name]]
            self.assertIn(definition["title"], dashboard["attributes"]["title"])
            panels = json.loads(dashboard["attributes"]["panelsJSON"])
            linked = {r["name"].split(":")[0]: (r["type"], r["id"]) for r in dashboard["references"] if ":panel_" in r["name"]}
            self.assertEqual(set(linked), {p["panelIndex"] for p in panels if p["type"] != "markdown"})
            for key in linked.values():
                attributes = self.by_key[key]["attributes"]
                if key[0] == "visualization":  # il filtro dell'insieme sta nella query del grafico
                    spec = json.loads(json.loads(attributes["visState"])["params"]["spec"])
                    url = spec["data"][0]["url"]
                    self.assertEqual(url["body"]["aggs"]["insieme"]["filter"], {"term": {"corrente": definition["current"]}})
                    self.assertTrue(url["%context%"])  # filtri e ricerca della dashboard valgono anche qui
                    self.assertEqual(url["index"], es_claim.ALIAS)
                    continue
                if key[0] == "lens":
                    filters = attributes["state"]["filters"]
                else:
                    filters = json.loads(attributes["tabs"][0]["attributes"]["kibanaSavedObjectMeta"]["searchSourceJSON"])["filter"]
                self.assertEqual([f["query"] for f in filters], [{"match_phrase": {"corrente": definition["current"]}}], key)
                self.assertFalse(filters[0]["meta"]["disabled"] or filters[0]["meta"]["negate"])
            banner = panels[0]["embeddableConfig"]["content"]
            self.assertIn(f"Stai consultando: **{definition['title']}**", banner)
            self.assertIn(k.DASHBOARD_ID[definition["other"]], banner)

    def test_the_analysis_charts_use_indexed_fields_and_filter_on_click(self):
        for set_name, definition in k.SETS.items():
            for spec, field in ((k.minute_spec(definition["current"]), "minuto_inizio"),
                                (k.category_spec(definition["current"]), "categoria_verifica"),
                                (k.origin_spec(definition["current"]), "provenienza_candidate")):
                text = json.dumps(spec)
                for name in re.findall(r'"field": "(minuto_inizio|registrazione_minuti|seduta_id|categoria_verifica)"', text):
                    self.assertIn(name, es_claim.mappings()["properties"])
                update = spec["signals"][0]["on"][0]["update"]
                self.assertIn(f"match_phrase: {{{field}:", update)
                self.assertIn(k.DATA_VIEW, update)
        # In Vega ogni segno con un nome è anche un insieme di dati: gli stessi nomi rompono il grafico.
        for spec in (k.minute_spec(True), k.category_spec(True), k.origin_spec(True)):
            data, marks = [d["name"] for d in spec["data"]], [m["name"] for m in spec["marks"] if "name" in m]
            self.assertEqual(len(data + marks), len(set(data + marks)), data + marks)
            self.assertLessEqual({m["from"]["data"] for m in spec["marks"] if "from" in m}, set(data))
        # I minuti vengono dalla durata, non dai claim: anche quelli a zero hanno una posizione.
        self.assertIn("sequence(1, datum.durata.value + 1)", json.dumps(k.minute_spec(True)))
        # Tutte le categorie sono elencate: quella con zero claim resta visibile.
        shown = [row["categoria"] for row in k.category_spec(True)["data"][2]["values"]]
        self.assertEqual(shown, list(es_claim.CATEGORIES))

    def test_the_four_indicators_count_documents_with_the_view_flags(self):
        for set_name, definition in k.SETS.items():
            found = []
            for key in ("claim", "candidata", "revisionare", "coda"):
                state = self.by_key["lens", f"{k.PREFIX}-{set_name}-kpi-{key}"]["attributes"]["state"]
                column = state["datasourceStates"]["formBased"]["layers"]["layer1"]["columns"]["valore"]
                self.assertEqual((column["operationType"], column["sourceField"]), ("count", "___records___"))
                found.append((column["label"], column.get("filter", {}).get("query", "")))
            self.assertEqual(found, [
                (definition["metric"], ""), ("Con almeno una fonte candidata", "ha_fonte_candidata: true"),
                ("Da revisionare", "da_revisionare: true"), ("In coda di riesame", "in_coda_di_riesame: true")])

    def test_table_and_controls_use_fields_that_exist_in_the_index(self):
        known = set(es_claim.mappings()["properties"]) | set(k.RUNTIME_FIELDS)
        used = [name for name, _ in k.TABLE_COLUMNS] + [name for name, _, _ in k.CONTROLS]
        self.assertFalse(set(used) - known)
        self.assertLessEqual(k.REQUIRED_FIELDS, set(es_claim.mappings()["properties"]))
        for source in k.RUNTIME_FIELDS.values():
            self.assertFalse(set(re.findall(r"doc\['(\w+)'\]", source)) - set(es_claim.mappings()["properties"]))
        for needed in ("citazione", "seduta_id", "riferimento_fonte", "n_evidenze", "n_tentativi", "stato_revisione"):
            self.assertIn(needed, [name for name, _ in k.TABLE_COLUMNS])

    def test_kibana_reads_the_search_state_from_the_index_and_only_labels_it(self):
        attributes = self.by_key["index-pattern", k.DATA_VIEW]["attributes"]
        scripts = " ".join(item["script"]["source"] for item in json.loads(attributes["runtimeFieldMap"]).values())
        for field in es_claim.SEARCH_STATE_INPUTS + ("stato_ricerca_filtro",):
            if field not in ("esito_proposto",):
                self.assertNotIn(f"doc['{field}']", scripts, "lo stato della ricerca non si ricalcola in Kibana")
        lookup = json.loads(attributes["fieldFormatMap"])["stato_ricerca_filtro"]
        self.assertEqual(lookup["id"], "static_lookup")
        self.assertEqual({e["key"]: e["value"] for e in lookup["params"]["lookupEntries"]}, es_claim.SEARCH_STATE_LABELS)
        for set_name in k.SETS:
            state = self.by_key["lens", f"{k.PREFIX}-{set_name}-distribuzione-ricerca"]["attributes"]["state"]
            columns = state["datasourceStates"]["formBased"]["layers"]["layer1"]["columns"]
            self.assertEqual(columns["gruppo"]["sourceField"], "stato_ricerca_filtro")
        self.assertIn("stato_ricerca_filtro", [name for name, _ in k.TABLE_COLUMNS])
        self.assertIn("stato_ricerca_filtro", [name for name, _, _ in k.CONTROLS])

    def test_no_session_or_claim_is_built_into_the_dashboard(self):
        text = k.EXPORT_FILE.read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"sen_\d|sen_[0-9a-f]{12}|clm_[0-9a-f]", text))
        for item in self.items:
            if item["type"] == "dashboard":
                for control in item["attributes"]["pinned_panels"]["panels"].values():
                    self.assertEqual(control["config"]["selected_options"], [])


if __name__ == "__main__":
    unittest.main()
