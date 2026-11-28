"""Copertura: che cosa il brano documenta e che cosa resta aperto. Testi costruiti, senza rete."""
import unittest

from workers import selezione_fonti as selector


def fact(core, context=(), speaker="ROSSI"):
    return {"nucleo": core, "contesto": list(context), "serve_contesto": bool(context), "riferimento": "",
            "decisione": "", "oggetto": "", "esito": "", "atti": [], "richiama_atto": False, "decreto": "",
            "legislatura": None, "seduta": "", "parlante": speaker, "data_seduta": "", "commissione": "",
            "evento": None, "identificativi": {}, "ramo": "", "decreto_anno": "", "organo_esterno": ""}


def assess(claim, text):
    return selector.assess({"url": "https://esempio.it/a", "title": "Pagina", "text": text}, claim)


# Un'affermazione con una ripresa: chi agisce è detto nella frase precedente.
LAW = fact(
    "Lo ha fatto con la legge 3 marzo 2021, n. 17, la cosiddetta legge sul servizio idrico.",
    ["Ricordo che è stato questo Governo a mettere fine ai disastri causati dalle concessioni private "
     "dell'acquedotto, con la proroga delle tariffe."],
)
MEASURE = ("mettere fine ai disastri causati dalle concessioni private dell'acquedotto e dalle tariffe con la "
           "legge 3 marzo 2021, n. 17, sul servizio idrico.")


class AttributionCoverageTest(unittest.TestCase):
    def check(self, sentence):
        result = assess(LAW, sentence)
        self.assertTrue(result["accettato"], result["motivo"])
        return result

    def assert_open(self, result):
        self.assertNotIn("attribuzione:", result["parte_coperta"], result["parte_coperta"])
        self.assertIn("attribuzione: che sia stato «Governo»", result["parte_non_coperta"])
        self.assertEqual(result["copertura"], "parziale")

    def assert_documented(self, result, sentence):
        self.assertIn("attribuzione: Governo ha compiuto l'azione", result["parte_coperta"], result["motivo"])
        self.assertNotIn("attribuzione: che sia stato", result["parte_non_coperta"])
        proofs = [line for line in result["elementi_trovati"] if line.startswith("documentato — attribuzione")]
        self.assertEqual(len(proofs), 1, result["elementi_trovati"])
        self.assertIn(sentence.rstrip("."), proofs[0])

    def test_a_source_that_describes_the_measure_but_not_its_author_leaves_attribution_open(self):
        result = self.check("È la norma che permette di " + MEASURE)
        self.assert_open(result)
        self.assertIn("il brano non dice chi l'abbia fatto", result["parte_non_coperta"])
        self.assertIn("riferimento:", result["parte_coperta"])  # l'effetto invece è nel brano

    def test_an_explicit_attribution_to_the_right_subject_is_recognised(self):
        for sentence in ("È stato il Governo Neri a " + MEASURE,
                         "Il Governo ha messo fine ai disastri causati dalle concessioni private dell'acquedotto e "
                         "dalle tariffe con la legge 3 marzo 2021, n. 17, sul servizio idrico."):
            result = self.check(sentence)
            self.assert_documented(result, sentence)
            # «questo Governo»: quale governo sia va controllato anche quando l'attribuzione c'è.
            self.assertIn("identità", result["parte_non_coperta"])

    def test_naming_the_subject_is_not_attributing_the_action(self):
        for text in ("Il Governo ha commentato in conferenza stampa. È la norma che permette di " + MEASURE,
                     "L'opposizione contro il Governo ha messo fine ai disastri causati dalle concessioni private "
                     "dell'acquedotto e dalle tariffe con la legge 3 marzo 2021, n. 17, sul servizio idrico."):
            self.assert_open(self.check(text))

    def test_promised_denied_or_unconfirmed_actions_do_not_close_the_attribution(self):
        tail = (" ai disastri causati dalle concessioni private dell'acquedotto e dalle tariffe con la legge "
                "3 marzo 2021, n. 17, sul servizio idrico.")
        for text in ("Il Governo ha promesso di mettere fine" + tail,
                     "Il Governo non ha messo fine" + tail,
                     "Secondo alcuni il Governo avrebbe messo fine" + tail):
            self.assert_open(self.check(text))

    def test_a_promise_or_a_denial_does_not_document_the_effect_either(self):
        tail = (" ai disastri causati dalle concessioni private dell'acquedotto e dalle tariffe con la legge "
                "3 marzo 2021, n. 17, sul servizio idrico.")
        for text in ("Il Governo ha promesso di mettere fine" + tail, "La legge non ha messo fine" + tail):
            result = self.check(text)
            self.assertNotIn("riferimento:", result["parte_coperta"], text)
            self.assertIn("riferimento:", result["parte_non_coperta"], text)

    def test_the_same_verb_on_something_else_closes_neither_reference_nor_attribution(self):
        # Parole del resto del claim e poche parole della misura non fanno di un altro fatto quello richiamato.
        claim = fact(LAW["nucleo"][:-1] + ", nella convinzione che il gestore debba garantire acqua pubblica ai cittadini.",
                     LAW["contesto"])
        text = ("La legge 3 marzo 2021, n. 17, sul servizio idrico nasce dalla convinzione che il gestore debba "
                "garantire acqua pubblica ai cittadini. Il Governo ha messo fine alle polemiche con il gestore "
                "sulle tariffe dell'acqua pubblica per i cittadini.")
        result = assess(claim, text)
        self.assertTrue(result["accettato"], result["motivo"])
        self.assertNotIn("riferimento:", result["parte_coperta"])
        self.assertNotIn("attribuzione:", result["parte_coperta"])

    def test_the_same_action_given_to_someone_else_is_reported(self):
        result = self.check("È stato il Parlamento a " + MEASURE)
        self.assert_open(result)
        self.assertIn("attribuisce l'azione a «Parlamento»", result["parte_non_coperta"])

    def test_the_reference_stays_open_when_the_passage_only_names_the_act(self):
        result = self.check("La legge 3 marzo 2021, n. 17, sul servizio idrico fissa i parametri delle tariffe.")
        self.assert_open(result)
        self.assertIn("riferimento: ciò a cui rimanda «Lo ha fatto»", result["parte_non_coperta"])

    def test_act_number_and_date_must_be_in_the_passage(self):
        result = self.check("La cosiddetta legge sul servizio idrico fissa i parametri delle tariffe.")
        self.assertIn("estremi:", result["parte_non_coperta"])
        self.assertNotIn("n. 17", result["parte_coperta"])


class OtherSubjectsTest(unittest.TestCase):
    """Lo stesso criterio con un soggetto che non è il Governo, all'attivo, al passivo e per una proposta."""

    CLAIM = fact("La Regione Umbria ha approvato il piano per le piscine comunali.")

    def test_active_and_passive_attributions_are_recognised(self):
        for text in ("La Regione Umbria ha approvato il piano per le piscine comunali.",
                     "Il piano per le piscine comunali è stato approvato dalla Regione Umbria."):
            result = assess(self.CLAIM, text)
            self.assertIn("attribuzione: Regione Umbria ha compiuto", result["parte_coperta"], result["motivo"])

    def test_a_passive_without_an_agent_leaves_it_open_even_with_the_subject_next_door(self):
        for text in ("Il piano per le piscine comunali è stato approvato.",
                     "La Regione Umbria. Il piano per le piscine comunali è stato approvato."):
            result = assess(self.CLAIM, text)
            if result["accettato"]:
                self.assertNotIn("attribuzione: Regione Umbria", result["parte_coperta"], text)
                self.assertIn("attribuzione: che sia stato «Regione Umbria»", result["parte_non_coperta"], text)

    def test_the_opposite_action_does_not_document_the_content(self):
        claim = fact("Il sindaco ha chiuso le piscine comunali del quartiere.")
        result = assess(claim, "Il sindaco ha riaperto le piscine comunali del quartiere.")
        self.assertNotIn("chiuso", result["parte_coperta"])

    def test_a_passage_about_another_numbered_item_documents_neither_part(self):
        claim = fact("Passiamo alla votazione sull'emendamento 7.3, su cui la giunta ha espresso un giudizio negativo.")
        other = assess(claim, "Passiamo alla votazione sull'emendamento 7.1, su cui la giunta ha espresso un giudizio negativo.")
        if other["accettato"]:
            self.assertEqual(other["parte_coperta"], "", other["parte_coperta"])
            self.assertIn("non riporta emendamento 7.3, a cui questa parte si riferisce", other["parte_non_coperta"])
        # «Stesso atto»: il claim lo indica e il testo lo intesta.
        same = assess({**claim, "atti": ["415"]}, "Esame del disegno di legge: (415) Norme sui giardini pubblici. "
                      "Passiamo alla votazione sull'emendamento 7.3, su cui la giunta ha espresso un giudizio negativo.")
        self.assertIn("giudizio negativo", same["parte_coperta"], same["motivo"])

    def test_every_number_of_a_list_of_items_is_required(self):
        claim = fact("Gli emendamenti 7.3, 7.4 e 7.5 sulle piscine comunali sono stati ritirati.")
        result = assess(claim, "Gli emendamenti 7.3 sulle piscine comunali sono stati ritirati.")
        self.assertNotIn("7.5", result["parte_coperta"])

    def test_a_denied_action_does_not_document_the_content(self):
        claim = fact("Il sindaco ha chiuso le piscine comunali del quartiere.")
        result = assess(claim, "Il sindaco non ha chiuso le piscine comunali del quartiere.")
        self.assertNotIn("chiuso", result["parte_coperta"])

    def test_a_verb_whose_forms_are_unknown_does_not_reopen_the_content(self):
        claim = fact("La giunta ha espresso un giudizio negativo sulle piscine comunali del quartiere.")
        result = assess(claim, "La giunta esprime un giudizio negativo sulle piscine comunali del quartiere.")
        self.assertIn("giudizio negativo", result["parte_coperta"], result["motivo"])
        self.assertIn("attribuzione:", result["parte_non_coperta"])

    def test_an_unidentified_author_cannot_be_documented(self):
        claim = fact("Il sindaco ha chiuso le piscine comunali del quartiere.")
        result = assess(claim, "Il sindaco ha chiuso le piscine comunali del quartiere.")
        self.assertTrue(result["accettato"], result["motivo"])
        self.assertIn("attribuzione: chi ha compiuto l'azione", result["parte_non_coperta"])

    def test_a_claim_without_an_author_gets_no_attribution_line(self):
        result = assess(fact("Le piscine comunali del quartiere sono chiuse da due anni."),
                        "Le piscine comunali del quartiere sono chiuse da due anni.")
        self.assertNotIn("attribuzione", result["parte_coperta"] + result["parte_non_coperta"])

    def test_a_discarded_passage_documents_nothing(self):
        result = assess(self.CLAIM, "La biblioteca comunale riapre dopo i lavori con un nuovo orario estivo.")
        self.assertFalse(result["accettato"])
        self.assertEqual(result["parte_coperta"], "")


if __name__ == "__main__":
    unittest.main()
