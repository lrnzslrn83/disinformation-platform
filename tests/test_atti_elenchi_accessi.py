"""Eventi di un atto, elenchi di persone, nomi propri, pagine senza contenuto e fonti decisive.

Documenti sintetici con atti, numeri e nomi diversi da quelli delle sedute usate nelle verifiche.
Eseguire dalla radice del repository:  python -m unittest discover -s tests
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.dont_write_bytecode = True

from workers import selezione_fonti as selector  # noqa: E402

from test_selezione_fonti import FILLER, RECORD, act, fact, page, vote, voted  # noqa: E402

TITLE = "disposizioni urgenti per la manutenzione straordinaria dei porti turistici e delle banchine commerciali"
CLAIM = (f"Comunico che è stato trasmesso dal Senato il seguente disegno di legge: «Conversione in legge del "
         f"decreto-legge 3 aprile 2031, n. 41, recante {TITLE}» (C. 5120).")


def event_fact(core=CLAIM):
    identifiers = {}
    for _, kind, number in selector.act_identifiers(selector.fold(core)):
        identifiers.setdefault(kind, []).append(number)
    return fact(core, evento=selector.claim_event(core), identificativi=identifiers)


HEARINGS = (f"Audizioni sul disegno di legge C. 5120, di conversione in legge del decreto-legge 3 aprile 2031, n. 41, "
            f"recante {TITLE}, pag. 12")


class EventTest(unittest.TestCase):
    def test_claim_event_and_identifiers_ignore_the_title(self):
        profile = event_fact()
        self.assertEqual((profile["evento"]["tipo"], profile["evento"]["provenienza"]), ("trasmissione", "senato"))
        self.assertEqual(profile["identificativi"], {"decreto": ["41"], "camera": ["5120"]})
        intention = ("Il Gruppo voterà a favore del disegno di legge n. 77 di conversione del decreto-legge "
                     "recante misure sui porti.")
        self.assertIsNone(selector.claim_event(intention))
        self.assertEqual(selector.claim_event("La Camera ha approvato il disegno di legge n. 77.")["organo"], "camera")

    def test_the_event_wins_over_a_paragraph_repeating_the_title(self):
        text = f"Scheda dell'atto\n\n{HEARINGS}\n\n{FILLER}\n\nDisegno di legge: 5120 Trasmesso dal Senato il 4 maggio 2031"
        result = selector.assess(page(text), event_fact())
        self.assertEqual((result["categoria"], result["copertura"]), ("raccolto", "completa"), result["motivo"])
        self.assertIn("Trasmesso dal Senato", result["frase_pertinente"])
        self.assertIn("data accanto all'evento: 4 maggio 2031", result["elementi_trovati"])

    def test_other_events_of_the_same_act_do_not_document_it(self):
        text = (f"La legge di conversione del decreto-legge n. 41 del 2031 è entrata in vigore il 9 giugno 2031. "
                f"{HEARINGS}")
        result = selector.assess(page(text), event_fact())
        self.assertEqual(result["categoria"], "non_documenta_evento", result["motivo"])
        self.assertIn("entrata in vigore", result["motivo"])

    def test_opposite_direction_or_another_act_is_incompatible(self):
        opposite = page("Disegno di legge C. 5120 trasmesso dalla Camera il 4 maggio 2031.")
        self.assertEqual(selector.assess(opposite, event_fact())["categoria"], "incompatibile")
        another = page("Il decreto-legge n. 88 del 2031 è stato trasmesso dal Senato.\n\n"
                       "Più avanti si ricorda il decreto-legge n. 41 del 2031 sui porti.")
        self.assertEqual(selector.assess(another, event_fact())["categoria"], "incompatibile")

    def test_a_later_date_of_another_event_is_not_attributed(self):
        text = ("Il decreto-legge n. 41 del 2031 riguarda i porti. Il provvedimento è stato quindi trasmesso al Senato, "
                "che l'ha approvato il 17 giugno 2031.")
        result = selector.assess(page(text), event_fact())
        self.assertTrue(result["accettato"], result["motivo"])
        self.assertEqual(result["copertura"], "parziale")
        self.assertFalse(any("data accanto" in item for item in result["elementi_trovati"]))


class EventLimitsTest(unittest.TestCase):
    def test_presenting_amendments_is_not_an_event_of_the_bill(self):
        self.assertIsNone(selector.claim_event(
            "Negli emendamenti che abbiamo presentato al disegno di legge n. 77 ce ne sono alcuni importanti."))

    def test_a_normative_reference_does_not_become_the_subject(self):
        text = ("Scheda sul decreto-legge n. 41 del 2031, che modifica l'articolo 3, comma 2, del decreto-legge n. 9 "
                "del 2023.\n\nIl provvedimento è stato quindi trasmesso al Senato.")
        result = selector.assess(page(text), event_fact())
        self.assertEqual(result["categoria"], "raccolto", result["motivo"])
        self.assertIn("atto: decreto-legge n. 41", result["elementi_trovati"])

    def test_the_actor_of_the_next_event_is_not_borrowed(self):
        text = ("Il decreto-legge n. 41 del 2031 riguarda i porti.\n\n4 05 2031 Approvato. Trasmesso alla Camera\n"
                "17 05 2031 Approvato definitivamente dalla Camera")
        result = selector.assess(page(text), event_fact())
        self.assertEqual(result["categoria"], "raccolto", result["motivo"])


PEOPLE = ("Hanno ricevuto l'encomio: Carlo Verdi, 41 anni, di Matera (Basilicata); Luca Neri, 37 anni, di Lecco "
          "(Lombardia); Pietro Gallo, 41 anni, di Sulmona (Abruzzo)")


def people_fact():
    return fact(PEOPLE, serve_contesto=True, contesto=["La città ricorda i volontari del soccorso alpino."])


class NamesAndListsTest(unittest.TestCase):
    def test_a_name_never_matches_another_word_with_the_same_root(self):
        claim = fact("Il consigliere Marco presiede la commissione sui rifiuti urbani.")
        result = selector.assess(page("La regione Marche presiede la commissione sui rifiuti urbani."), claim)
        self.assertFalse(any("Marco" in item for item in result["elementi_trovati"]), result["elementi_trovati"])
        self.assertIn("Marco", " ".join(result["elementi_mancanti"]))

    def test_age_and_place_identify_an_entry_but_not_the_person(self):
        text = "Un volontario del soccorso di 41 anni ha ricevuto l'encomio a Matera dopo l'intervento in montagna."
        result = selector.assess(page(text), people_fact())
        self.assertEqual((result["categoria"], result["copertura"]), ("raccolto", "parziale"), result["motivo"])
        self.assertIn("voce 1 di 3 dell'elenco (Carlo Verdi)", result["parte_coperta"])
        self.assertIn("identità non accertata", " ".join(result["elementi_mancanti"]))
        self.assertNotIn("nome", result["parte_coperta"])
        self.assertIn("altre 2 voci", result["parte_non_coperta"])

    def test_the_named_person_is_reported(self):
        text = "Il soccorso alpino consegna l'encomio a Luca Neri, 37 anni, di Lecco."
        result = selector.assess(page(text), people_fact())
        self.assertIn("voce 2 di 3 dell'elenco (Luca Neri)", result["parte_coperta"])
        self.assertIn("nome", result["parte_coperta"])

    def test_a_namesake_without_the_age_is_flagged(self):
        text = "Il soccorso alpino ricorda l'intervento dei volontari e cita Luca Neri di Lecco."
        result = selector.assess(page(text), people_fact())
        self.assertIn("omonimo", " ".join(result["elementi_mancanti"]))

    def test_one_common_word_or_surname_and_place_are_not_enough(self):
        curriculum = page("Curriculum di Luca Neri, nato a Lecco, esperienze di lavoro nel settore tessile.")
        self.assertEqual(selector.assess(curriculum, people_fact())["categoria"], "non_pertinente")
        surname = page("Il soccorso alpino e i volontari ringraziano il signor Gallo per l'ospitalità a Sulmona.")
        self.assertEqual(selector.assess(surname, people_fact())["categoria"], "non_pertinente")

    def test_name_and_age_do_not_need_the_same_event_words(self):
        result = selector.assess(page("Luca Neri, 37 anni, è stato premiato ieri sera dal sindaco di Lecco."), people_fact())
        self.assertEqual(result["categoria"], "raccolto", result["motivo"])
        self.assertIn("da verificare in lettura", " ".join(result["elementi_mancanti"]))

    def test_one_attribute_is_not_enough(self):
        result = selector.assess(page("Il soccorso alpino di Matera ha 90 iscritti e consegna un encomio."), people_fact())
        self.assertEqual(result["categoria"], "non_pertinente")


class PageWithoutContentTest(unittest.TestCase):
    def test_footers_and_login_walls_are_unreadable(self):
        footer = ("Informazioni Stampa Copyright Contattaci Creator Pubblicità Sviluppatori Termini Privacy Norme e "
                  "sicurezza Come funziona il sito © 2031")
        self.assertIn("piè di pagina", selector.unreadable_reason(footer))
        login = "Per proseguire la lettura accedi o registrati. Crea un account per continuare su questo portale oggi."
        self.assertIn("accesso", selector.unreadable_reason(login))
        short_article = ("Il consiglio comunale ha approvato ieri sera il nuovo piano per la manutenzione del porto "
                         "turistico. Informazioni, privacy, cookie e copyright sono nel sito.")
        self.assertEqual(selector.unreadable_reason(short_article), "")

    def test_a_record_of_another_sitting_is_read_and_discarded(self):
        text = "Legislatura 21ª - Aula - Resoconto stenografico della seduta n. 12 del 2/02/2031\n\nPRESIDENTE\n\nGALLO"
        result = selector.assess(page(text, url="https://www.parlamento.it/x"), vote(seduta="7"))
        self.assertEqual(result["categoria"], "incompatibile")
        self.assertIn("n. 12 invece della n. 7", result["motivo"])
        same = page(RECORD + act(812) + voted("4.3"))
        self.assertTrue(selector.assess(same, vote(seduta="7"))["accettato"])


class DecisiveSourceTest(unittest.TestCase):
    def decide(self, claim, url, title="", official=True, snippet=""):
        return selector.potentially_decisive(claim, {"url": url, "titolo": title, "snippet": snippet}, official)

    def test_only_a_source_that_could_decide_is_decisive(self):
        minutes = fact("Il processo verbale è approvato.", decisione="verbale", oggetto="processo verbale",
                       seduta="7", data_seduta="3 marzo 2031", legislatura=21)
        url = "https://www.senato.it/show-doc?leg=21&id=1"
        self.assertTrue(self.decide(minutes, url, "Resoconto stenografico della seduta n. 7 del 3/03/2031"))
        self.assertFalse(self.decide(minutes, url, "Resoconto stenografico della seduta n. 12 del 2/04/2031"))
        self.assertFalse(self.decide(minutes, url.replace("leg=21", "leg=17"), "seduta n. 7"))
        self.assertFalse(self.decide(minutes, "https://video.example/7", "seduta n. 7", official=False))
        self.assertFalse(self.decide(minutes, "https://www.senato.it/archivio", "Processo verbale n. 7 del 1965"))
        statement = event_fact()
        self.assertTrue(self.decide(statement, "https://www.senato.it/ddl", "Atto C. 5120"))
        self.assertFalse(self.decide(statement, "https://www.senato.it/commissioni", "Disegni di legge | Senato"))


if __name__ == "__main__":
    unittest.main()
