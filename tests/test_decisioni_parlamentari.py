"""Oggetto, organo, esito delle decisioni e identità dell'atto tra Camera e Senato.

Testi sintetici con atti, numeri e nomi diversi da quelli delle sedute usate nelle verifiche.
Eseguire dalla radice del repository:  python -m unittest discover -s tests
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.dont_write_bytecode = True

from workers import decisioni_parlamentari as decisions  # noqa: E402
from workers import resoconto_senato  # noqa: E402
from workers import selezione_fonti as selector  # noqa: E402

from test_selezione_fonti import RECORD, act, fact, page, vote, voted  # noqa: E402


class ObjectTest(unittest.TestCase):
    def test_article_numbers_are_never_shortened(self):
        for number in ("9", "93", "113", "120", "1015"):
            with self.subTest(number=number):
                self.assertEqual(decisions.decision_object(f"Metto ai voti l'articolo {number}."), f"articolo {number}")
                procedural = f"Ai sensi dell'articolo {number}, comma 5, del Regolamento, indìco la votazione."
                self.assertEqual(decisions.decision_object(procedural), "")

    def test_the_rule_of_procedure_is_not_the_object(self):
        quote = ("Ai sensi dell'articolo 93, comma 5, del Regolamento, indìco la votazione della questione "
                 "pregiudiziale presentata dal senatore Verdi (QP1) e da altri (QP2). [...] Il Senato non approva.")
        self.assertEqual(decisions.decision_object("Il Senato non approva.", quote), "questione pregiudiziale (QP1, QP2)")
        for reference in ("ai sensi dell'articolo 120, commi 3 e 4, del Regolamento",
                          "ai sensi degli artt. 81 e 97 della Costituzione"):
            masked = decisions.mask_procedural_references(reference)
            self.assertNotRegex(masked, r"\d")
            self.assertEqual(len(masked), len(reference))
        both = "Ai sensi dell'articolo 102 del Regolamento, metto ai voti l'articolo 12."
        self.assertEqual(decisions.decision_object(both), "articolo 12")


class StatementOrDecisionTest(unittest.TestCase):
    def kind(self, text, speaker):
        return resoconto_senato.classify(text, speaker)

    def test_voting_intention_is_not_an_outcome(self):
        text = ("Poiché sono state respinte le proposte sul disegno di legge n. 10, il nostro Gruppo esprimerà il "
                "proprio voto contrario.")
        self.assertIn("dichiarazione di voto", decisions.not_a_decision(text, "VERDI"))
        self.assertEqual(self.kind(text, "VERDI"), "affermazione")

    def test_outside_body_opinion_is_a_statement_naming_the_body(self):
        text = ("Anche la Conferenza Stato-Regioni ha espresso parere contrario allo schema di decreto "
                "legislativo sui porti.")
        found = decisions.external_opinion(text)
        self.assertEqual((found["organo"], found["polarita"]), ("Conferenza Stato-Regioni", "contrario"))
        self.assertEqual(self.kind(text, "VERDI"), "affermazione")
        committee = "Sull'emendamento 4.3 la 2a Commissione ha espresso parere contrario."
        self.assertEqual(decisions.opinion(committee)["tipo"], "commissione_parlamentare")
        for speaker in ("PRESIDENTE", "VERDI"):
            self.assertEqual(self.kind(committee, speaker), "decisione")

    def test_a_senator_may_report_a_decision_that_names_its_object(self):
        reported = "Il disegno di legge n. 55 è stato approvato dalla Camera dei deputati lo scorso mese."
        self.assertEqual(self.kind(reported, "VERDI"), "decisione")
        vague = "Ricordo a tutti che sono state respinte le nostre richieste di buon senso sui porti."
        self.assertEqual(self.kind(vague, "VERDI"), "affermazione")


class OutcomeTest(unittest.TestCase):
    def test_not_voted_accepted_and_recommendation_stay_distinct(self):
        describe = lambda text: decisions.describe_agenda(decisions.agenda_flags(text))
        self.assertEqual(describe("L'ordine del giorno G7.2 non verrà posto ai voti."), "non posto ai voti")
        self.assertEqual(describe("L'ordine del giorno G7.3 è accolto."), "accolto")
        self.assertEqual(describe("L'ordine del giorno G7.4 è accolto come raccomandazione."), "accolto come raccomandazione")
        self.assertEqual(describe("Essendo stato accolto dal Governo, il G7.5 non verrà posto ai voti."),
                         "accolto dal Governo, non posto ai voti")
        self.assertEqual(describe("Auspico che venga accolto come raccomandazione."), "")
        self.assertEqual(describe("Ne propongo l'accoglimento come raccomandazione."), "")

    def sentences(self, *items):
        return [resoconto_senato.Sentence(i, text, [i + 1], speaker, i, section, "", "")
                for i, (speaker, text, section) in enumerate(items)]

    def test_proposal_and_assent_are_linked_only_to_the_same_object(self):
        flow = self.sentences(
            ("ROSSI", "Parere contrario su tutto, ad eccezione dell'ordine del giorno G7.2, di cui propongo "
                      "l'accoglimento come raccomandazione.", 1),
            ("BIANCHI", "Esprimo parere conforme a quello del relatore.", 1),
            ("PRESIDENTE", "L'ordine del giorno G7.2 non verrà posto ai voti.", 1),
        )
        linked = decisions.linked_agenda_passages(flow, 2, "G7.2")
        self.assertEqual([item["ruolo"] for item in linked], ["proposta", "parere conforme"])
        self.assertEqual(decisions.linked_agenda_passages(flow, 2, "G7.20"), [])
        contrary = self.sentences(
            ("ROSSI", "Sull'ordine del giorno G7.9 il parere è contrario, ad eccezione del G7.2, di cui propongo "
                      "l'accoglimento.", 1),
            ("PRESIDENTE", "L'ordine del giorno G7.9 non verrà posto ai voti.", 1),
        )
        self.assertEqual(decisions.linked_agenda_passages(contrary, 1, "G7.9"), [])
        other_section = [flow[0], flow[1], resoconto_senato.Sentence(2, flow[2].text, [9], "PRESIDENTE", 9, 2, "", "")]
        self.assertEqual(decisions.linked_agenda_passages(other_section, 2, "G7.2"), [])

    def agenda(self, claimed, text):
        claim = vote(decisione="accoglimento", oggetto="ordine del giorno G7.2", esito=claimed)
        return selector.assess(page(RECORD + act(812) + text), claim)

    def test_the_source_must_state_what_the_claim_states(self):
        not_voted = "L'ordine del giorno G7.2 non verrà posto ai voti."
        recommended = "L'ordine del giorno G7.2 è accolto come raccomandazione."
        self.assertEqual(self.agenda("non posto ai voti", not_voted)["copertura"], "completa")
        self.assertEqual(self.agenda("accolto come raccomandazione", recommended)["copertura"], "completa")
        self.assertEqual(self.agenda("non posto ai voti", recommended)["categoria"], "non_documenta_decisione")
        self.assertEqual(self.agenda("accolto come raccomandazione", not_voted)["categoria"], "non_documenta_decisione")
        plain = self.agenda("accolto come raccomandazione", "L'ordine del giorno G7.2 è accolto.")
        self.assertEqual(plain["copertura"], "parziale")
        self.assertIn("come raccomandazione", " ".join(plain["elementi_mancanti"]))


def final_vote(**values):
    return vote(**{"oggetto": "disegno di legge, composto del solo articolo 1", "esito": "positivo", "atti": ["812"],
                   "ramo": "senato", "decreto": "41", "decreto_anno": "2031", "data_seduta": "17 giugno 2031", **values})


def passed_by_chamber():
    return final_vote(decisione="gia_approvato", oggetto="disegno di legge", ramo="camera")


ITER = ("Legge 20 giugno 2031 n. 90 Conversione del decreto-legge 3 aprile 2031, n. 41\n\n"
        "Iter e lavori preparatori\n\nC.5120\n\n4 giugno 2031: approvato\n\nS.812\n\n17 giugno 2031: approvato definitivamente")
CARD_URL = "https://www.camera.it/leg21/scheda?idDocumento=5120"
CARD = ("PRIMA LETTURA CAMERA Disegno di legge (C. 5120) Presentato il 3 aprile 2031\n\nIter in Assemblea "
        "Discussione in Assemblea (iniziata il 3 giugno 2031 e conclusa il 4 giugno 2031. Approvato)\n\n"
        "PRIMA LETTURA SENATO Disegno di legge: 812 Trasmesso dalla Camera il 5 giugno 2031")


class TwoChambersTest(unittest.TestCase):
    def test_links_come_only_from_explicit_connections(self):
        self.assertEqual({(l[0], l[1]) for l in selector.chamber_links(selector.parsed(page(ITER)))}, {("812", "5120")})
        card = selector.parsed(page(CARD, url=CARD_URL))
        self.assertEqual({(l[0], l[1]) for l in selector.chamber_links(card)}, {("812", "5120")})
        same_title = ("Disposizioni sui porti commerciali, atto C. 5120.\n\nDisposizioni sui porti commerciali, "
                      "atto S. 812.")
        self.assertEqual(selector.chamber_links(selector.parsed(page(same_title))), [])
        two_laws = "C.5120 4 giugno: approvato. Legge n. 91 sui laghi. S.812 approvato"
        self.assertEqual(selector.chamber_links(selector.parsed(page(two_laws))), [])

    def test_each_chamber_vote_is_a_different_event(self):
        for document in (page(ITER), page(CARD, url=CARD_URL)):
            result = selector.assess(document, passed_by_chamber())
            self.assertEqual((result["categoria"], result["copertura"]), ("raccolto", "completa"), result["motivo"])
        final = selector.assess(page(ITER), final_vote())
        self.assertIn("17 giugno 2031: approvato definitivamente", final["brano"])
        only_chamber = selector.assess(page(CARD, url=CARD_URL), final_vote())
        self.assertEqual(only_chamber["categoria"], "non_documenta_decisione", only_chamber["motivo"])
        self.assertIn("camera", only_chamber["motivo"])

    def test_other_words_document_the_same_event(self):
        text = ("Il decreto-legge n. 41 del 2031 riguarda i porti. La Camera ha approvato il testo il 4 giugno 2031. "
                "Il provvedimento è stato quindi trasmesso al Senato, che l'ha approvato in via definitiva il 17 giugno 2031.")
        self.assertEqual(selector.assess(page(text), final_vote())["copertura"], "completa")
        self.assertEqual(selector.assess(page(text), passed_by_chamber())["copertura"], "completa")

    def test_wrong_year_date_legislature_or_act_are_rejected(self):
        base = "La Camera ha approvato il disegno di legge il 4 giugno 2031, che converte il decreto-legge n. 41 del 2019."
        self.assertFalse(selector.assess(page(base), passed_by_chamber())["accettato"])
        later = "S.812 20 luglio 2031: approvato"
        self.assertFalse(selector.assess(page(later), final_vote())["accettato"])
        old = page("XVII LEGISLATURA\n\n" + ITER)
        self.assertIn("legislatura", selector.assess(old, final_vote())["motivo"])
        other = "S.900 17 giugno 2031: approvato definitivamente"
        self.assertEqual(selector.assess(page(other), final_vote())["categoria"], "incompatibile")

    def test_a_pending_vote_or_a_voting_intention_is_not_a_result(self):
        for text in ("Il disegno di legge S. 812 dovrà essere approvato dal Senato entro il 17 giugno 2031.",
                     "In attesa dell'approvazione del Senato sull'atto S. 812.",
                     "Sul disegno di legge n. 812 il nostro Gruppo voterà a favore in Senato."):
            with self.subTest(text=text):
                self.assertFalse(selector.assess(page(text), final_vote())["accettato"])

    def test_amendment_vote_of_the_other_chamber_on_the_same_act_is_rejected(self):
        text = CARD + "\n\nAtto C. 5120. Metto ai voti l'emendamento 4.3. La Camera respinge."
        result = selector.assess(page(text, url=CARD_URL), vote())
        self.assertEqual(result["categoria"], "incompatibile", result["motivo"])
        self.assertIn("voto della Camera sullo stesso atto", result["motivo"])

    def test_same_number_in_another_bill_is_still_rejected(self):
        result = selector.assess(page(RECORD + act(900) + voted("4.3")), vote())
        self.assertEqual(result["categoria"], "incompatibile")


if __name__ == "__main__":
    unittest.main()
