"""Selezione di passaggi e fonti su documenti sintetici: nessun dato di una seduta reale, nessuna rete.

Eseguire dalla radice del repository:  python -m unittest discover -s tests
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.dont_write_bytecode = True

from workers import selezione_fonti as selector  # noqa: E402


def fact(core, **values):
    base = {
        "nucleo": core, "contesto": [], "serve_contesto": False, "riferimento": "", "decisione": "", "oggetto": "",
        "esito": "", "atti": [], "richiama_atto": False, "decreto": "", "legislatura": None, "seduta": "",
        "data_seduta": "", "commissione": "",
    }
    return {**base, **values}


def vote(**values):
    return fact("Il Senato non approva.", **{
        "decisione": "voto", "oggetto": "emendamento 4.3", "esito": "negativo", "atti": ["812"],
        "legislatura": 21, **values,
    })


def page(text, url="https://esempio.it/pagina"):
    return {"url": url, "text": text, "content_type": "text/html"}


def pdf(*texts, url="https://www.senato.it/atto.pdf"):
    return {"url": url, "text": "\n".join(texts), "content_type": "application/pdf",
            "page_texts": [{"page": number, "text": text} for number, text in enumerate(texts, start=1)]}


FILLER = "La relazione illustra considerazioni generali che non riguardano il tema in esame."
RECORD = "RESOCONTO STENOGRAFICO\n\n"


def act(number, title="Disposizioni sui porti commerciali"):
    return f"Discussione del disegno di legge:\n({number}) {title}\n\n"


def voted(item, outcome="Il Senato non approva."):
    return (f"PRESIDENTE. Metto ai voti l'emendamento {item}, presentato dal senatore Verdi.\n\n{outcome}\n\n")


class PassageTest(unittest.TestCase):
    def test_best_sentence_survives_a_very_long_previous_sentence(self):
        long_sentence = "Il porto commerciale " + "ospita attività di vario genere, " * 60 + "come sempre."
        target = "Il traffico di container nel porto commerciale è cresciuto del 12% nel 2019."
        result = selector.assess(page(f"{long_sentence} {target} {FILLER}"),
                                 fact("Nel 2019 il traffico di container nel porto è cresciuto del 12%."))
        self.assertTrue(result["accettato"], result["motivo"])
        self.assertEqual(result["frase_pertinente"], target)
        self.assertIn(target, result["brano"])
        self.assertLessEqual(len(result["brano"]), selector.MAX_PASSAGE)

    def test_the_whole_main_sentence_counts_not_its_first_terms(self):
        introduction = ("Ascoltando gli interventi della mattinata abbiamo sentito promesse, proposte, critiche, "
                        "repliche, auspici, richiami, ricostruzioni, polemiche, slogan, esempi, premesse, "
                        "valutazioni, riflessioni, obiezioni, confronti, accuse, sollecitazioni e commenti; ")
        core = introduction + "il fondo per i dragaggi portuali è stato definanziato."
        # Il vecchio criterio vedeva solo i primi 18 termini: questo brano batteva quello sul fatto.
        about_introduction = "Una mattinata di interventi e di promesse in consiglio."
        about_fact = "Il fondo per i dragaggi portuali è stato definanziato con la manovra."
        document = page(f"{about_introduction}\n\n{FILLER}\n\n{about_fact}")
        result = selector.assess(document, fact(core))
        self.assertIn(about_fact, result["brano"])

    def test_outcome_on_next_page_and_retrieval_by_position(self):
        document = pdf(RECORD + act(812) + "PRESIDENTE. Metto ai voti l'emenda-\nmento 4.3, presentato dal\nsenatore Verdi.\n",
                       "Senato della Repubblica - 2\n\nNon è approvato.\n")
        result = selector.assess(document, vote())
        self.assertTrue(result["accettato"], result["motivo"])
        self.assertEqual(result["pagine"], [1, 2])
        self.assertIn("emendamento 4.3", result["brano"])
        self.assertIn("Non è approvato", result["brano"])
        self.assertEqual(selector.passage_at(document, result["inizio"], result["fine"]), result["brano"])


class DecisionTest(unittest.TestCase):
    def test_same_number_in_two_bills_of_one_document(self):
        document = page(RECORD + act(900, "Disposizioni sulle ferrovie") + voted("4.3", "Il Senato approva.")
                        + act(812) + voted("4.3"))
        result = selector.assess(document, vote())
        self.assertEqual((result["categoria"], result["copertura"]), ("raccolto", "completa"), result["motivo"])
        self.assertIn("non approva", result["brano"])
        self.assertIn("(812)", result["contesto_documento"])

    def test_same_number_only_in_another_bill_is_incompatible(self):
        result = selector.assess(page(RECORD + act(900) + voted("4.3")), vote())
        self.assertEqual(result["categoria"], "incompatibile")
        self.assertIn("DDL 900", result["motivo"])

    def test_other_legislature_and_other_chamber_are_incompatible(self):
        old = page("Legislatura 17ª - Aula\n\n" + RECORD + act(812) + voted("4.3"))
        self.assertIn("legislatura", selector.assess(old, vote())["motivo"])
        camera = page(RECORD + act(812) + voted("4.3"), url="https://documenti.camera.it/seduta.htm")
        self.assertIn("Camera", selector.assess(camera, vote())["motivo"])

    def test_unidentified_act_is_missing_not_incompatible(self):
        result = selector.assess(page(RECORD + voted("4.3")), vote())
        self.assertEqual((result["categoria"], result["copertura"]), ("raccolto", "parziale"))
        self.assertIn("atto", result["parte_non_coperta"])

    def test_similar_numbers_are_different_amendments(self):
        document = page(RECORD + act(812) + voted("4.30") + voted("14.3") + voted("4.3.1"))
        self.assertEqual(selector.assess(document, vote())["categoria"], "non_pertinente")

    def test_opposite_outcome_on_the_same_object_is_useful(self):
        result = selector.assess(page(RECORD + act(812) + voted("4.3", "Il Senato approva.")), vote())
        self.assertTrue(result["accettato"])
        self.assertIn("esito opposto", result["confronto"])

    def test_two_different_outcomes_are_flagged(self):
        document = page(RECORD + act(812) + voted("4.3") + FILLER + "\n\n" + voted("4.3", "Il Senato approva."))
        result = selector.assess(document, vote())
        self.assertEqual(result["copertura"], "parziale")
        self.assertIn("esito univoco", result["parte_non_coperta"])

    def test_a_speaker_name_or_a_speech_is_not_a_vote(self):
        document = page(RECORD + act(812) + "PRESIDENTE. Passiamo all'emendamento 4.3.\n\n"
                        "BOCCIA. Quello che avete bocciato ieri era stato approvato in Commissione.")
        self.assertEqual(selector.assess(document, vote())["categoria"], "non_documenta_decisione")

    def test_an_opinion_does_not_document_a_floor_vote(self):
        text = RECORD + act(812) + "Sull'emendamento 4.3 la 2a Commissione ha espresso parere contrario."
        result = selector.assess(page(text), vote())
        self.assertEqual(result["categoria"], "non_documenta_decisione")
        self.assertIn("parere", result["motivo"])
        opinion = vote(decisione="parere", esito="contrario", commissione="2")
        self.assertEqual(selector.assess(page(text), opinion)["copertura"], "completa")
        self.assertEqual(selector.assess(page(text), {**opinion, "commissione": "5"})["categoria"], "incompatibile")

    def test_final_vote_is_not_taken_from_an_amendment_row(self):
        document = page(
            RECORD + act(812) + "PRESIDENTE. Indìco la votazione del disegno di legge, nel suo complesso.\n\n"
            "Il Senato approva.\n\nDisegno di legge n. 812. Em. 1.1, Verdi 100 40 60 RESP."
        )
        final = vote(oggetto="disegno di legge, nel suo complesso", esito="positivo")
        result = selector.assess(document, final)
        self.assertIn("Il Senato approva", result["brano"])
        self.assertIn("concorde", result["confronto"])


CLAIM_2019 = "Nel 2019 il traffico di merci nei porti italiani è cresciuto del 4%."


class StatisticTest(unittest.TestCase):
    def assess(self, text, claim=CLAIM_2019, **values):
        return selector.assess(page(f"{FILLER}\n\n{text}\n\n{FILLER}"), fact(claim, **values))

    def test_same_value(self):
        result = self.assess("Nel 2019 il traffico di merci nei porti italiani è aumentato del 4 per cento.")
        self.assertEqual(result["confronto"], "valore coincidente")
        self.assertEqual(result["elementi_incompatibili"], [])

    def test_different_value_same_indicator_and_period_is_kept(self):
        result = self.assess("Nel 2019 il traffico di merci nei porti italiani è cresciuto del 2,1%.")
        self.assertTrue(result["accettato"], result["motivo"])
        self.assertIn("valore non coincidente", result["confronto"])
        self.assertIn("2,1%", result["confronto"])

    def test_other_period_and_other_territory_are_incompatible(self):
        period = self.assess("Nel 2015 il traffico di merci nei porti italiani è cresciuto del 4%.")
        self.assertEqual(period["categoria"], "incompatibile")
        self.assertIn("periodo", period["motivo"])
        place = self.assess("Nel 2019 il traffico di merci nei porti della Francia è cresciuto del 4%.")
        self.assertEqual(place["categoria"], "incompatibile")
        self.assertIn("territorio", place["motivo"])

    def test_missing_period_is_not_incompatible(self):
        result = self.assess("Il traffico di merci nei porti italiani è cresciuto del 4%.")
        self.assertEqual((result["categoria"], result["copertura"]), ("raccolto", "parziale"))
        self.assertIn("periodo: 2019", result["elementi_mancanti"])

    def test_same_figure_about_something_else_is_discarded(self):
        result = self.assess("Nel 2019 le iscrizioni ai licei musicali sono aumentate del 4%.")
        self.assertEqual(result["categoria"], "non_pertinente")

    def test_topic_without_a_comparable_figure_is_discarded(self):
        result = self.assess("Nel 2019 il traffico di merci nei porti italiani è stato discusso a lungo.")
        self.assertEqual(result["categoria"], "non_pertinente")
        self.assertIn("cifre confrontabili", result["motivo"])

    def test_a_starting_value_is_not_the_reported_value(self):
        text = ("La produzione di rifiuti sale (da +4% a +9%).\n\n"
                "Il traffico di merci nei porti italiani nel 2019 sale del 4% (da +1%).")
        self.assertIn("traffico di merci", self.assess(text)["brano"])

    def test_bill_numbers_are_not_years(self):
        self.assertEqual(selector.periods("Atti (2085) e (2091), anno 2019")[0], {"2019"})


class StatementTest(unittest.TestCase):
    def test_short_figure_needs_its_context(self):
        # Come un claim SRT: nessun atto, data o parlante.
        claim = fact("Sono circa 14 miliardi di euro.", serve_contesto=True,
                     contesto=["La proposta è di togliere gli oneri di sistema dalle bollette elettriche."])
        unrelated = page("Il piano casa vale circa 14 miliardi di euro secondo il ministero competente.")
        self.assertEqual(selector.assess(unrelated, claim)["categoria"], "non_pertinente")
        related = page("Togliere gli oneri di sistema dalle bollette elettriche costerebbe 14 miliardi di euro.")
        self.assertTrue(selector.assess(related, claim)["accettato"])

    def test_partial_coverage_names_the_parts(self):
        claim = fact("Il piano finanzia il dragaggio del porto di Levante; la ricostruzione della diga foranea di "
                     "Ponente; l'elettrificazione delle banchine passeggeri")
        result = selector.assess(page("Approvato il piano che finanzia il dragaggio del porto di Levante."), claim)
        self.assertEqual(result["copertura"], "parziale", result["motivo"])
        self.assertIn("dragaggio", result["parte_coperta"])
        self.assertIn("diga foranea", result["parte_non_coperta"])

    def test_scattered_common_words_are_not_enough(self):
        claim = fact("In questo provvedimento abbiamo chiesto un cambio di paradigma sulle concessioni portuali "
                     "per tutelare i lavoratori stagionali delle banchine.")
        text = page("Un cambio di paradigma è la sostituzione di una teoria che tutela la coerenza.")
        self.assertEqual(selector.assess(text, claim)["categoria"], "non_pertinente")


class UnidentifiedReferenceTest(unittest.TestCase):
    def test_an_unnamed_act_does_not_count_as_a_distinguishing_word(self):
        claim = fact("Questo provvedimento non si limita a ciò, ma ci sono anche altri interventi.",
                     richiama_atto=True, riferimento="ciò")
        text = page("Il provvedimento di aggiudicazione non limita i successivi interventi in autotutela.")
        self.assertEqual(selector.assess(text, claim)["categoria"], "non_pertinente")


class ReadabilityTest(unittest.TestCase):
    def test_unreadable_documents(self):
        self.assertTrue(selector.unreadable_reason(""))
        self.assertTrue(selector.unreadable_reason("Checking your browser before accessing example. " * 3))
        self.assertTrue(selector.unreadable_reason("�� 12 � 34 ## " * 40))
        self.assertEqual(selector.unreadable_reason(FILLER * 3), "")

    def test_speech_records_are_recognised(self):
        self.assertTrue(selector.is_speech_record({"url": "https://x.it/a", "text": "RESOCONTO STENOGRAFICO ..."}))
        self.assertFalse(selector.is_speech_record({"url": "https://www.istat.it/a", "text": FILLER}))


if __name__ == "__main__":
    unittest.main()
