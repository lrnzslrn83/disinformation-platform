"""Archiviazione su HDFS, con sedute inventate e un HDFS in memoria (senza Docker)."""
import csv
import json
import tempfile
import unittest
from pathlib import Path

from workers import archivio_hdfs as a

CLAIM_COLUMNS = ["seduta_id", "claim_id", "fonte_claim", "pagine", "presente_nell_ultima_estrazione",
                 "ricerca_completata", "stato_ricerca", "stato_revisione", "esito_umano", "storico_esiti",
                 "aggiornato_il_utc", "citazione"]
EVIDENCE_COLUMNS = ["seduta_id", "claim_id", "evidence_id", "attempt_ids", "relazione", "storico_selezioni"]
ATTEMPT_COLUMNS = ["seduta_id", "claim_id", "attempt_id", "outcome", "storico_riesami", "motivo"]
SESSION = "sen_19_901_2031_03_03"


def claim(claim_id, seduta=SESSION, **values):
    return {"seduta_id": seduta, "claim_id": claim_id, "fonte_claim": "pdf", "pagine": "[3]",
            "presente_nell_ultima_estrazione": "true", "ricerca_completata": "false", "stato_revisione": "da_revisionare",
            "aggiornato_il_utc": "2031-03-04T10:00:00+00:00", "citazione": 'Testo con "virgolette",\r\nsu due righe', **values}


def attempt(attempt_id, claim_id="c1", seduta=SESSION, **values):
    return {"seduta_id": seduta, "claim_id": claim_id, "attempt_id": attempt_id, "outcome": "nessun_risultato", **values}


def evidence(evidence_id, claim_id="c1", seduta=SESSION, **values):
    return {"seduta_id": seduta, "claim_id": claim_id, "evidence_id": evidence_id, "relazione": "candidata", **values}


def write_csv(path, columns, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


class FakeHdfs:
    def __init__(self):
        self.files, self.folders, self.fail_write, self.fail_rename_to = {}, set(), "", ""

    def exists(self, path):
        return path in self.files or path in self.folders

    def read(self, path):
        return self.files.get(path)

    def write(self, path, data):
        if self.fail_write and path.endswith(self.fail_write):
            raise a.ArchiveError("scrittura interrotta (simulata)")
        self.files[path] = data
        self.makedirs(path.rsplit("/", 1)[0])

    def makedirs(self, path):
        parts = path.strip("/").split("/")
        self.folders.update("/" + "/".join(parts[:i]) for i in range(1, len(parts) + 1))

    def create_lock(self, path):
        if path in self.folders:
            return False
        self.makedirs(path)
        return True

    def rename(self, source, destination):
        if destination == self.fail_rename_to:
            self.fail_rename_to = ""
            raise a.ArchiveError("spostamento interrotto (simulato)")
        if self.exists(destination):
            raise a.ArchiveError("destinazione esistente")
        moved = lambda p: destination + p[len(source):] if p == source or p.startswith(source + "/") else p
        self.files = {moved(p): d for p, d in self.files.items()}
        self.folders = {moved(p) for p in self.folders}
        self.makedirs(destination.rsplit("/", 1)[0])

    def remove_staging(self, path):
        assert "/staging/senato/" in path
        inside = lambda p: p == path or p.startswith(path + "/")
        self.files = {p: d for p, d in self.files.items() if not inside(p)}
        self.folders = {p for p in self.folders if not inside(p)}

    def under(self, prefix):
        return {p: d for p, d in self.files.items() if p.startswith(prefix + "/")}


class SessionCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.hdfs = FakeHdfs()

    def make(self, folder="qualsiasi_nome", claims=None, evidences=(), attempts=(), progress=None,
             sources=("resoconto_ufficiale.pdf",)):
        directory = self.root / folder
        directory.mkdir(exist_ok=True)
        write_csv(directory / "fact_checking_senato.csv", CLAIM_COLUMNS, claims or [claim("c1"), claim("c2")])
        write_csv(directory / "evidenze_senato.csv", EVIDENCE_COLUMNS, list(evidences))
        write_csv(directory / "tentativi_senato.csv", ATTEMPT_COLUMNS, list(attempts))
        for name in sources:
            (directory / name).write_bytes(b"contenuto di " + name.encode())
        if progress is not None:
            (directory / "progress.json").write_text(json.dumps(progress), encoding="utf-8")
        return directory

    def read(self, directory):
        return a.read_session(directory, self.root)

    def publish(self, directory, **options):
        return a.publish(self.read(directory), self.hdfs, **options)


class ReadSessionTest(SessionCase):
    def test_the_identifier_comes_from_the_data_not_from_the_folder(self):
        snapshot = self.read(self.make("nome_senza_numero"))
        self.assertEqual((snapshot.seduta_id, snapshot.folder), (SESSION, "nome_senza_numero"))

    def test_open_claims_and_a_header_only_evidence_file_are_accepted(self):
        snapshot = self.read(self.make())
        counts = a.local_summary(snapshot)["conteggi"]
        self.assertEqual((counts["claim"], counts["evidenze"], counts["claim_correnti_aperti"]), (2, 0, 2))
        self.assertIn("evidenze_senato.csv", snapshot.files)

    def test_current_and_historical_claims_and_their_rows_are_told_apart(self):
        old_format = claim("c3", presente_nell_ultima_estrazione="")  # formato vecchio: non segnato, quindi corrente
        directory = self.make(claims=[claim("c1"), claim("c2", presente_nell_ultima_estrazione="false"), old_format],
                              attempts=[attempt("a1", "c1"), attempt("a2", "c2")])
        counts = a.local_summary(self.read(directory))["conteggi"]
        self.assertEqual((counts["claim_correnti"], counts["claim_storici"]), (2, 1))
        self.assertEqual((counts["tentativi"], counts["tentativi_di_claim_correnti"]), (2, 1))

    def test_inconsistent_data_are_not_published(self):
        cases = {
            "altra seduta": dict(claims=[claim("c1"), claim("c2", seduta="sen_19_902_2031_03_04")]),
            "orfano": dict(attempts=[attempt("a1", "inesistente")]),
            "evidenza di un'altra seduta": dict(evidences=[evidence("e1", seduta="sen_19_902_2031_03_04")]),
            "chiave ripetuta": dict(claims=[claim("c1"), claim("c1")]),
            "progress di un'altra seduta": dict(progress={"seduta_id": "sen_19_902_2031_03_04"}),
            "identificativo inutilizzabile": dict(claims=[claim("c1", seduta="../altra")]),
        }
        for label, content in cases.items():
            with self.subTest(label), self.assertRaises(a.ArchiveError):
                self.read(self.make(**content))

    def test_missing_csv_says_what_to_run(self):
        directory = self.root / "solo_srt"
        directory.mkdir()
        with self.assertRaisesRegex(a.ArchiveError, "fact_checking_senato.ipynb"):
            self.read(directory)

    def test_the_source_in_use_is_chosen_from_the_current_claims(self):
        both = ("resoconto_ufficiale.pdf", "trascrizione_completa.srt")
        snapshot = self.read(self.make(sources=both))
        self.assertEqual([(s["tipo"], s["ruolo"]) for s in snapshot.sources], [("pdf", "corrente")])
        self.assertNotIn("trascrizione_completa.srt", snapshot.files)
        historical = claim("c9", fonte_claim="srt", pagine="", presente_nell_ultima_estrazione="false")
        snapshot = self.read(self.make(claims=[claim("c1"), historical], sources=both))
        self.assertEqual([(s["tipo"], s["ruolo"]) for s in snapshot.sources], [("pdf", "corrente"), ("srt", "storica")])

    def test_srt_session_and_missing_or_contradictory_source(self):
        srt = [claim("c1", fonte_claim="srt", pagine="")]
        snapshot = self.read(self.make("a", claims=srt, sources=("trascrizione_completa.srt",)))
        self.assertEqual(snapshot.sources[0]["file"], "trascrizione_completa.srt")
        with self.assertRaisesRegex(a.ArchiveError, "non è nella cartella"):
            self.read(self.make("b", claims=srt))
        with self.assertRaisesRegex(a.ArchiveError, "dichiara"):
            self.read(self.make("c", progress={"extraction": {"fonte": "srt"}}))

    def test_hdfs_root_must_be_a_plain_absolute_path(self):
        for wrong in ("C:/Program Files/Git/disinformation", "relativa", "/a/../b", "/con spazi"):
            with self.subTest(wrong), self.assertRaises(a.ArchiveError):
                a.hdfs_paths(wrong, SESSION)


class PublishTest(SessionCase):
    CURRENT = f"/disinformation/raw/senato/{SESSION}"
    HISTORY = f"/disinformation/storico/senato/{SESSION}"

    def test_reload_updates_without_duplicates_and_keeps_the_previous_version(self):
        directory = self.make(attempts=[attempt("a1")])
        first = self.publish(directory)
        self.assertEqual(first["azione"], "creata")
        self.assertEqual(self.publish(directory), {"azione": "invariata", "versione": first["versione"], "percorso": self.CURRENT})
        before = self.hdfs.under(self.CURRENT)
        self.make(claims=[claim("c1", ricerca_completata="true"), claim("c2"), claim("c3")],
                  attempts=[attempt("a1"), attempt("a2", "c2")], evidences=[evidence("e1")])
        second = self.publish(directory)
        self.assertEqual(second["azione"], "aggiornata")
        current = self.hdfs.under(self.CURRENT)
        self.assertEqual(len(current), 5)  # tre CSV, fonte, manifest: una sola copia
        self.assertEqual(len(a.parse_csv(current[f"{self.CURRENT}/tentativi_senato.csv"], "t")[1]), 2)
        archived = self.hdfs.under(f"{self.HISTORY}/{first['versione']}")
        self.assertEqual({p.rsplit('/', 1)[1]: d for p, d in archived.items()},
                         {p.rsplit('/', 1)[1]: d for p, d in before.items()})
        self.assertFalse(self.hdfs.under("/disinformation/staging/senato"))

    def test_other_sessions_are_not_touched(self):
        other_id = "sen_19_902_2031_03_04"
        other = self.make("altra", claims=[claim("c1", seduta=other_id)])
        self.publish(other)
        snapshot = dict(self.hdfs.under(f"/disinformation/raw/senato/{other_id}"))
        directory = self.make()
        self.publish(directory)
        self.make(claims=[claim("c1"), claim("c2"), claim("c3")])
        self.publish(directory)
        self.assertEqual(self.hdfs.under(f"/disinformation/raw/senato/{other_id}"), snapshot)

    def test_a_damaged_copy_is_replaced_only_on_request_and_kept_in_history(self):
        directory = self.make()
        self.publish(directory)
        damaged = self.hdfs.files[f"{self.CURRENT}/evidenze_senato.csv"] + b"riga estranea\r\n"
        self.hdfs.files[f"{self.CURRENT}/evidenze_senato.csv"] = damaged
        with self.assertRaisesRegex(a.ArchiveError, "non corrisponde più al suo manifest"):
            self.publish(directory)
        repaired = self.publish(directory, allow_removals=True)
        self.assertEqual(self.hdfs.files[f"{self.CURRENT}/evidenze_senato.csv"],
                         (directory / "evidenze_senato.csv").read_bytes())
        self.assertEqual(self.hdfs.files[f"{repaired['precedente_archiviata_in']}/evidenze_senato.csv"], damaged)

    def test_same_session_from_another_folder_is_refused_unless_asked(self):
        self.publish(self.make("buona"))
        before = dict(self.hdfs.files)
        copy = self.make("copia")
        with self.assertRaisesRegex(a.ArchiveError, "viene dalla cartella «buona»"):
            self.publish(copy)
        self.assertEqual(self.hdfs.files, before)
        self.assertEqual(self.publish(copy, allow_other_folder=True)["azione"], "aggiornata")

    def test_a_copy_that_would_lose_data_is_refused(self):
        full = dict(claims=[claim("c1", stato_revisione="rivista", esito_umano="supportata", storico_esiti='[{"v":1}]',
                                  aggiornato_il_utc="2031-03-05T10:00:00+00:00"), claim("c2")],
                    attempts=[attempt("a1", storico_riesami='[{"v":1}]'), attempt("a2")], evidences=[evidence("e1")])
        directory = self.make(**full)
        self.publish(directory)
        stale = {
            "attempt_id presenti": dict(full, attempts=full["attempts"][:1]),
            "evidence_id presenti": dict(full, evidences=[]),
            "revisioni umane": dict(full, claims=[claim("c1", storico_esiti='[{"v":1}]',
                                    aggiornato_il_utc="2031-03-05T10:00:00+00:00"), claim("c2")]),
            "storico_esiti più corto": dict(full, claims=[{**full["claims"][0], "storico_esiti": ""}, claim("c2")]),
            "storico_riesami più corto": dict(full, attempts=[attempt("a1"), attempt("a2")]),
            "copia più vecchia": dict(full, claims=[
                {**full["claims"][0], "aggiornato_il_utc": "2031-03-01T10:00:00+00:00"}, claim("c2")]),
        }
        before = dict(self.hdfs.files)
        for message, content in stale.items():
            with self.subTest(message), self.assertRaisesRegex(a.ArchiveError, message):
                self.publish(self.make(**content))
            self.assertEqual(self.hdfs.files, before)
        accepted = self.publish(self.make(**stale["attempt_id presenti"]), allow_removals=True)
        self.assertTrue(self.hdfs.under(accepted["precedente_archiviata_in"]))

    def test_a_failed_upload_leaves_the_current_version_and_releases_the_lock(self):
        directory = self.make()
        self.publish(directory)
        before = dict(self.hdfs.files)
        self.make(claims=[claim("c1"), claim("c2"), claim("c3")])
        for attribute, value in (("fail_write", "tentativi_senato.csv"), ("fail_rename_to", self.CURRENT)):
            setattr(self.hdfs, attribute, value)
            with self.subTest(attribute), self.assertRaises(a.ArchiveError):
                self.publish(directory)
            self.assertEqual(self.hdfs.files, before)
            self.hdfs.fail_write = ""
        self.assertEqual(self.publish(directory)["azione"], "aggiornata")

    def test_a_second_upload_of_the_same_session_waits_for_the_lock(self):
        self.hdfs.makedirs(f"/disinformation/staging/senato/{SESSION}.lock")
        with self.assertRaisesRegex(a.ArchiveError, "in corso"):
            self.publish(self.make())

    def test_a_folder_not_created_by_this_flow_is_not_replaced(self):
        self.hdfs.write(f"{self.CURRENT}/altro.txt", b"x")
        with self.assertRaisesRegex(a.ArchiveError, "non si tocca"):
            self.publish(self.make())


class CompareTest(SessionCase):
    def report(self, snapshot):
        local = a.local_summary(snapshot)
        return {"sedute": {SESSION: {**local, "integrita": {"orfani": 0}, "sottocartelle": []}},
                "tra_sedute": {"ripetuti": 0}}

    def test_every_difference_is_reported(self):
        snapshot = self.read(self.make(attempts=[attempt("a1", motivo="riga uno\r\nriga due")]))
        self.assertEqual(a.compare(snapshot, self.report(snapshot)), [])
        report = self.report(snapshot)
        seduta = report["sedute"][SESSION]
        seduta["tabelle"]["tentativi_senato.csv"] = {**seduta["tabelle"]["tentativi_senato.csv"], "righe": ["altra"]}
        seduta["conteggi"] = {**seduta["conteggi"], "claim_correnti": 1}
        seduta["integrita"] = {"orfani": 2}
        report["tra_sedute"] = {"ripetuti": 1}
        text = " | ".join(a.compare(snapshot, report))
        for expected in ("non ritrovate identiche", "claim_correnti", "orfani = 2", "ripetuti = 1"):
            self.assertIn(expected, text)


if __name__ == "__main__":
    unittest.main()
