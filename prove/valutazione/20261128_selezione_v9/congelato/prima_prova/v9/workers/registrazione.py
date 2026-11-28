"""Scheda di una registrazione della Web TV: da dove viene l'audio, quando è stato preso e che evento è.

La scrive senatoweb_retrieval.ipynb accanto alla trascrizione (registrazione.json). I fatti sulla ripresa restano
quelli della prima scrittura; tipo e titolo dell'evento si possono completare dopo. Non esiste un numero di seduta:
l'identificativo dei dati resta quello calcolato dal fact-checking.
"""
from __future__ import annotations

import json
import re
import wave
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

FILE_NAME = "registrazione.json"
# "" = non indicato. Solo "seduta_assemblea" e "commissione" sono lavori parlamentari.
EVENT_TYPES = ("", "seduta_assemblea", "commissione", "congresso", "convegno", "cerimonia", "repertorio", "altro")
DESCRIPTIVE = ("tipo_evento", "titolo_evento", "note_evento")
# Colonne che il fact-checking copia nei claim estratti dall'SRT: nome nel claim -> nome nella scheda.
CLAIM_COLUMNS = {
    "evento_tipo": "tipo_evento",
    "evento_titolo": "titolo_evento",
    "evento_canale": "canale",
    "registrazione_avviata_il": "avviata_il",
}
HLS_SEGMENT = re.compile(r"Opening '[^']*?(\d{4}-\d{2}-\d{2})-(\d{2})-(\d{2})-(\d{2})\.ts' for reading")


def channel_from_url(url: str) -> str:
    """Il nome del canale è la cartella della playlist: .../SENATO_1_001/playlist.m3u8."""
    parts = url.split("?")[0].rstrip("/").split("/")
    return parts[-2] if len(parts) > 3 else ""


def first_live_segment(ffmpeg_log: str) -> str:
    """Data e ora scritte nel nome del primo segmento HLS aperto (orologio del server, senza fuso); "" se non ci sono."""
    match = HLS_SEGMENT.search(ffmpeg_log)
    return "{}T{}:{}:{}".format(*match.groups()) if match else ""


def local_time(docker_timestamp: str) -> str:
    """Orario di Docker (UTC, nanosecondi) nel fuso di questo computer; "" se il contenitore non l'ha registrato."""
    if not docker_timestamp or docker_timestamp.startswith("0001-"):
        return ""
    clean = re.sub(r"(\.\d{6})\d*", r"\1", docker_timestamp).replace("Z", "+00:00")
    return datetime.fromisoformat(clean).astimezone().isoformat(timespec="seconds")


def audio_seconds(files: Iterable[Path]) -> float:
    total = 0.0
    for path in files:
        with wave.open(str(path), "rb") as audio:
            total += audio.getnframes() / audio.getframerate()
    return round(total, 3)


def load(directory: Path | str) -> dict[str, Any]:
    path = Path(directory) / FILE_NAME
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def save(directory: Path | str, facts: dict[str, Any], **descriptive: str) -> dict[str, Any]:
    """Crea o completa la scheda. Un fatto già scritto non cambia; una descrizione vuota non cancella quella salvata."""
    unknown = set(descriptive) - set(DESCRIPTIVE)
    if unknown:
        raise ValueError(f"Campi descrittivi sconosciuti: {sorted(unknown)}")
    if descriptive.get("tipo_evento", "") not in EVENT_TYPES:
        raise ValueError(f"Tipo di evento {descriptive['tipo_evento']!r}: usare uno di {', '.join(EVENT_TYPES[1:])}.")
    stored = load(directory)
    if stored.get("stream_url") and facts.get("stream_url") not in ("", None, stored["stream_url"]):
        raise ValueError(
            f"La scheda di questa cartella riguarda {stored['stream_url']}, non {facts['stream_url']}: "
            "per un'altra diretta usare un RUN_NAME nuovo."
        )
    card = {"versione_scheda": 1, **stored}
    for name, value in facts.items():
        if card.get(name) in (None, ""):
            card[name] = value
    for name in DESCRIPTIVE:
        card[name] = descriptive.get(name, "").strip() or card.get(name, "")
    path = Path(directory) / FILE_NAME
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(card, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)
    return card


def claim_fields(directory: Path | str) -> dict[str, str]:
    """I valori da copiare nei claim; tutti vuoti per una cartella senza scheda."""
    card = load(directory)
    return {column: str(card.get(name) or "") for column, name in CLAIM_COLUMNS.items()}
