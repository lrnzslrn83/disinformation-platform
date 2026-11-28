"""I tre casi della prova live del 28/11/2026 sui documenti reali salvati. Nessuna rete.

I dati stanno nella cartella della seduta (non versionata): se mancano, i test vengono saltati.
Gli identificativi compaiono solo qui; il codice di produzione non li conosce.
"""
import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

from workers import selezione_fonti as selector  # noqa: E402

from test_selezione_fonti import fact  # noqa: E402

SESSION = ROOT / "prove/archivio/senato/2026-11-11_seduta_475_verifica"
LEGACY = SESSION / "documenti_cache.json"


@unittest.skipUnless(LEGACY.is_file() and (SESSION / "documenti_cache").is_dir(), "documenti della prova non presenti")
class SavedLiveDocuments(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.legacy = json.loads(LEGACY.read_text(encoding="utf-8"))

    def document(self, url):
        key = hashlib.sha256(url.encode("utf-8")).hexdigest()
        saved = SESSION / "documenti_cache" / f"{key}.json"
        return json.loads(saved.read_text(encoding="utf-8")) if saved.is_file() else self.legacy[key]

    def transmission(self):
        core = ("Comunico che è stato trasmesso dalla Camera dei deputati il seguente disegno di legge: «Conversione in "
                "legge del decreto-legge 28 settembre 2026, n. 167, recante misure urgenti per la circolazione dei "
                "veicoli ad alimentazione diesel appartenenti alla categoria ambientale “EURO 5”» (S. 2091).")
        return fact(core, evento=selector.claim_event(core), identificativi={"decreto": ["167"], "senato": ["2091"]})

    def test_chamber_page_gives_the_transmission_not_the_hearings(self):
        result = selector.assess(self.document("https://www.camera.it/leg19/126?leg=19&idDocumento=3119"), self.transmission())
        self.assertEqual((result["categoria"], result["copertura"]), ("raccolto", "completa"), result["motivo"])
        self.assertIn("2091 Trasmesso dalla Camera", " ".join(result["brano"].split()))
        self.assertNotIn("Audizion", result["frase_pertinente"])

    def test_title_and_entry_into_force_do_not_document_the_transmission(self):
        for url in ("https://www.parlamento.it/841", "https://www.reteambiente.it/normativa/64667"):
            result = selector.assess(self.document(url), self.transmission())
            self.assertEqual(result["categoria"], "non_documenta_evento", (url, result["motivo"]))

    def test_marche_is_not_marco(self):
        core = ("Hanno perso la vita: Balvir Singh, 57 anni, a Fabriano (Ancona); Mauro Vabai, 55 anni, a Capriolo "
                "(Brescia); Marco Bonadiman, 42 anni, a Malcesine (Verona)")
        claim = fact(core, serve_contesto=True, contesto=["Notizie di incidenti mortali sul lavoro."])
        url = ("https://veratv.it/articoli/id-86282/fabriano---tragedia-sul-lavoro-operaio-di-57-anni-muore-"
               "schiacciato-da-una-pressa")
        result = selector.assess(self.document(url), claim)
        found = " ".join(result["elementi_trovati"])
        self.assertIn("Marche", result["brano"])
        self.assertNotIn("Marco", found)
        self.assertIn("voce 1 di 3 dell'elenco (Balvir Singh)", result["parte_coperta"])
        self.assertIn("identità non accertata", " ".join(result["elementi_mancanti"]))

    def test_footer_is_unreadable_and_other_sitting_is_discarded(self):
        self.assertTrue(selector.unreadable_reason(self.document("https://www.youtube.com/watch?v=tV6CsDaJcHA")["text"]))
        other = self.document("https://www.parlamento.it/show-doc?id=0&leg=0&part=doc_dc-ressten_rs-gentit_ddltdcdd-"
                              "intervento_presidente&tipodoc=hotresaula")
        self.assertEqual(selector.unreadable_reason(other["text"]), "")
        minutes = fact("Il processo verbale è approvato.", decisione="verbale", oggetto="processo verbale", seduta="475")
        result = selector.assess(other, minutes)
        self.assertEqual(result["categoria"], "incompatibile")
        self.assertIn("n. 481 invece della n. 475", result["motivo"])

    def bill(self, **values):
        return fact("È approvato.", **{
            "decisione": "voto", "oggetto": "disegno di legge, composto del solo articolo 1", "esito": "positivo",
            "atti": ["2091"], "ramo": "senato", "decreto": "167", "decreto_anno": "2026", "legislatura": 19,
            "seduta": "476", "data_seduta": "17 novembre 2026", **values,
        })

    def test_each_chamber_approval_on_the_three_saved_pages(self):
        pages = {
            "camera": "https://www.camera.it/leg19/126?leg=19&idDocumento=3119",
            "temi": ("https://temi.camera.it/leg19/temi/misure-urgenti-per-la-circolazione-dei-veicoli-ad-"
                     "alimentazione-diesel-appartenenti-alla-categoria-ambientale-euro-5.html"),
            "parlamento": "https://www.parlamento.it/841",
        }
        chamber = self.bill(decisione="gia_approvato", oggetto="disegno di legge", ramo="camera", esito="")
        for name, url in pages.items():
            result = selector.assess(self.document(url), chamber)
            self.assertEqual((result["categoria"], result["copertura"]), ("raccolto", "completa"), (name, result["motivo"]))
            self.assertIn("data: 10 novembre 2026", result["elementi_trovati"], name)
        for name in ("temi", "parlamento"):
            result = selector.assess(self.document(pages[name]), self.bill())
            self.assertEqual((result["categoria"], result["copertura"]), ("raccolto", "completa"), (name, result["motivo"]))
            self.assertIn("data: 17 novembre 2026", result["elementi_trovati"], name)
        only_chamber = selector.assess(self.document(pages["camera"]), self.bill())
        self.assertEqual(only_chamber["categoria"], "non_documenta_decisione", only_chamber["motivo"])


if __name__ == "__main__":
    unittest.main()
