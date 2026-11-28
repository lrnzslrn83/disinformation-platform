"""Soggetto, azione e oggetto del fatto: argomenti e soggetti diversi da quelli usati per trovare il problema."""
import json
import unittest
from pathlib import Path

from workers import fatto_cercato, selezione_fonti as selector

FILLER = ("La pagina raccoglie notizie, comunicati e approfondimenti sulla vita pubblica del territorio. "
          "Gli aggiornamenti sono curati dalla redazione e pubblicati ogni settimana per i lettori. ")


def page(text, url="https://esempio.invalid/notizia"):
    return {"url": url, "title": "", "text": FILLER + text + " " + FILLER, "page_texts": [], "content_type": "text/html"}


def fact(core, context=(), speaker="BIANCHI"):
    return {"nucleo": core, "contesto": list(context), "serve_contesto": bool(context), "decisione": "", "atti": [],
            "riferimento": "", "richiama_atto": False, "parlante": speaker}


PRO_CORE = "Questa è la prima maggioranza che davvero l'ha fatto, e questo Governo ne è fiero."
PRO_CONTEXT = ["Per anni in tanti hanno promesso di introdurre il salario minimo."]
LIST_CORE = "300 milioni per le borse di studio agli universitari fuori sede."
LIST_CONTEXT = ["Italia Viva propone un fondo per gli affitti.", "Bella trovata."]
REGION_CORE = "La Regione Lombardia ha stanziato 5 milioni per le palestre scolastiche."


class ReferenceTest(unittest.TestCase):
    def test_a_single_antecedent_gives_the_action_and_the_object(self):
        frame = fatto_cercato.build_frame(fact(PRO_CORE, PRO_CONTEXT))
        self.assertEqual((frame["percorso"], frame["azione"], frame["oggetto"]), ("riferimento", "introdurre", ["salario", "minimo"]))
        self.assertEqual(frame["soggetto"]["nome"], "Governo")
        self.assertTrue(frame["primato"])

    def test_more_plausible_antecedents_stay_ambiguous(self):
        frame = fatto_cercato.build_frame(fact(
            "Questo Governo l'ha fatto.", ["Volevano chiudere gli sportelli postali e ridurre i treni regionali.",
                                           "Qualcuno chiedeva di aumentare i pedaggi autostradali."]))
        self.assertIsNone(frame["riferimento"])
        self.assertGreaterEqual(len(frame["ambiguo"]), 2)
        result = selector.assess(page("Il Governo ha ridotto i treni regionali."), fact(
            "Questo Governo l'ha fatto.", ["Volevano chiudere gli sportelli postali.", "O ridurre i treni regionali."]))
        self.assertTrue(any("ambiguo" in item for item in result["elementi_mancanti"]) or not result["accettato"])

    def test_the_passage_links_actor_action_and_object_and_leaves_primacy_open(self):
        text = ("Ieri il governo ha introdotto il salario minimo per i lavoratori dipendenti, fino a 9 euro l'ora, "
                "a partire dal 2031.")
        result = selector.assess(page(text), fact(PRO_CORE, PRO_CONTEXT))
        self.assertTrue(result["accettato"], result["motivo"])
        self.assertEqual(result["copertura"], "parziale")
        self.assertIn("introdurre il salario minimo", result["parte_coperta"])
        self.assertIn("primato", result["parte_non_coperta"])
        self.assertNotIn("decorrenza", result["parte_non_coperta"])
        self.assertTrue(any("fino a 9 euro" in item for item in result["elementi_trovati"]))

    def test_a_promise_or_a_denial_does_not_document_a_done_action(self):
        for text in ("Il governo ha promesso di introdurre il salario minimo entro la fine del mandato.",
                     "Il governo non ha introdotto il salario minimo, nonostante le richieste."):
            result = selector.assess(page(text), fact(PRO_CORE, PRO_CONTEXT))
            self.assertFalse(result["accettato"], text)
            self.assertIn("promessa, proposta", result["motivo"])

    def test_scattered_words_are_not_enough(self):
        text = ("Il governo ha introdotto nuove regole sui concorsi. Il dibattito sul salario resta aperto. "
                "Il numero minimo di firme non è cambiato.")
        self.assertFalse(selector.assess(page(text), fact(PRO_CORE, PRO_CONTEXT))["accettato"])

    def test_the_done_action_wins_over_an_earlier_unkept_promise(self):
        text = ("L'opposizione promise senza realizzarla l'introduzione del salario minimo nel 2020. " + FILLER +
                "Oggi il Consiglio dei ministri ha introdotto il salario minimo.")
        result = selector.assess(page(text), fact(PRO_CORE, PRO_CONTEXT))
        self.assertTrue(result["accettato"], result["motivo"])
        self.assertIn("Consiglio dei ministri ha introdotto", result["frase_pertinente"])


class AttributionTest(unittest.TestCase):
    def test_the_speaker_is_not_the_actor_of_the_claim(self):
        frame = fatto_cercato.build_frame(fact(LIST_CORE, LIST_CONTEXT, speaker="VERDI"))
        self.assertEqual((frame["soggetto"]["nome"], frame["soggetto"]["origine"]), ("Italia Viva", "contesto"))
        lines = " ".join(fatto_cercato.describe(frame, "VERDI"))
        self.assertIn("chi pronuncia la frase è VERDI", lines)

    def test_two_actors_in_the_context_stay_ambiguous(self):
        frame = fatto_cercato.build_frame(fact(LIST_CORE, ["Italia Viva propone un fondo.", "Forza Italia vuole un bonus."]))
        self.assertIsNone(frame["soggetto"])
        self.assertEqual(len(frame["ambiguo"]), 2)

    def test_a_proposal_attributed_to_someone_else_is_incompatible(self):
        text = ("Il Partito Democratico propone un fondo da 300 milioni per le borse di studio e gli affitti degli "
                "universitari fuori sede.")
        result = selector.assess(page(text), fact(LIST_CORE, LIST_CONTEXT))
        self.assertEqual(result["categoria"], "incompatibile", result["motivo"])
        self.assertIn("Partito Democratico", result["motivo"])

    def test_both_actors_named_but_only_one_does_the_action(self):
        wrong = ("Il Comune di Brescia ha stanziato 5 milioni per le palestre scolastiche; alla presentazione era "
                 "presente anche un delegato della Regione Lombardia.")
        result = selector.assess(page(wrong), fact(REGION_CORE))
        self.assertEqual(result["categoria"], "incompatibile", result["motivo"])
        right = ("La Regione Lombardia ha stanziato 5 milioni per le palestre scolastiche, come chiedeva il Comune di "
                 "Brescia.")
        result = selector.assess(page(right), fact(REGION_CORE))
        self.assertTrue(result["accettato"], result["motivo"])
        self.assertIn("Regione Lombardia", result["parte_coperta"])

    def test_the_right_passage_is_chosen_among_several_events(self):
        text = ("Il Comune di Brescia ha stanziato 2 milioni per le palestre scolastiche. " + FILLER +
                "La Regione Lombardia ha stanziato 5 milioni per le palestre scolastiche.")
        result = selector.assess(page(text), fact(REGION_CORE))
        self.assertTrue(result["accettato"], result["motivo"])
        self.assertIn("Regione Lombardia ha stanziato", result["frase_pertinente"])

    def test_a_missing_figure_is_reported_as_still_to_verify(self):
        result = selector.assess(page("La Regione Lombardia ha stanziato risorse per le palestre scolastiche."),
                                 fact(REGION_CORE))
        self.assertTrue(result["accettato"], result["motivo"])
        self.assertEqual(result["copertura"], "parziale")
        self.assertIn("cifra: 5 milioni", result["parte_non_coperta"])

    def test_an_acronym_counts_only_when_the_text_identifies_it(self):
        claim = fact(LIST_CORE, ["Unione Studenti Fuori Sede propone un fondo per gli affitti.", "Bene."])
        defined = ("L'Unione Studenti Fuori Sede (USFS) è nata nel 2019. " + FILLER +
                   "USFS propone un fondo di 300 milioni per borse di studio e affitti degli universitari.")
        self.assertTrue(selector.assess(page(defined), claim)["accettato"])
        undefined = "USFS propone un fondo di 300 milioni per borse di studio e affitti degli universitari."
        self.assertFalse(selector.assess(page(undefined), claim)["accettato"])

    def test_a_reporting_verb_does_not_make_someone_the_author(self):
        mentions = fatto_cercato.agent_mentions("Il Governo ha approvato il piano, criticato da Italia Viva.")
        self.assertEqual([m["nome"] for m in mentions], ["Governo"])
        mentions = fatto_cercato.agent_mentions("Il Piano per la Casa, predisposto dal Ministero, vale 2 miliardi.")
        self.assertEqual([m["nome"] for m in mentions], ["Ministero"])
        mentions = fatto_cercato.agent_mentions("Il testo, approvato in prima lettura dalla Regione Umbria, torna in aula.")
        self.assertEqual([m["nome"] for m in mentions], ["Regione Umbria"])

    def test_a_government_action_in_an_act_that_names_no_government_stays_readable(self):
        text = "Il decreto stanzia 40 milioni per il trasporto scolastico nei comuni montani."
        result = selector.assess(page(text), fact("Il Governo ha stanziato 40 milioni per il trasporto scolastico nei comuni montani."))
        self.assertTrue(result["accettato"], result["motivo"])


class SubjectLimitsTest(unittest.TestCase):
    """Forme che non identificano chi compie l'azione: nessun legame da imporre, decide il confronto di prima."""

    def path_of(self, core, context=()):
        frame = fatto_cercato.build_frame(fact(core, context))
        return frame["percorso"], frame["soggetto"]

    def test_an_indefinite_or_bare_collective_noun_is_not_a_subject(self):
        for core in ("Segnalo le modifiche che diverse Associazioni hanno presentato sulle piscine comunali.",
                     "Il Comitato ha proposto un calendario per le piscine comunali.",
                     "Alcuni Sindaci hanno chiesto il ripristino delle guardie mediche."):
            self.assertEqual(self.path_of(core), ("", None), core)

    def test_a_participle_that_qualifies_a_noun_is_not_the_claimed_action(self):
        for core in ("Ora esaminiamo gli articoli, nella versione approvata dalla Regione Umbria.",
                     "Disposizioni in materia di turismo (Approvato dalla Provincia Autonoma) (Relazione scritta)."):
            self.assertEqual(self.path_of(core), ("", None), core)

    def test_a_passive_with_its_auxiliary_still_names_the_actor(self):
        frame = fatto_cercato.build_frame(fact("Il piano per le piscine è stato approvato dalla Regione Umbria."))
        self.assertEqual(frame["soggetto"]["nome"], "Regione Umbria")

    def test_the_object_must_follow_the_verb_not_a_later_clause(self):
        frame = fatto_cercato.build_frame(fact("Sono richieste che Italia Viva ha presentato e che riguardano le piscine."))
        self.assertEqual(frame["percorso"], "")


class MagnitudeTest(unittest.TestCase):
    CORE = "Sono migliaia i lavoratori che lasciano le fabbriche, un mondo che tramonta."

    def test_people_figures_and_the_noun_of_the_action_answer_a_claim_without_digits(self):
        text = ("Le fabbriche della valle si sono svuotate. Si stima l'abbandono del posto da parte di 12 mila "
                "lavoratori in pochi anni.")
        result = selector.assess(page(text), fact(self.CORE))
        self.assertTrue(result["accettato"], result["motivo"])
        self.assertIn("12 mila lavoratori", result["brano"])
        self.assertIn("un mondo che tramonta", result["parte_non_coperta"])

    def test_the_same_people_doing_something_else_do_not_answer_it(self):
        text = "Davanti alle fabbriche 12 mila lavoratori hanno scioperato per il rinnovo del contratto."
        self.assertFalse(selector.assess(page(text), fact(self.CORE))["accettato"])


class NotebookTest(unittest.TestCase):
    def test_the_notebook_passes_the_speaker_separately(self):
        cells = json.loads((Path(__file__).parents[1] / "notebooks" / "fact_checking_senato.ipynb").read_text(encoding="utf-8"))["cells"]
        self.assertIn('"parlante": str(claim.get("oratore") or claim.get("parlante") or ""),', "".join(cells[8]["source"]))

    def test_the_version_changed_so_saved_results_are_reviewed(self):
        self.assertEqual(selector.SELECTOR_VERSION, "9")


if __name__ == "__main__":
    unittest.main()
