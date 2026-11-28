"""Ripresa degli elenchi, con dati inventati."""
import json
import unittest

from workers import affermazioni, selezione_fonti
from workers import ripresa_elenchi as r

LIMITS = r.Limits(documents=3, openings=6, per_url=2)
ENTRIES = affermazioni.person_list(
    "Sono rimasti feriti: Aldo Verdini, 31 anni, a Cuneo; Bruno Salvetti, 52 anni, a Matera; "
    "Carlo Ferrero, 44 anni, a Rovigo; Dario Pellis, 28 anni, a Enna; Elio Martorana, 60 anni, a Lecco; "
    "Furio Candiani, 39 anni, a Fermo; Gino Albertoni, 47 anni, a Siena."
)[1]
TOPIC = "Sono rimasti feriti nel periodo dal 3 al 9 marzo, incidenti in cantiere"
BLOCK = "SearchServiceError: Documento illeggibile: pagina di blocco, errore o richiesta di JavaScript"


def entry(url, state, reason="", **extra):
    return {"url": url, "stato": state, "motivo": reason, **extra}


def search(attempt_id, numbers, log, outcome="nessuna_evidenza_pertinente", strategy=None):
    query = "; ".join(affermazioni.entry_query_text(ENTRIES[n - 1]) for n in numbers) + " — " + TOPIC
    return {"attempt_id": attempt_id, "strategia": strategy or "elenco_voci_" + "_".join(map(str, numbers)),
            "query": query, "outcome": outcome, "risultati": json.dumps(log)}


def evidence(url, voices, passage, relation="candidata"):
    return {"url": url, "voci_elenco": json.dumps(voices), "relazione": relation, "copertura": "parziale",
            "brano_pertinente": passage, "elementi_trovati": json.dumps(["evento: nel brano compaiono «cantiere»"])}


# La forma lasciata da una ricerca reale: due pagine di blocco, un documento fuori tema, due URL mai aperti.
SAVED = search("att_1", [1, 2, 3], [
    entry("u1", "errore_recupero", BLOCK), entry("u2", "errore_recupero", BLOCK), entry("u3", "scartato"),
    entry("u4", "oltre_limite"), entry("u5", "oltre_limite"),
])


def plan(searches, found=(), skip=()):
    return r.plan(ENTRIES, TOPIC, searches, list(found), LIMITS, 5, 390, skip)


class OpeningTest(unittest.TestCase):
    def test_unread_results_of_a_saved_search_can_be_opened_and_block_pages_cannot(self):
        log = json.loads(SAVED["risultati"])
        self.assertEqual([log[i]["url"] for i in r.openable(log, LIMITS)], ["u4", "u5"])

    def test_a_temporary_error_is_retried_once_and_after_never_opened_results(self):
        log = [entry("a", "errore_recupero", "HTTP 503"), entry("b", "oltre_limite")]
        self.assertEqual(r.openable(log, LIMITS), [1, 0])
        log[0]["aperture"] = 2
        self.assertEqual(r.openable(log, LIMITS), [1])

    def test_an_interrupted_opening_is_counted(self):
        log = [entry("a", "apertura_in_corso", "apertura avviata e non conclusa", aperture=1)]
        self.assertEqual(r.openable(log, LIMITS), [0])
        log[0]["aperture"] = 2
        self.assertEqual(r.openable(log, LIMITS), [])

    def test_limits_on_documents_read_and_total_openings(self):
        full = [entry(c, "scartato") for c in "abc"] + [entry("d", "oltre_limite")]
        self.assertEqual(r.openable(full, LIMITS), [])
        spent = [entry(c, "errore_recupero", "HTTP 503", aperture=2) for c in "abc"] + [entry("d", "oltre_limite")]
        self.assertEqual(r.openable(spent, LIMITS), [])

    def test_blocked_or_already_read_urls_are_known_to_the_whole_claim(self):
        other = search("att_2", [4], [entry("a", "errore_recupero", BLOCK), entry("b", "scartato"),
                                      entry("c", "errore_recupero", "HTTP 503", aperture=1)])
        known = r.known_urls([other], "att_3", LIMITS)
        self.assertEqual(set(known), {"a", "b"})
        self.assertEqual(known["b"], {"letto_in": "att_2"})
        self.assertEqual(r.known_urls([other], "att_2", LIMITS), {})


class QueueTest(unittest.TestCase):
    def test_paid_results_come_first_then_every_entry_then_alternatives(self):
        queue = plan([SAVED])
        self.assertEqual([a["tipo"] for a in queue],
                         ["apri_salvati", "prima_ricerca", "prima_ricerca", "ricerca_alternativa", "ricerca_alternativa"])
        self.assertEqual((queue[0]["url"], queue[0]["chiamate"]), (["u4", "u5"], 0))
        self.assertEqual([n for a in queue[1:3] for n in a["voci"]], [4, 5, 6, 7])
        self.assertEqual(sum(a["chiamate"] for a in queue), 4)  # 1 ricerca già fatta + 4 = limite di 5

    def test_an_alternative_is_a_single_entry_with_the_event_and_is_not_the_same_query(self):
        action = next(a for a in plan([SAVED]) if a["tipo"] == "ricerca_alternativa")
        self.assertEqual(action["voci"], [1])
        self.assertTrue(action["query"].startswith(TOPIC))
        self.assertIn("Aldo Verdini, 31 anni, a Cuneo", action["query"])
        self.assertNotIn("Salvetti", action["query"])

    def test_a_useful_source_removes_the_entry_from_alternatives_but_identity_stays_open(self):
        found = [evidence("x", [1], "Un operaio di 31 anni è rimasto ferito in un cantiere a Cuneo.")]
        queue = plan([SAVED], found)
        self.assertNotIn(1, [n for a in queue if a["tipo"] == "ricerca_alternativa" for n in a["voci"]])
        item = r.coverage(ENTRIES, TOPIC, [SAVED], [SAVED], found, LIMITS, 5, 390)[0]
        self.assertEqual((item["riscontro"], item["identita"]), ("fonte da leggere", "da accertare"))
        self.assertEqual(item["fonti"][0]["documentati"], {
            "nome": False, "eta": ["31 anni"], "luogo": ["Cuneo"], "evento": "nel brano compaiono «cantiere»"})

    def test_a_passage_fitting_several_entries_without_a_name_is_not_a_useful_source(self):
        found = [evidence("x", [1, 2], "Due operai sono rimasti feriti.")]
        items = r.coverage(ENTRIES, TOPIC, [SAVED], [SAVED], found, LIMITS, 5, 390)
        self.assertEqual([i["riscontro"] for i in items[:2]], ["nessuno", "nessuno"])
        self.assertEqual(plan([SAVED], found)[0]["tipo"], "apri_salvati")

    def test_searched_is_only_about_the_attempt(self):
        item = r.coverage(ENTRIES, TOPIC, [SAVED], [SAVED], [], LIMITS, 5, 390)[0]
        self.assertEqual((item["stato"], item["riscontro"], len(item["documenti_letti"])), ("cercata", "nessuno", 1))
        self.assertEqual([u["url"] for u in item["url_non_aperti"]], ["u4", "u5"])
        self.assertTrue(all(not u["riprovabile"] for u in item["url_non_leggibili"]))
        self.assertIn("senza chiamate", item["prossima_azione"])

    def test_an_already_reopened_search_is_not_proposed_again_in_the_same_run(self):
        self.assertEqual(plan([SAVED], skip=["att_1"])[0]["tipo"], "prima_ricerca")

    def test_when_strategies_end_each_entry_says_why(self):
        done = [search(f"att_{i}", numbers, [entry(f"d{i}", "scartato")]) for i, numbers in
                enumerate([[1, 2, 3], [4, 5, 6], [7]])]
        done += [search(f"att_a{n}", [n], [entry(f"a{n}", "scartato")], strategy=f"alternativa_voce_{n}") for n in (1, 2)]
        self.assertEqual(plan(done), [])
        items = r.coverage(ENTRIES, TOPIC, done, done, [], LIMITS, 5, 390)
        self.assertIn("formulazione alternativa già eseguita", items[0]["motivo_senza_riscontro"])
        self.assertIn("limite di 5 ricerche", items[2]["motivo_senza_riscontro"])
        self.assertTrue(all(i["prossima_azione"] == "nessuna azione disponibile" for i in items))

    def test_entries_waiting_behind_others_are_not_called_exhausted(self):
        done = [search("att_1", [1, 2, 3], []), search("att_2", [4, 5, 6], [])]
        item = r.coverage(ENTRIES, TOPIC, done, done, [], LIMITS, 5, 390)[5]
        self.assertIn("vanno prima alle voci", item["prossima_azione"])
        self.assertIn("previste per altre voci", item["motivo_senza_riscontro"])

    def test_without_the_event_in_the_text_there_is_no_alternative(self):
        self.assertEqual(r.alternative_query(ENTRIES[0], "", 390), "")


class NamesakeTest(unittest.TestCase):
    ENTRY = ENTRIES[0]

    def test_same_name_with_another_age_is_a_namesake(self):
        self.assertEqual(selezione_fonti.age_conflict(self.ENTRY, "Aldo Verdini, 67 anni, è rimasto ferito."), "67")
        self.assertEqual(selezione_fonti.age_conflict(self.ENTRY, "Ferito il 67enne Aldo Verdini."), "67")

    def test_matching_missing_or_unrelated_ages_are_not_conflicts(self):
        for passage in (
            "Aldo Verdini, 31 anni, è rimasto ferito.",
            "Il 31enne Aldo Verdini è rimasto ferito.",
            "Aldo Verdini è rimasto ferito in cantiere.",
            "Aldo Verdini lavorava lì da 12 anni.",
            "Aldo Verdini è rimasto ferito. Il collega, 67 anni, ha dato l'allarme.",
        ):
            self.assertEqual(selezione_fonti.age_conflict(self.ENTRY, passage), "", passage)

    def test_the_selector_does_not_link_a_namesake_to_the_entry(self):
        text = ("Incidente in cantiere nel mese di marzo: Aldo Verdini, 67 anni, è rimasto ferito mentre lavorava in "
                "un cantiere. I soccorsi sono arrivati dopo pochi minuti.")
        fact = {"tipo": "altro", "frase": "Sono rimasti feriti: " + "; ".join(e["testo"] for e in ENTRIES),
                "contesto": ["Incidenti in cantiere nel periodo dal 3 al 9 marzo."]}
        result = selezione_fonti._assess_list(
            selezione_fonti.Document({"url": "https://x.example", "text": text}), fact, "Sono rimasti feriti", ENTRIES)
        self.assertEqual((result["accettato"], result["categoria"], result["voci"]), (False, "incompatibile", []))
        self.assertIn("omonimo", result["motivo"])


if __name__ == "__main__":
    unittest.main()
