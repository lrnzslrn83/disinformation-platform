"""Unisce gli SRT con la stessa cella del notebook Web TV, nella sola cartella di valutazione."""
import contextlib, csv, io, json, re, shutil, sys
from dataclasses import dataclass
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8")
out = Path("prove/valutazione/20261128_selettore_v7/sessioni/srt_senato_1h")
shutil.copy2("prove/live/senato_1h/segmenti.csv", out / "segmenti.csv")
cells = json.loads(Path("notebooks/senatoweb_retrieval.ipynb").read_text(encoding="utf-8"))["cells"]
space = {"__name__": "cella", "dataclass": dataclass, "re": re, "csv": csv, "json": json, "Path": Path,
         "OUTPUT_DIRECTORY": out, "available_audio": [out / f"minuto_{n:03d}.wav" for n in range(2, 24)],
         "recording_card": {"tipo_evento": "", "titolo_evento": "", "audio_secondi": 1280}, "run_name": "senato_1h",
         "STREAM_URL": "", "LANGUAGE": "it", "WHISPER_MODEL": "base"}
exec(compile("".join(cells[15]["source"]).replace("@dataclass", "@dataclass"), "cella15", "exec"), space)
