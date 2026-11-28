"""Dal claim alla diretta: ritaglia dall'audio registrato il punto indicato dai timestamp SRT di un claim.

    python -m workers.riascolta <claim_id> [--seduta <id>]

Il claim, con i suoi timestamp, viene letto dall'indice (lo stesso della dashboard); la cartella della registrazione
dal manifest su HDFS. L'audio resta solo sul computer che ha registrato: il comando non lo carica da nessuna parte.
Il ritaglio va ascoltato: il comando non stabilisce se il testo corrisponde alle parole.
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
import wave
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from workers import archivio_hdfs, es_claim, registrazione

TIMESTAMP = re.compile(r"(\d+):(\d{2}):(\d{2})[,.](\d{3})")
MARGIN_SECONDS = 2.0


class ListenError(RuntimeError):
    """Non si può risalire all'audio; il messaggio dice che cosa manca."""


def seconds(timestamp: str) -> float:
    match = TIMESTAMP.fullmatch((timestamp or "").strip())
    if not match:
        raise ListenError(f"Timestamp SRT non leggibile: {timestamp!r}")
    hours, minutes, whole, thousandths = (int(part) for part in match.groups())
    return hours * 3600 + minutes * 60 + whole + thousandths / 1000


def segment_table(directory: Path) -> list[tuple[Path, float, float]]:
    """(file WAV, inizio, fine) nella linea del tempo dell'SRT completo, da segmenti.csv."""
    listing = directory / "segmenti.csv"
    if not listing.is_file():
        raise ListenError(f"In {directory} manca segmenti.csv: la cartella non contiene una registrazione.")
    with listing.open("r", encoding="utf-8", newline="") as handle:
        return [(directory / Path(row[0]).name, float(row[1]), float(row[2])) for row in csv.reader(handle) if row]


def cut(directory: Path, start: float, end: float, destination: Path, margin: float = MARGIN_SECONDS) -> dict[str, Any]:
    """Scrive in `destination` l'audio fra start e end (con margine), anche a cavallo di due segmenti."""
    segments = segment_table(directory)
    if not segments or start >= segments[-1][2] or end <= start:
        raise ListenError(f"L'intervallo {start:.2f}-{end:.2f} s non sta nell'audio registrato.")
    first, last = max(0.0, start - margin), min(segments[-1][2], end + margin)
    frames, parameters, origin = [], None, None
    for path, left, right in segments:
        if right <= first or left >= last:
            continue
        if not path.is_file():
            raise ListenError(f"Manca il segmento audio {path.name} in {directory}.")
        with wave.open(str(path), "rb") as audio:
            parameters = parameters or audio.getparams()
            begin = int(max(0.0, first - left) * audio.getframerate())
            stop = min(audio.getnframes(), int((last - left) * audio.getframerate()))
            audio.setpos(min(begin, audio.getnframes()))
            frames.append(audio.readframes(max(0, stop - begin)))
        if origin is None and right > start:  # il segmento in cui comincia il claim
            origin = (path.name, round(max(0.0, start - left), 2))
    destination.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(destination), "wb") as clip:
        clip.setparams(parameters)
        clip.writeframes(b"".join(frames))
    return {"ritaglio": destination, "da": first, "a": last, "segmento": origin[0], "secondo_nel_segmento": origin[1]}


def broadcast_time(card: dict[str, Any], offset: float) -> str:
    """Orario stimato della diretta: nome del primo segmento HLS più l'offset (precisione di circa un segmento)."""
    start = card.get("primo_segmento_diretta")
    return (datetime.fromisoformat(start) + timedelta(seconds=offset)).strftime("%Y-%m-%d %H:%M:%S") if start else ""


def find_claim(es: Any, alias: str, claim_id: str, session: str | None) -> dict[str, Any]:
    clauses = [{"term": {"claim_id": claim_id}}] + ([{"term": {"seduta_id": session}}] if session else [])
    hits = es.request("POST", f"/{alias}/_search", {"query": {"bool": {"filter": clauses}}, "size": 2})["hits"]["hits"]
    if len(hits) != 1:
        raise ListenError(f"{'Nessun' if not hits else 'Più di un'} documento con claim_id {claim_id}" +
                          (": aggiungere --seduta." if hits else " nell'indice."))
    return hits[0]["_source"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("claim_id")
    parser.add_argument("--seduta")
    parser.add_argument("--alias", default=es_claim.ALIAS)
    parser.add_argument("--es-url", default=es_claim.LOCAL_URL)
    parser.add_argument("--cartella", help="cartella della registrazione, se non è quella da cui è stata archiviata")
    options = parser.parse_args(argv)
    try:
        claim = find_claim(es_claim.Elasticsearch(options.es_url), options.alias, options.claim_id, options.seduta)
        if claim.get("fonte_claim") != "srt":
            raise ListenError(f"Il claim viene da {claim.get('fonte_claim') or 'una fonte non nota'}: "
                              f"{claim.get('riferimento_fonte')}. Non ha audio da riascoltare.")
        folder = options.cartella or claim.get("cartella_origine") or ""
        directory = Path(folder) if Path(folder).is_absolute() else archivio_hdfs.REPOSITORY_ROOT / folder
        if not (directory / "segmenti.csv").is_file():
            raise ListenError(f"La registrazione non è in «{folder}» su questo computer: indicarla con --cartella.")
        start, end = seconds(claim["timestamp_inizio"]), seconds(claim["timestamp_fine"])
        clip = cut(directory, start, end, directory / "riascolto" / f"{claim['claim_id']}.wav")
    except (ListenError, es_claim.IndexingError, OSError) as error:
        print(f"ERRORE: {error}", file=sys.stderr)
        return 1
    card = registrazione.load(directory)
    print(f"Seduta o registrazione: {claim['seduta_id']}")
    print(f"Evento: {claim.get('evento_titolo') or 'titolo non registrato'}"
          f" | tipo: {claim.get('evento_tipo') or 'non indicato'} | canale: {claim.get('evento_canale') or '-'}")
    print(f"Citazione trascritta: {claim['citazione']}")
    print(f"Timestamp SRT: {claim['timestamp_inizio']} - {claim['timestamp_fine']}")
    print(f"Audio: {clip['segmento']} dal secondo {clip['secondo_nel_segmento']}")
    if broadcast_time(card, start):
        print(f"Orario stimato della diretta: {broadcast_time(card, start)} (precisione di circa 10 secondi)")
    print(f"Ritaglio da ascoltare ({clip['da']:.1f}-{clip['a']:.1f} s): {clip['ritaglio']}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
