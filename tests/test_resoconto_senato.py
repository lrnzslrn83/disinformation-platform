"""Test su sedute inventate: nessun dato reale, nessuna rete.

Esecuzione dalla cartella del progetto:  python -m unittest discover -s tests
"""
import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from workers import controlli_seduta  # noqa: E402
from workers import resoconto_senato as R  # noqa: E402


def claims_of(pages):
    claims, _ = R.extract_claims(R.parse_sentences(pages))
    return claims


def quotes_of(claims):
    return [" [...] ".join(item["parts"]) for item in claims]


SITTING = [
    (3, [
        "RESOCONTO STENOGRAFICO", "",
        "Seguito della discussione del disegno di legge:",
        "(812) Disposizioni sui porti (ore 9,05)", "",
        "PRESIDENTE. La seduta è aperta. L'emendamento 4.2 è improponibile. ",
        "Metto ai voti l'emendamento 4.3, presentato dal sena-",
        "tore Verdi.", " Non è approvato.", "",
        "DE LUCA-FERRI (Misto (A, B)). Signor Presidente, nel 2025 i porti italiani",
        "hanno registrato notizie di gravi ritardi nelle consegne. Hanno perso il lavoro: 40",
        "addetti a Genova; 12 addetti a Bari.",
    ]),
    (4, [
        "Le merci viaggiano con navi HVO e diesel, come previsto dal decreto-",
        "legge n. 9, art. 3, sui porti. Il decreto-legge citato è in vigore.", "",
        "PRESIDENTE. Metto ai voti il disegno di legge, nel suo complesso.", " È approvato.", "",
        "NERI (X). Chiediamo la controprova.", "",
        "PRESIDENTE. Ordino la chiusura delle porte.", "È approvato.", "(Applausi).",
    ]),
]


class Extraction(unittest.TestCase):
    def setUp(self):
        self.claims = claims_of(SITTING)
        self.quotes = quotes_of(self.claims)

    def test_votes_keep_their_object(self):
        self.assertTrue(any(q.startswith("Metto ai voti l'emendamento 4.3") and q.endswith("Non è approvato.") for q in self.quotes))
        self.assertTrue(any("disegno di legge, nel suo complesso" in q and "È approvato." in q for q in self.quotes))
        self.assertFalse(any(q.strip() in {"È approvato.", "Non è approvato."} for q in self.quotes))
        self.assertIn("L'emendamento 4.2 è improponibile.", self.quotes)

    def test_lists_split_words_and_abbreviations(self):
        listed = next(c for c in self.claims if "Hanno perso il lavoro" in " ".join(c["parts"]))
        self.assertIn("gravi ritardi", listed["parts"][0])
        self.assertIn("12 addetti a Bari.", listed["parts"][0])
        self.assertEqual((listed["core"].speaker, listed["core"].act), ("DE LUCA-FERRI", "DDL n. 812"))
        joined = "\n".join(self.quotes)
        self.assertIn("senatore Verdi", joined)
        self.assertIn("decreto-legge n. 9, art. 3, sui porti.", joined)

    def test_procedure_is_dropped(self):
        self.assertFalse(any(q.startswith(("La seduta è aperta", "Chiediamo", "Ordino")) for q in self.quotes))
        dropped = claims_of([(1, [
            "PRESIDENTE. Poiché il testo approvato dalla Camera si compone di un solo articolo, passiamo alla votazione finale.",
            "Il Senato tornerà a riunirsi in seduta pubblica martedì 3 marzo, alle ore 16. Ai sensi del Regolamento, dispongo le votazioni, come richiesto.",
        ])])
        self.assertEqual(quotes_of(dropped), [])
        agenda = claims_of([(1, [
            "PRESIDENTE. Metto ai voti l'articolo 1.", " È approvato.", "",
            "Ordine del giorno", "per la seduta di martedì 3 marzo 2031", "",
            "PRESIDENTE. Sarà discusso il disegno di legge n. 40 sulle ferrovie regionali.",
        ])])
        self.assertEqual(quotes_of(agenda), ["Metto ai voti l'articolo 1. È approvato."])

    def test_committee_opinion_is_not_a_floor_vote(self):
        claims = claims_of([(1, [
            "PRESIDENTE. Passiamo all'emendamento 7.1, su cui la 2a Commissione ha espresso parere contrario.",
            "Metto ai voti l'emendamento 7.1.", " È approvato.",
        ])])
        kinds = {R.decision_type(c["core"].text): " ".join(c["parts"]) for c in claims}
        self.assertEqual(set(kinds), {"parere_commissione", "voto_in_aula"})
        self.assertNotIn("parere", kinds["voto_in_aula"])
        # Senza atto né emendamento non si capisce a che cosa si riferisca il parere.
        self.assertEqual(claims_of([(1, ["PRESIDENTE. La 2a Commissione ha espresso parere contrario."])]), [])

    def test_other_decisions(self):
        claims = claims_of([(1, [
            "PRESIDENTE. La Presidenza dichiara improponibili gli emendamenti 3.1 e 3.2.",
            "Essendo stato accolto dal Governo, l'ordine del giorno G1.1 non verrà posto ai voti.",
        ])])
        self.assertEqual([c["kind"] for c in claims], ["decisione", "decisione"])

    def test_short_sentences_recover_context(self):
        found = quotes_of(claims_of([(1, [
            "BIANCHI (Y). Il fondo per i porti è stato finanziato dal Governo nel 2024. Sono circa 9 milioni di euro.",
        ])]))
        self.assertTrue(any("fondo per i porti" in q and "9 milioni" in q for q in found), found)
        found = quotes_of(claims_of([(1, [
            "BIANCHI (Y). La riforma dei porti prevede due fasi. Prima l'avete rinviata al 2027. La spesa è cresciuta",
            "(Applausi), ma la copertura non è indicata nel testo del decreto.",
        ])]))
        self.assertTrue(any(q.startswith("La riforma dei porti") and "rinviata al 2027." in q for q in found), found)
        self.assertTrue(any("La spesa è cresciuta (Applausi), ma la copertura" in q for q in found), found)

    def test_quantity_pattern_and_hidden_characters(self):
        for text in ("9 mila", "40 euro", "due miliardi", "il 3%", "12 per cento"):
            self.assertTrue(R.QUANTITY.search(text), text)
        self.assertFalse(R.QUANTITY.search("la milionaria"))
        for module in (R, controlli_seduta):
            source = Path(module.__file__).read_text(encoding="utf-8")
            self.assertFalse([c for c in source if ord(c) < 32 and c not in "\n\r\t"])


class Fragments(unittest.TestCase):
    PAGES = {1: ["Metto ai voti l'articolo 1.", "(Segue la vota-", "zione)."], 2: ["Il Senato approva."]}

    def test_order_and_pages(self):
        good = ["Metto ai voti l'articolo 1.", "Il Senato approva."]
        self.assertTrue(R.fragments_in_order(self.PAGES, [1, 2], good))
        self.assertFalse(R.fragments_in_order(self.PAGES, [1, 2], list(reversed(good))))
        self.assertFalse(R.fragments_in_order(self.PAGES, [1], good))
        self.assertFalse(R.fragments_in_order(self.PAGES, [3], good))
        self.assertFalse(R.fragments_in_order(self.PAGES, [1, 2], []))

    def test_fragments_from_quote_when_not_saved(self):
        self.assertEqual(R.quote_fragments({"citazione": "A uno. [...] B due."}), ["A uno.", "B due."])


class SessionControls(unittest.TestCase):
    def test_reports_go_in_the_session_folder(self):
        with tempfile.TemporaryDirectory() as temporary:
            session = Path(temporary)

            def write(name, rows):
                with (session / name).open("w", encoding="utf-8", newline="") as handle:
                    writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
                    writer.writeheader()
                    writer.writerows(rows)

            write("fact_checking_senato.csv", [{"claim_id": "a", "citazione": "I porti sono chiusi.", "sottotitolo_ids": json.dumps(["1", "2"])}])
            base = {"claim_id": "a", "strategia": "s", "query": "q", "provider": "p"}
            write("tentativi_senato.csv", [
                {**base, "attempt_id": "1", "started_at_utc": "1", "outcome": "errore_provider"},
                {**base, "attempt_id": "2", "started_at_utc": "2", "outcome": "evidenza_raccolta"},
            ])
            before = {p.name: p.read_bytes() for p in session.glob("*.csv")}
            summary = controlli_seduta.run_controls(session, {"1": "I porti", "2": "sono chiusi."})
            self.assertEqual(summary["citazioni"], {"corrente:ritrovata": 1})
            self.assertEqual(summary["tentativi_ripetuti"], {"dopo_errore_riuscito": 1})
            self.assertEqual(summary["passaggi_delle_evidenze"], {})
            self.assertEqual(before, {p.name: p.read_bytes() for p in session.glob("*.csv")})
            self.assertEqual(
                sorted(p.name for p in (session / "controllo").iterdir()),
                ["controllo_citazioni.csv", "controllo_fonti.csv", "controllo_passaggi.csv", "controllo_tentativi.csv"],
            )


if __name__ == "__main__":
    unittest.main()
