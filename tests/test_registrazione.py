"""Scheda della registrazione, passaggio dei suoi campi nella pipeline e riascolto (senza Docker né rete)."""
import contextlib
import io
import json
import tempfile
import unittest
import wave
from pathlib import Path

from workers import es_claim, kibana_dashboard, registrazione, riascolta

ROOT = Path(__file__).resolve().parents[1]
URL = "https://esempio.invalid/CANALE_9_001/playlist.m3u8"


def notebook_source(name):
    cells = json.loads((ROOT / "notebooks" / name).read_text(encoding="utf-8"))["cells"]
    return ["".join(cell["source"]) for cell in cells if cell["cell_type"] == "code"]


class CardTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary.name)

    def tearDown(self):
        self.temporary.cleanup()

    def test_channel_segment_time_and_docker_time_come_from_the_recording(self):
        self.assertEqual(registrazione.channel_from_url(URL), "CANALE_9_001")
        log = ("[in#0] Opening 'https://esempio.invalid/CANALE_9_001/288p/chunklist.m3u8' for reading\n"
               "[in#0] Opening 'https://esempio.invalid/x/288p-77-2031-02-03-09-05-07.ts' for reading\n"
               "[in#0] Opening 'https://esempio.invalid/x/288p-77-2031-02-03-09-05-17.ts' for reading\n")
        self.assertEqual(registrazione.first_live_segment(log), "2031-02-03T09:05:07")
        self.assertEqual(registrazione.first_live_segment("nessun segmento"), "")
        self.assertEqual(registrazione.local_time("0001-01-01T00:00:00Z"), "")
        self.assertTrue(registrazione.local_time("2031-02-03T08:05:00.123456789Z").startswith("2031-02-03T"))

    def test_facts_stay_and_the_description_can_be_completed_later(self):
        registrazione.save(self.directory, {"stream_url": URL, "avviata_il": "A"}, tipo_evento="")
        card = registrazione.save(self.directory, {"stream_url": URL, "avviata_il": "B"},
                                  tipo_evento="congresso", titolo_evento="Titolo di prova")
        self.assertEqual((card["avviata_il"], card["tipo_evento"]), ("A", "congresso"))
        card = registrazione.save(self.directory, {}, tipo_evento="", titolo_evento="")
        self.assertEqual(card["titolo_evento"], "Titolo di prova")
        self.assertNotIn("numero_seduta", card)
        with self.assertRaises(ValueError):
            registrazione.save(self.directory, {"stream_url": URL.replace("9_001", "9_002")})
        with self.assertRaises(ValueError):
            registrazione.save(self.directory, {}, tipo_evento="congreso")

    def test_a_folder_without_a_card_gives_empty_columns(self):
        self.assertEqual(set(registrazione.claim_fields(self.directory).values()), {""})


class PipelineTest(unittest.TestCase):
    def test_the_columns_reach_the_notebook_the_index_and_the_dashboard(self):
        source = "\n".join(notebook_source("fact_checking_senato.ipynb"))
        self.assertIn("registrazione.claim_fields(RUN_DIRECTORY)", source)
        self.assertIn("*registrazione.CLAIM_COLUMNS", source)
        for name in registrazione.CLAIM_COLUMNS:
            self.assertIn(f'    "{name}",', source)
            self.assertIn(name, es_claim.mappings()["properties"])
        self.assertIn("evento_titolo", [field for field, _ in kibana_dashboard.TABLE_COLUMNS])

    def test_rerunning_the_acquisition_notebook_never_records_over_saved_audio(self):
        cells = notebook_source("senatoweb_retrieval.ipynb")
        recording = next(cell for cell in cells if "ffmpeg_command = [" in cell)
        calls = []
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            (directory / "minuto_001.wav").write_bytes(b"audio")
            environment = {
                "OUTPUT_DIRECTORY": directory, "RECORDING_CONTAINER": "prova", "RUN_DETACHED": True,
                "docker_output": lambda arguments, **_: calls.append(arguments) or "",
                "run_command": lambda arguments, **_: calls.append(arguments),
            }
            with contextlib.redirect_stdout(io.StringIO()):
                exec(compile(recording, "registrazione", "exec"), environment)
            self.assertEqual((directory / "minuto_001.wav").read_bytes(), b"audio")
        self.assertTrue(calls)
        self.assertFalse([call for call in calls if "run" in call or "rm" in call], calls)


class ListenTest(unittest.TestCase):
    def test_the_clip_follows_the_srt_time_across_two_segments(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            for number, value in ((1, 1), (2, 2)):
                with wave.open(str(directory / f"minuto_{number:03d}.wav"), "wb") as audio:
                    audio.setparams((1, 2, 100, 0, "NONE", "not compressed"))
                    audio.writeframes(bytes([value, 0]) * 1000)  # 10 secondi
            (directory / "segmenti.csv").write_text(
                "minuto_001.wav,0.000000,10.000000\nminuto_002.wav,10.000000,20.000000\n", encoding="utf-8")
            result = riascolta.cut(directory, riascolta.seconds("00:00:09,000"), riascolta.seconds("00:00:12,000"),
                                   directory / "ritaglio.wav", margin=0.5)
            with wave.open(str(result["ritaglio"]), "rb") as clip:
                data = clip.readframes(clip.getnframes())
            self.assertEqual(data, bytes([1, 0]) * 150 + bytes([2, 0]) * 250)
            self.assertEqual((result["segmento"], result["secondo_nel_segmento"]), ("minuto_001.wav", 9.0))
            result = riascolta.cut(directory, 12.0, 13.0, directory / "ritaglio.wav")
            self.assertEqual((result["segmento"], result["secondo_nel_segmento"]), ("minuto_002.wav", 2.0))
            with self.assertRaises(riascolta.ListenError):
                riascolta.cut(directory, 25.0, 26.0, directory / "fuori.wav")

    def test_the_broadcast_time_needs_the_first_segment_time(self):
        self.assertEqual(riascolta.broadcast_time({"primo_segmento_diretta": "2031-02-03T09:05:07"}, 65.4),
                         "2031-02-03 09:06:12")
        self.assertEqual(riascolta.broadcast_time({}, 65.4), "")


if __name__ == "__main__":
    unittest.main()
