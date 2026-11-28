"""Selezione per numero di emendamento e per ripresa ricostruita. Testi costruiti, senza rete."""
import unittest

from workers import antecedente, selezione_fonti as selector, voci


def fact(core, context=(), speaker="ROSSI", acts=(), legislature=None):
    return {"nucleo": core, "contesto": list(context), "contesto_intervento": list(context) if speaker else [],
            "serve_contesto": bool(context), "riferimento": "", "decisione": "", "oggetto": "", "esito": "",
            "atti": list(acts), "richiama_atto": False, "decreto": "", "legislatura": legislature, "seduta": "",
            "parlante": speaker, "data_seduta": "", "commissione": "", "evento": None, "identificativi": {}, "ramo": "",
            "decreto_anno": "", "organo_esterno": ""}


def assess(claim, text, url="https://esempio.it/a"):
    return selector.assess({"url": url, "title": "Pagina", "text": text}, claim)


CORE = ("Passiamo all'emendamento 5.2, su cui la giunta per il bilancio ha espresso un giudizio contrario per le "
        "spese impreviste.")
HEAD = "Esame del disegno di legge: (640) Disposizioni sui mercati rionali. "
SAME = CORE
OTHER = CORE.replace("5.2", "5.7")


class ItemSelectionTest(unittest.TestCase):
    def test_the_passage_on_the_right_item_is_chosen_even_far_from_the_wrong_one(self):
        filler = "La seduta è sospesa. Riprende il dibattito sugli orari. Segue l'elenco degli iscritti a parlare. "
        result = assess(fact(CORE, acts=["640"]), HEAD + OTHER + " " + filler + SAME)
        self.assertTrue(result["accettato"], result["motivo"])
        self.assertIn("5.2", result["brano"])
        self.assertNotIn("5.7", result["brano"])
        self.assertIn("5.2", result["parte_coperta"])

    def test_a_different_number_removes_the_pairing_and_an_absent_one_does_not(self):
        different = assess(fact(CORE, acts=["640"]), HEAD + OTHER)
        self.assertEqual((different["accettato"], different["categoria"]), (False, "incompatibile"), different["motivo"])
        self.assertIn("numero diverso", different["motivo"])
        absent = assess(fact(CORE, acts=["640"]), HEAD + CORE.replace("all'emendamento 5.2, su cui", "alla proposta, su cui"))
        self.assertTrue(absent["accettato"], absent["motivo"])
        self.assertIn("numero assente", absent["parte_non_coperta"])

    def test_with_the_number_absent_no_part_of_that_sentence_is_documented(self):
        claim = fact("Dato il giudizio contrario espresso dalla giunta per le spese impreviste, l'emendamento 5.2 decade.",
                     acts=["640"])
        result = assess(claim, HEAD + "La giunta per il bilancio non ha espresso un giudizio contrario sulle spese "
                        "impreviste e il testo decade.")
        self.assertNotIn("giudizio", result["parte_coperta"], result["parte_coperta"])
        if result["accettato"]:
            self.assertIn("numero assente", result["parte_non_coperta"])

    def test_a_claim_without_its_act_cannot_confirm_that_the_item_is_the_same(self):
        result = assess(fact(CORE), HEAD + SAME)
        self.assertTrue(result["accettato"], result["motivo"])
        self.assertEqual(result["parte_coperta"], "", result["parte_coperta"])
        self.assertIn("atto non confermato", result["parte_non_coperta"])

    def test_another_legislature_is_another_act_even_without_the_act_number(self):
        result = assess(fact(CORE, legislature=19), SAME, url="https://esempio.it/show?leg=17&id=1")
        self.assertFalse(result["accettato"], result["motivo"])

    def test_the_number_binds_the_whole_sentence_of_the_claim(self):
        claim = fact("Dato il giudizio contrario espresso dalla giunta per le spese impreviste, l'emendamento 5.2 decade.",
                     acts=["640"])
        result = assess(claim, HEAD + "Dato il giudizio contrario espresso dalla giunta per le spese impreviste, "
                        "l'emendamento 5.7 decade.")
        self.assertFalse(result["accettato"], result["motivo"])

    def test_numbers_are_not_confused_with_amounts_or_longer_numbers(self):
        self.assertEqual(voci.claimed("Per i mercati servono 5.2 milioni."), [])
        self.assertEqual(voci.claimed("L'emendamento 5.2 costa 3.4 milioni."), ["5.2"])
        self.assertEqual(voci.status("L'emendamento 5.20 è ritirato.", ["5.2"])[0], "diverso")


class RebuiltReferenceTest(unittest.TestCase):
    CONTEXT = ["È stato il Comune di Ancona a mettere fine ai ritardi nella raccolta dei rifiuti ingombranti."]
    CORE = "Lo ha fatto con il nuovo appalto, senza aumentare la tariffa pagata dalle famiglie."

    def test_a_unique_antecedent_retrieves_the_explicit_sentence(self):
        result = assess(fact(self.CORE, self.CONTEXT),
                        "È stato il Comune di Ancona a mettere fine ai ritardi nella raccolta dei rifiuti ingombranti.")
        self.assertTrue(result["accettato"], result["motivo"])
        self.assertIn("attribuzione: Comune di Ancona", result["parte_coperta"])

    def test_a_similar_fact_with_another_name_in_the_object_is_not_the_same_fact(self):
        context = ["È stato il Comune di Ancona a mettere fine ai ritardi causati dall'appalto Verdi nella raccolta "
                   "dei rifiuti ingombranti."]
        sentence = ("Il Comune di Ancona ha messo fine ai ritardi causati dall'appalto {} nella raccolta dei rifiuti "
                    "ingombranti con il nuovo appalto, senza aumentare la tariffa pagata dalle famiglie.")
        same = assess(fact(self.CORE, context), sentence.format("Verdi"))
        self.assertIn("riferimento:", same["parte_coperta"], same["motivo"])
        other = assess(fact(self.CORE, context), sentence.format("Neri"))
        self.assertNotIn("riferimento:", other["parte_coperta"], other["parte_coperta"])
        self.assertNotIn("attribuzione:", other["parte_coperta"], other["parte_coperta"])

    def test_two_possible_actions_or_an_unknown_speaker_rebuild_nothing(self):
        two = self.CONTEXT + ["Ha anche voluto chiudere il vecchio deposito comunale."]
        self.assertFalse(antecedente.reconstruct(fact(self.CORE, two)).get("pattern"))
        self.assertIsNone(antecedente.reconstruct(fact(self.CORE, self.CONTEXT, speaker="")))

    def test_the_general_threshold_still_applies_to_an_unrelated_page(self):
        result = assess(fact(self.CORE, self.CONTEXT),
                        "Il Comune di Ancona ha messo fine alle polemiche sulla raccolta differenziata.")
        self.assertFalse(result["accettato"], result["motivo"])


if __name__ == "__main__":
    unittest.main()
