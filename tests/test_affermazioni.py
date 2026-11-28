"""Regole sulle affermazioni, con nomi, numeri e atti inventati: devono valere per qualsiasi seduta."""
import unittest

from workers import affermazioni as a

LIST = (
    "Sono rimasti feriti: Aldo Verdini, 31 anni, a Cuneo; Bruno Salvetti, 52 anni, e Carlo Ferrero, 44 anni, a Matera; "
    "Dario Pellis, 28 anni, a Rovigo; Elio Martorana, 60 anni, a Enna."
)


class RescueTest(unittest.TestCase):
    def test_appeal_with_a_future_date_is_kept_and_marked_as_not_happened(self):
        sentence = "Chiediamo che il Governo riferisca alle Camere prima della scadenza del 3 marzo 2031 sul piano porti."
        self.assertTrue(a.rescue(sentence))
        flags = a.modality_of(sentence, sentence)
        self.assertTrue(any(flag.startswith("richiesta o appello") for flag in flags))

    def test_embedded_parliamentary_act_without_proper_names(self):
        sentence = "Intervengo perché ho memoria che in questa sede abbiamo approvato mesi fa un ordine del giorno sui fiumi."
        self.assertTrue(a.rescue(sentence).startswith("proposizione"))
        self.assertTrue(a.proposition(sentence)["testo"].startswith("in questa sede abbiamo approvato"))

    def test_procedure_greetings_and_questions_are_not_rescued(self):
        for sentence in (
            "Ha chiesto di intervenire il senatore Aldo Verdini per illustrare la sua proposta del 3 marzo 2031.",
            "Ringrazio il professor Aldo Verdini per il lavoro svolto in tutti questi anni di legislatura.",
            "Ma il Ministro sa che il 3 marzo 2031 scade il termine previsto dalla legge?",
        ):
            self.assertEqual(a.rescue(sentence), "", sentence)

    def test_opinion_without_anything_checkable_is_not_rescued(self):
        self.assertEqual(a.rescue("Invito tutti i colleghi a riflettere con maggiore serietà su questo tema importante."), "")


class PropositionTest(unittest.TestCase):
    def test_voting_intention_is_separated_from_the_fact(self):
        sentence = (
            "Per queste ragioni, perché avete respinto tutte le nostre proposte, "
            "il nostro Gruppo voterà contro il provvedimento."
        )
        result = a.proposition(sentence)
        self.assertEqual(result["testo"], "avete respinto tutte le nostre proposte")
        self.assertTrue(any("voto" in item["tipo"] for item in result["escluse"]))
        for part in result["testo"].split(", "):
            self.assertIn(part, sentence)

    def test_introduction_that_names_a_place_is_not_removed(self):
        sentence = (
            "Collegandomi al saluto agli studenti di Valdobbia, desidero sottolineare che stamattina, "
            "su iniziativa della senatrice Elena Mori, hanno presentato uno studio."
        )
        self.assertIn("Valdobbia", a.proposition(sentence)["testo"])

    def test_negation_and_condition_stay_in_the_proposition(self):
        sentence = "Il piano non sarà finanziato se la Regione non approva il bilancio entro il 3 marzo 2031."
        result = a.proposition(sentence)
        self.assertEqual(result["testo"], sentence)
        for flag in ("negazione", "condizione o ipotesi"):
            self.assertIn(flag, result["modalita"])


class ReferenceTest(unittest.TestCase):
    def test_antecedent_comes_with_the_sentence_that_proves_it(self):
        previous = [("Ieri è arrivata una diffida dei sindaci della valle al prefetto.", [12])]
        found = a.resolve_references("Quella diffida cita il caso del ponte chiuso.", previous)
        self.assertEqual(found[0]["frase"], previous[0][0])
        self.assertEqual(found[0]["pagine"], [12])
        self.assertIn("diffida dei sindaci", found[0]["testo"])

    def test_noun_with_complement_falls_back_to_the_head_noun(self):
        previous = [("La proposta riguarda il rinvio dei lavori sulla diga.", [3])]
        found = a.resolve_references("Quella proposta di legge è ferma da mesi.", previous)
        self.assertTrue(found and found[0]["testo"].startswith("proposta riguarda"))

    def test_topic_person_only_when_the_sentence_names_nobody(self):
        previous = [("Oggi voglio parlare di Aldo Verdini, un artigiano di 50 anni.", [7])]
        found = a.resolve_references("Sono trenta giorni che aspetta una risposta.", previous)
        self.assertEqual([item["testo"] for item in found], ["Aldo Verdini"])
        self.assertEqual(a.resolve_references("Carlo Ferrero aspetta da trenta giorni.", previous), [])

    def test_no_antecedent_means_nothing_is_invented(self):
        self.assertEqual(a.resolve_references("Quella diffida è grave.", [("Passiamo al secondo punto.", [1])]), [])


class CompressionTest(unittest.TestCase):
    def test_final_identifiers_survive(self):
        text = (
            "È stato presentato il seguente disegno di legge: dal Ministro dei trasporti, di concerto con tutti gli "
            "altri Ministri competenti per le materie trattate e sentite le amministrazioni interessate dal testo, "
            "«Conversione in legge del decreto-legge 3 marzo 2031, n. 41, recante misure urgenti per la sicurezza "
            "dei porti di Ancona e Taranto» (S. 3999)"
        )
        result, lost = a.compress(text, 230)
        self.assertLessEqual(len(result), 230)
        for expected in ("n. 41", "porti", "Ancona", "Taranto", "S. 3999"):
            self.assertIn(expected, result)
        self.assertEqual(lost, [])

    def test_compound_duration_is_one_quantity(self):
        text = "L'imputato è stato condannato a undici anni e due mesi di reclusione."
        self.assertEqual([m.group(0) for m in a.QUANTITY.finditer(text)], ["undici anni e due mesi"])

    def test_two_figures_in_a_long_sentence_are_both_kept(self):
        text = (
            "Non devo certo ricordare a nessuno che il 31% delle nostre biblioteche si trova in zone esposte al rischio "
            "di alluvione e che il clima mette a dura prova la possibilità di aprirle al pubblico per l'intero corso "
            "dell'anno, dato che soltanto il 6% delle sedi ha impianti di ventilazione"
        )
        result, lost = a.compress(text, 250)
        self.assertEqual(lost, [], result)

    def test_what_does_not_fit_is_declared(self):
        text = "A Cuneo il 3 marzo 2031, " + "con una procedura molto complessa, " * 8 + "sono stati spesi 40 milioni di euro"
        result, lost = a.compress(text, 40)
        self.assertLessEqual(len(result), 40)
        self.assertTrue(lost)

    def test_name_introduced_by_an_organisational_noun_is_identifying(self):
        self.assertIn("Italia pulita", a.identifying_spans(" abbiamo chiuso il programma Italia pulita"))


class ListTest(unittest.TestCase):
    def setUp(self):
        self.preamble, self.entries = a.person_list(LIST)

    def test_two_people_in_one_segment_are_two_entries(self):
        self.assertEqual([e["nome"] for e in self.entries],
                         ["Aldo Verdini", "Bruno Salvetti", "Carlo Ferrero", "Dario Pellis", "Elio Martorana"])
        self.assertEqual(self.entries[1]["luogo_condiviso"], "a Matera")
        self.assertIn("52 anni", a.entry_query_text(self.entries[1]))
        self.assertNotIn("44 anni", a.entry_query_text(self.entries[1]))

    def test_every_entry_is_planned_with_its_own_details(self):
        groups, uncovered = a.plan_list_queries(self.entries, "incidente in cantiere", [], 5, 390)
        self.assertEqual(uncovered, [])
        self.assertEqual([n for numbers, _ in groups for n in numbers], [1, 2, 3, 4, 5])
        for numbers, query in groups:
            for number in numbers:
                self.assertIn(a.entry_query_text(self.entries[number - 1]), query)

    def test_executed_entries_are_not_repeated(self):
        first, _ = a.plan_list_queries(self.entries, "incidente", [], 5, 390)
        rest, uncovered = a.plan_list_queries(self.entries, "incidente", [first[0][1]], 4, 390)
        self.assertEqual(uncovered, [])
        self.assertFalse(set(first[0][0]) & {n for numbers, _ in rest for n in numbers})

    def test_entries_beyond_the_limit_are_returned_as_uncovered(self):
        long_entries = a.person_list(
            "; ".join(f"Nome{c} Cognome{c}, 40 anni, a Borgo San Lorenzo Maggiore" for c in "ABCDEFGHIJKL")
        )[1]
        groups, uncovered = a.plan_list_queries(long_entries, "incidente sul lavoro", [], 1, 200)
        self.assertEqual(len(groups), 1)
        self.assertEqual(sorted(groups[0][0] + uncovered), list(range(1, 13)))
        self.assertTrue(uncovered)

    def test_ordinary_semicolons_are_not_a_person_list(self):
        self.assertEqual(a.person_list("La spesa sale; il gettito scende; il saldo peggiora."), ("", []))


if __name__ == "__main__":
    unittest.main()
