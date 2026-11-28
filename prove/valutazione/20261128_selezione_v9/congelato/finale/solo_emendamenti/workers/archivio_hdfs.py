"""Archivia una seduta del fact-checking su HDFS e la ricontrolla con PySpark.

    python -m workers.archivio_hdfs --session prove/archivio/senato/<cartella>

Non modifica la cartella della seduta e non fa ricerche. HDFS e Spark sono quelli di docker-compose.yml, usati
con `docker exec` (i container devono essere avviati). Su HDFS, per ogni seduta:

    <base>/raw/senato/<seduta_id>/                versione corrente: i tre CSV, la fonte e manifest.json
    <base>/storico/senato/<seduta_id>/<versione>/ versioni precedenti, mai cancellate
    <base>/staging/senato/                        caricamento in corso e blocco per seduta

Chi legge <base>/raw/senato/* trova quindi una sola copia di ogni seduta.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BASE = "/disinformation"
NAMENODE = "disinfo-namenode"
SPARK_MASTER = "disinfo-spark-master"
SPARK_URL = "spark://spark-master:7077"
SPARK_JOB = Path(__file__).with_name("spark_controllo_sedute.py")
# Limite applicato dentro il container: se il comando sul computer viene interrotto, il job non resta ad occupare
# i core del worker (il controllo successivo resterebbe in attesa).
SPARK_TIMEOUT_SECONDS = 600
MANIFEST = "manifest.json"
REPORT_MARKER = "@@CONTROLLO_SEDUTE@@"
SEPARATOR = "\u001f"
# tabella -> (file, chiave, colonna con lo storico)
TABLES = {
    "claim": ("fact_checking_senato.csv", "claim_id", "storico_esiti"),
    "evidenze": ("evidenze_senato.csv", "evidence_id", "storico_selezioni"),
    "tentativi": ("tentativi_senato.csv", "attempt_id", "storico_riesami"),
}
SOURCE_FILES = {"pdf": "resoconto_ufficiale.pdf", "srt": "trascrizione_completa.srt"}
SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,120}")
UNREVIEWED = {"", "da_revisionare"}

csv.field_size_limit(10**8)


class ArchiveError(RuntimeError):
    """Il caricamento non può procedere; il messaggio dice che cosa controllare. Su HDFS non cambia nulla."""


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# --- Lettura della cartella locale ------------------------------------------------------------------

def parse_csv(data: bytes, name: str) -> tuple[list[str], list[dict[str, str]]]:
    try:
        reader = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
        lines = [line for line in reader if line]
    except (UnicodeDecodeError, csv.Error) as error:
        raise ArchiveError(f"{name} non è un CSV UTF-8 leggibile: {error}") from error
    if not lines:
        raise ArchiveError(f"{name} è vuoto: manca anche l'intestazione.")
    header = lines[0]
    if len(set(header)) != len(header) or not all(header):
        raise ArchiveError(f"{name}: intestazione con colonne ripetute o senza nome.")
    wrong = sum(len(line) != len(header) for line in lines[1:])
    if wrong:
        raise ArchiveError(f"{name}: {wrong} righe con un numero di campi diverso dall'intestazione.")
    return header, [dict(zip(header, line)) for line in lines[1:]]


def is_current(claim: dict[str, str]) -> bool:
    """Stessa regola del notebook: è storico solo ciò che è segnato 'false' (i formati vecchi non lo segnano)."""
    return (claim.get("presente_nell_ultima_estrazione") or "true").lower() != "false"


def is_reviewed(claim: dict[str, str]) -> bool:
    return (claim.get("stato_revisione") or "") not in UNREVIEWED


def claim_source(claim: dict[str, str]) -> str:
    if claim.get("fonte_claim") in SOURCE_FILES:
        return claim["fonte_claim"]
    if claim.get("pagine") or claim.get("pagina"):
        return "pdf"
    if (claim.get("sottotitolo_ids") or "[]") != "[]" or claim.get("sottotitolo_id"):
        return "srt"
    return ""


def declared_source(progress: dict[str, Any]) -> str:
    for value in ((progress.get("extraction") or {}).get("fonte"), (progress.get("transcript") or {}).get("mode")):
        if value in SOURCE_FILES:
            return value
    return ""


def source_check(kind: str, data: bytes, progress: dict[str, Any]) -> str:
    """Il file è quello da cui sono stati estratti i claim? Si può dire solo se l'impronta salvata è ricalcolabile."""
    extraction = progress.get("extraction") or {}
    if kind != "pdf" or extraction.get("fonte") != "pdf" or not extraction.get("fingerprint"):
        return "non verificabile: nessuna impronta dell'estrazione ricalcolabile"
    from workers import resoconto_senato

    expected = hashlib.sha256(f"pdf|{resoconto_senato.EXTRACTOR_VERSION}|{digest(data)}".encode()).hexdigest()
    if expected == extraction["fingerprint"]:
        return "coincide con l'impronta dell'ultima estrazione"
    return "impronta diversa: file cambiato oppure estrazione fatta con un'altra versione dell'estrattore"


@dataclass
class Snapshot:
    """I file di una seduta letti una volta sola: ciò che si controlla è esattamente ciò che si carica."""

    directory: Path
    folder: str
    seduta_id: str
    files: dict[str, bytes]
    tables: dict[str, tuple[list[str], list[dict[str, str]]]]
    sources: list[dict[str, str]]
    warnings: list[str] = field(default_factory=list)


def folder_label(directory: Path, root: Path) -> str:
    """Percorso relativo al repository: finisce nel manifest, quindi niente percorsi personali del computer."""
    try:
        return directory.relative_to(root).as_posix()
    except ValueError:
        return "esterna/" + directory.name


def structural_problems(tables: dict[str, tuple[list[str], list[dict[str, str]]]], seduta_id: str) -> list[str]:
    """Ciò che rende i dati inutilizzabili: con uno di questi problemi non si pubblica."""
    problems = []
    claim_ids = {row.get("claim_id", "") for row in tables["claim"][1]}
    for table, (name, key, _) in TABLES.items():
        header, rows = tables[table]
        missing = {"seduta_id", "claim_id", key} - set(header)
        if missing:
            problems.append(f"{name}: mancano le colonne {sorted(missing)}")
            continue
        keys = [row[key] for row in rows]
        if not all(keys) or len(set(keys)) != len(keys):
            problems.append(f"{name}: {key} vuoti o ripetuti")
        others = sorted({row["seduta_id"] for row in rows} - {seduta_id})
        if others:
            problems.append(f"{name}: righe di un'altra seduta {others}")
        orphans = sum(row["claim_id"] not in claim_ids for row in rows)
        if orphans:
            problems.append(f"{name}: {orphans} righe riferite a un claim_id che non è tra i claim della seduta")
    return problems


def read_session(session_directory: Path | str, repository_root: Path = REPOSITORY_ROOT) -> Snapshot:
    directory = Path(session_directory)
    if not directory.is_absolute():
        directory = repository_root / directory
    directory = directory.resolve()
    if not directory.is_dir():
        raise ArchiveError(f"La cartella non esiste: {directory}")
    names = [name for name, _, _ in TABLES.values()]
    absent = [name for name in names if not (directory / name).is_file()]
    if absent:
        raise ArchiveError(
            f"In {directory} mancano {', '.join(absent)}. Eseguire prima fact_checking_senato.ipynb con questa "
            "SESSION_DIRECTORY (anche con SEARCH_ENABLED = False)."
        )
    files = {name: (directory / name).read_bytes() for name in names}
    tables = {table: parse_csv(files[name], name) for table, (name, _, _) in TABLES.items()}
    claims = tables["claim"][1]
    if not claims:
        raise ArchiveError("fact_checking_senato.csv non contiene claim.")

    progress_path = directory / "progress.json"
    try:
        progress = json.loads(progress_path.read_text(encoding="utf-8-sig")) if progress_path.is_file() else {}
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ArchiveError(f"progress.json non leggibile: {error}") from error

    # Identificativo della seduta: quello scritto nei dati, mai il nome della cartella.
    identifiers = {row.get("seduta_id", "") for row in claims}
    if len(identifiers) != 1:
        raise ArchiveError(f"I claim hanno seduta_id diversi: {sorted(identifiers)}")
    seduta_id = identifiers.pop()
    if not SAFE_ID.fullmatch(seduta_id):
        raise ArchiveError(f"seduta_id assente o non utilizzabile come nome di cartella: {seduta_id!r}")
    if progress.get("seduta_id") not in (None, "", seduta_id):
        raise ArchiveError(f"progress.json è della seduta {progress['seduta_id']}, i claim di {seduta_id}.")
    problems = structural_problems(tables, seduta_id)
    if problems:
        raise ArchiveError("I tre CSV non sono coerenti: " + "; ".join(problems))

    # Fonte usata: quella dei claim correnti, confrontata con ciò che dichiara l'ultima esecuzione.
    current = {claim_source(row) for row in claims if is_current(row)} - {""}
    declared = declared_source(progress)
    if len(current) > 1:
        raise ArchiveError(f"I claim correnti vengono da fonti diverse: {sorted(current)}.")
    if current and declared and declared not in current:
        raise ArchiveError(f"I claim correnti vengono da {sorted(current)[0]}, progress.json dichiara {declared}.")
    kind = next(iter(current), declared)
    if not kind:
        raise ArchiveError("Dai claim e da progress.json non si capisce se la fonte è il PDF o l'SRT.")
    sources, warnings = [], []
    historical = {claim_source(row) for row in claims} - {"", kind}
    for source_kind, role in [(kind, "corrente"), *((other, "storica") for other in sorted(historical))]:
        name = SOURCE_FILES[source_kind]
        if not (directory / name).is_file():
            if role == "corrente":
                raise ArchiveError(f"La fonte usata è {name}, ma il file non è nella cartella.")
            warnings.append(f"alcuni claim storici vengono da {name}, che non è nella cartella")
            continue
        files[name] = (directory / name).read_bytes()
        check = source_check(source_kind, files[name], progress) if role == "corrente" else "non verificata"
        if check.startswith("impronta diversa"):
            warnings.append(f"{name}: {check}")
        sources.append({"tipo": source_kind, "file": name, "ruolo": role, "verifica": check})

    # La scheda della registrazione (orari, canale, evento) accompagna la trascrizione.
    from workers import registrazione

    if kind == "srt" and (directory / registrazione.FILE_NAME).is_file():
        files[registrazione.FILE_NAME] = (directory / registrazione.FILE_NAME).read_bytes()

    # Se il notebook sta scrivendo, i tre CSV letti potrebbero non appartenere allo stesso stato.
    if any((directory / name).read_bytes() != files[name] for name in names):
        raise ArchiveError("I CSV sono cambiati durante la lettura: attendere la fine dell'esecuzione e riprovare.")
    return Snapshot(directory, folder_label(directory, repository_root), seduta_id, files, tables, sources, warnings)


# --- Riepilogo locale (PySpark calcola lo stesso per conto proprio, partendo da HDFS) ----------------

def row_digest(header: list[str], row: dict[str, str]) -> str:
    return digest(SEPARATOR.join(row[column] for column in header).encode("utf-8"))


def local_summary(snapshot: Snapshot) -> dict[str, Any]:
    claims, evidence, attempts = (snapshot.tables[name][1] for name in TABLES)
    current = {row["claim_id"] for row in claims if is_current(row)}
    active = [row for row in claims if row["claim_id"] in current]
    filled = lambda rows, column: sum((row.get(column) or "[]") != "[]" for row in rows)
    values = lambda rows, column: dict(sorted(Counter(row.get(column) or "" for row in rows).items()))
    counts: dict[str, Any] = {
        "claim": len(claims), "claim_correnti": len(active), "claim_storici": len(claims) - len(active),
        "evidenze": len(evidence), "evidenze_di_claim_correnti": sum(row["claim_id"] in current for row in evidence),
        "tentativi": len(attempts), "tentativi_di_claim_correnti": sum(row["claim_id"] in current for row in attempts),
        "claim_correnti_aperti": sum(
            (row.get("ricerca_completata") or "").lower() != "true" and not is_reviewed(row) for row in active),
        "claim_revisionati": sum(is_reviewed(row) for row in claims),
        "claim_con_storico_esiti": filled(claims, "storico_esiti"),
        "evidenze_con_storico_selezioni": filled(evidence, "storico_selezioni"),
        "tentativi_con_storico_riesami": filled(attempts, "storico_riesami"),
        "stato_ricerca_claim_correnti": values(active, "stato_ricerca"),
        "relazione_evidenze": values(evidence, "relazione"),
        "esito_tentativi": values(attempts, "outcome"),
    }
    tables = {}
    for table, (name, _, _) in TABLES.items():
        header, rows = snapshot.tables[table]
        tables[name] = {"colonne": header, "righe": sorted(row_digest(header, row) for row in rows)}
    return {"conteggi": counts, "tabelle": tables,
            "file": {name: digest(data) for name, data in snapshot.files.items()}}


# --- HDFS --------------------------------------------------------------------------------------------

def _docker(arguments: list[str], data: bytes | None = None) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(["docker", *arguments], input=data, capture_output=True, check=False, timeout=900)
    except FileNotFoundError as error:
        raise ArchiveError("Comando `docker` non trovato: avviare Docker Desktop.") from error


class DockerHdfs:
    """HDFS del progetto tramite `hdfs dfs` nel container del NameNode."""

    def __init__(self, container: str = NAMENODE) -> None:
        self.container = container

    def _run(self, *arguments: str, data: bytes | None = None, accept_missing: bool = False) -> bytes | None:
        result = _docker(["exec", "-i", self.container, "hdfs", "dfs", *arguments], data)
        if result.returncode == 0:
            return result.stdout
        message = result.stderr.decode("utf-8", errors="replace").strip()
        if accept_missing and "No such file or directory" in message:
            return None
        raise ArchiveError(f"hdfs dfs {' '.join(arguments)} non riuscito: {message[-600:]}")

    def exists(self, path: str) -> bool:
        return self._run("-ls", "-d", path, accept_missing=True) is not None

    def read(self, path: str) -> bytes | None:
        return self._run("-cat", path, accept_missing=True)

    def write(self, path: str, data: bytes) -> None:
        self._run("-put", "-", path, data=data)

    def makedirs(self, path: str) -> None:
        self._run("-mkdir", "-p", path)

    def create_lock(self, path: str) -> bool:
        """mkdir senza -p riesce a un solo processo: è il blocco della seduta."""
        result = _docker(["exec", self.container, "hdfs", "dfs", "-mkdir", path])
        if result.returncode == 0:
            return True
        message = result.stderr.decode("utf-8", errors="replace")
        if "File exists" in message:
            return False
        raise ArchiveError(f"Impossibile creare il blocco {path}: {message[-400:]}")

    def rename(self, source: str, destination: str) -> None:
        # Se la destinazione esistesse, -mv sposterebbe la cartella al suo interno.
        if self.exists(destination):
            raise ArchiveError(f"La destinazione {destination} esiste già: spostamento non eseguito.")
        self._run("-mv", source, destination)

    def remove_staging(self, path: str) -> None:
        if "/staging/senato/" not in path:
            raise ArchiveError(f"Si cancellano solo le cartelle temporanee di staging, non {path}.")
        self._run("-rm", "-r", "-f", "-skipTrash", path)


def clean_base(base: str) -> str:
    """La radice HDFS: un percorso assoluto semplice."""
    if not re.fullmatch(r"(/[A-Za-z0-9_-]+)+/?", base):
        raise ArchiveError(
            f"Radice HDFS non valida: {base!r}. Serve un percorso come {DEFAULT_BASE}. Da Git Bash il percorso viene "
            "convertito in uno di Windows: usare PowerShell oppure anteporre MSYS_NO_PATHCONV=1."
        )
    return base.rstrip("/")


def hdfs_paths(base: str, seduta_id: str) -> dict[str, str]:
    base = clean_base(base)
    return {
        "corrente": f"{base}/raw/senato/{seduta_id}",
        "storico": f"{base}/storico/senato/{seduta_id}",
        "staging": f"{base}/staging/senato",
        "blocco": f"{base}/staging/senato/{seduta_id}.lock",
    }


def losses(previous: dict[str, bytes], snapshot: Snapshot) -> list[str]:
    """Che cosa andrebbe perso sostituendo la versione su HDFS: righe, revisioni, storico, aggiornamenti."""
    found = []
    for table, (name, key, history) in TABLES.items():
        old_rows = parse_csv(previous[name], name)[1]
        new_rows = {row[key]: row for row in snapshot.tables[table][1]}
        gone = [row[key] for row in old_rows if row[key] not in new_rows]
        if gone:
            found.append(f"{name}: {len(gone)} {key} presenti su HDFS e assenti in locale (per esempio {gone[0]})")
        shorter, older, unreviewed = 0, 0, 0
        for old in old_rows:
            new = new_rows.get(old[key])
            if new is None:
                continue
            shorter += _history_length(new.get(history)) < _history_length(old.get(history))
            if table == "claim":
                older += bool(old.get("aggiornato_il_utc")) and (new.get("aggiornato_il_utc") or "") < old["aggiornato_il_utc"]
                unreviewed += (is_reviewed(old) and not is_reviewed(new)) or bool(
                    old.get("esito_umano") and not new.get("esito_umano"))
        if shorter:
            found.append(f"{name}: {shorter} righe con {history} più corto")
        if unreviewed:
            found.append(f"{name}: {unreviewed} revisioni umane presenti su HDFS e assenti in locale")
        if older:
            found.append(f"{name}: {older} claim aggiornati in locale prima della versione su HDFS (copia più vecchia?)")
    return found


def _history_length(value: str | None) -> int:
    try:
        parsed = json.loads(value or "[]")
    except json.JSONDecodeError:
        return 0
    return len(parsed) if isinstance(parsed, list) else 0


def read_manifest(hdfs: Any, directory: str) -> dict[str, Any] | None:
    if not hdfs.exists(directory):
        return None
    data = hdfs.read(f"{directory}/{MANIFEST}")
    if data is None:
        raise ArchiveError(f"{directory} esiste ma non ha {MANIFEST}: non è stata creata da questo flusso e non si tocca.")
    return json.loads(data.decode("utf-8"))


def publish(
    snapshot: Snapshot, hdfs: Any, base: str = DEFAULT_BASE, allow_other_folder: bool = False,
    allow_removals: bool = False,
) -> dict[str, Any]:
    """Rende la copia locale la versione corrente della seduta. A parità di file non crea nulla."""
    paths = hdfs_paths(base, snapshot.seduta_id)
    hashes = {name: digest(data) for name, data in snapshot.files.items()}
    hdfs.makedirs(paths["staging"])
    if not hdfs.create_lock(paths["blocco"]):
        raise ArchiveError(
            f"Un altro caricamento di {snapshot.seduta_id} è in corso oppure si è interrotto. Se non ce n'è uno in "
            f"corso: docker exec {NAMENODE} hdfs dfs -rm -r {paths['blocco']}"
        )
    try:
        previous = read_manifest(hdfs, paths["corrente"])
        if previous:
            if previous["cartella"] != snapshot.folder and not allow_other_folder:
                raise ArchiveError(
                    f"La seduta {snapshot.seduta_id} su HDFS viene dalla cartella «{previous['cartella']}», non da "
                    f"«{snapshot.folder}». Non la sostituisco. Se questa è la cartella giusta usare "
                    "--consenti-altra-cartella (la versione attuale resta nello storico)."
                )
            stored = {name: hdfs.read(f"{paths['corrente']}/{name}") for name in previous["file"]}
            intact = all(data is not None and digest(data) == previous["file"][name]["sha256"]
                         for name, data in stored.items())
            same = {name: item["sha256"] for name, item in previous["file"].items()} == hashes
            if same and intact and previous["cartella"] == snapshot.folder:
                return {"azione": "invariata", "versione": previous["versione"], "percorso": paths["corrente"]}
            if not intact and not allow_removals:
                raise ArchiveError(
                    "La versione corrente su HDFS non corrisponde più al suo manifest (file modificati o mancanti): non "
                    "posso stabilire che cosa si perderebbe. Con --consenti-rimozioni viene spostata nello storico, "
                    "così com'è, e sostituita dalla copia locale."
                )
            if intact:
                lost = losses(stored, snapshot)
                if lost and not allow_removals:
                    raise ArchiveError(
                        "La copia locale perderebbe dati rispetto a HDFS: " + "; ".join(lost) + ". Non carico nulla. "
                        "Se è voluto usare --consenti-rimozioni (la versione attuale resta nello storico)."
                    )

        now = datetime.now(timezone.utc)
        version = now.strftime("%Y%m%dT%H%M%S%fZ") + "-" + digest("".join(sorted(hashes.values())).encode())[:8]
        stage = f"{paths['staging']}/{snapshot.seduta_id}__{version}"
        manifest = {
            "seduta_id": snapshot.seduta_id, "versione": version, "caricata_il_utc": now.isoformat(timespec="seconds"),
            "cartella": snapshot.folder, "fonti": snapshot.sources, "avvisi": snapshot.warnings,
            "versione_precedente": previous["versione"] if previous else "",
            "file": {
                name: {"sha256": hashes[name], "byte": len(data)} for name, data in sorted(snapshot.files.items())
            },
        }
        try:
            hdfs.makedirs(stage)
            for name, data in sorted(snapshot.files.items()):
                hdfs.write(f"{stage}/{name}", data)
                written = hdfs.read(f"{stage}/{name}")
                if written is None or digest(written) != hashes[name]:
                    raise ArchiveError(f"{name} riletto da HDFS non coincide con il file locale.")
            hdfs.write(f"{stage}/{MANIFEST}", json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"))
            archived = ""
            if previous:
                hdfs.makedirs(paths["storico"])
                archived = f"{paths['storico']}/{previous['versione']}"
                hdfs.rename(paths["corrente"], archived)
            else:
                hdfs.makedirs(paths["corrente"].rsplit("/", 1)[0])
            try:
                hdfs.rename(stage, paths["corrente"])
            except Exception:
                if archived:
                    hdfs.rename(archived, paths["corrente"])  # la versione precedente torna al suo posto
                raise
        finally:
            if hdfs.exists(stage):
                hdfs.remove_staging(stage)
        return {"azione": "aggiornata" if previous else "creata", "versione": version, "percorso": paths["corrente"],
                "precedente_archiviata_in": archived}
    finally:
        hdfs.remove_staging(paths["blocco"])


# --- Controllo con PySpark ----------------------------------------------------------------------------

def submit_spark(
    scripts: list[Path], arguments: list[str], marker: str, container: str = SPARK_MASTER,
    environment: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Esegue un job sul cluster Spark e restituisce il rapporto JSON stampato dopo `marker`.

    `scripts`: il job e poi i moduli che importa. Sono copiati nel container a ogni invio.
    """
    for script in scripts:
        copied = _docker(["exec", "-i", container, "sh", "-c", f"cat > /tmp/{script.name}"], script.read_bytes())
        if copied.returncode != 0:
            raise ArchiveError(f"Impossibile copiare {script.name} in {container}: "
                               f"{copied.stderr.decode(errors='replace')[-400:]}")
    modules = ",".join(f"/tmp/{script.name}" for script in scripts[1:])
    variables = [part for name, value in (environment or {}).items() for part in ("-e", f"{name}={value}")]
    result = _docker([
        "exec", *variables, container, "timeout", str(SPARK_TIMEOUT_SECONDS), "/opt/spark/bin/spark-submit",
        "--master", SPARK_URL, "--conf", "spark.executor.memory=1g", "--conf", "spark.cores.max=2",
        "--conf", "spark.sql.shuffle.partitions=4", *(["--py-files", modules] if modules else []),
        f"/tmp/{scripts[0].name}", *arguments,
    ])
    if result.returncode == 124:
        raise ArchiveError(
            f"Il job Spark ha superato {SPARK_TIMEOUT_SECONDS} secondi ed è stato fermato. Controllare su "
            "http://localhost:8080 che il worker sia ALIVE e che non ci siano altre applicazioni in esecuzione."
        )
    output = result.stdout.decode("utf-8", errors="replace")
    errors = result.stderr.decode("utf-8", errors="replace")
    line = next((l for l in output.splitlines() if l.startswith(marker)), "")
    if result.returncode != 0 or not line:
        locked = re.search(r"BLOCCO_PRESENTE (\S+)", f"{output}\n{errors}")  # spark-submit può unire i due flussi
        if locked:
            raise ArchiveError(
                f"Un'altra elaborazione è in corso oppure si è interrotta. Se non ce n'è una in corso: "
                f"docker exec {NAMENODE} hdfs dfs -rm {locked.group(1)}"
            )
        relevant = [l for l in errors.splitlines() if re.search(r"Error|Exception", l)][:8]
        raise ArchiveError("Il job Spark non ha prodotto il rapporto:\n" + "\n".join(relevant or errors.splitlines()[-15:]))
    return json.loads(line[len(marker):])


def run_spark_check(base: str = DEFAULT_BASE, container: str = SPARK_MASTER) -> dict[str, Any]:
    """Invia al cluster Spark il controllo di tutte le sedute correnti sotto <base>/raw/senato."""
    return submit_spark([SPARK_JOB], ["--root", f"{clean_base(base)}/raw/senato"], REPORT_MARKER, container)


def compare(snapshot: Snapshot, report: dict[str, Any]) -> list[str]:
    """Differenze tra la cartella locale e ciò che PySpark ha letto, più i controlli di riferimento."""
    seduta = report["sedute"].get(snapshot.seduta_id)
    if seduta is None:
        return [f"{snapshot.seduta_id} non è tra le sedute lette da Spark"]
    local, problems = local_summary(snapshot), []
    for name, value in local["file"].items():
        if seduta["file"].get(name) != value:
            problems.append(f"{name}: i byte su HDFS non coincidono con il file locale")
    extra = set(seduta["file"]) - set(local["file"]) - {MANIFEST}
    if extra or seduta["sottocartelle"]:
        problems.append(f"contenuto inatteso nella cartella HDFS: {sorted(extra) + seduta['sottocartelle']}")
    for key, value in local["conteggi"].items():
        if seduta["conteggi"].get(key) != value:
            problems.append(f"{key}: locale {value}, PySpark {seduta['conteggi'].get(key)}")
    for name, table in local["tabelle"].items():
        remote = seduta["tabelle"].get(name, {})
        if remote.get("colonne") != table["colonne"]:
            problems.append(f"{name}: colonne diverse")
        if remote.get("righe") != table["righe"]:
            mine, theirs = Counter(table["righe"]), Counter(remote.get("righe", []))
            problems.append(f"{name}: {sum((mine - theirs).values())} righe locali non ritrovate identiche con PySpark")
    problems += [f"integrità: {key} = {value}" for key, value in seduta["integrita"].items() if value]
    problems += [f"tra sedute: {key} = {value}" for key, value in report["tra_sedute"].items() if value]
    return problems


def print_report(snapshot: Snapshot, report: dict[str, Any], problems: list[str]) -> None:
    seduta = report["sedute"].get(snapshot.seduta_id, {})
    local = local_summary(snapshot)["conteggi"]
    print(f"\nCONTROLLO PYSPARK (applicazione {report['applicazione']} su {report['master']}, Spark {report['spark']})")
    print(f"{'conteggio':34} {'locale':>8} {'PySpark':>8}")
    for key, value in local.items():
        if not isinstance(value, dict):
            remote = seduta.get("conteggi", {}).get(key, "-")
            print(f"{key:34} {value:>8} {remote:>8} {'' if remote == value else '  DIVERSO'}")
    for key, value in local.items():
        if isinstance(value, dict):
            print(f"{key}: " + ("uguale " if seduta.get("conteggi", {}).get(key) == value else "DIVERSO ")
                  + json.dumps(value, ensure_ascii=False))
    print("integrità (righe in errore):", json.dumps(seduta.get("integrita", {}), ensure_ascii=False))
    print("sedute correnti lette:", ", ".join(sorted(report["sedute"])))
    print("tra sedute (righe in errore):", json.dumps(report["tra_sedute"], ensure_ascii=False))
    if problems:
        print(f"\nCONTROLLO NON SUPERATO ({len(problems)}):")
        for problem in problems:
            print(" -", problem)
    else:
        print("\nCONTROLLO SUPERATO: byte, colonne, ogni riga e conteggi coincidono; nessun riferimento rotto.")


def describe(snapshot: Snapshot) -> None:
    print(f"Cartella: {snapshot.folder}\nSeduta (dai dati): {snapshot.seduta_id}")
    for source in snapshot.sources:
        print(f"Fonte {source['ruolo']}: {source['file']} ({source['verifica']})")
    print("Righe locali:", {name: len(snapshot.tables[table][1]) for table, (name, _, _) in TABLES.items()})
    for warning in snapshot.warnings:
        print("AVVISO:", warning)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m workers.archivio_hdfs", description=__doc__.split("\n")[0])
    parser.add_argument("--session", required=True, help="cartella della seduta (come SESSION_DIRECTORY)")
    parser.add_argument("--hdfs-base", default=DEFAULT_BASE, help="radice HDFS (predefinita: %(default)s)")
    parser.add_argument("--solo-controllo", action="store_true", help="non carica: confronta la copia già su HDFS")
    parser.add_argument("--consenti-altra-cartella", action="store_true")
    parser.add_argument("--consenti-rimozioni", action="store_true")
    options = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):  # in una pipe di Windows un carattere non rappresentabile non deve fermare tutto
            stream.reconfigure(errors="replace")
    try:
        snapshot = read_session(options.session)
        describe(snapshot)
        if not options.solo_controllo:
            outcome = publish(snapshot, DockerHdfs(), options.hdfs_base,
                              options.consenti_altra_cartella, options.consenti_rimozioni)
            print(f"HDFS: versione {outcome['azione']} {outcome['versione']}\n  corrente: {outcome['percorso']}")
            if outcome.get("precedente_archiviata_in"):
                print(f"  precedente: {outcome['precedente_archiviata_in']}")
        report = run_spark_check(options.hdfs_base)
        problems = compare(snapshot, report)
        print_report(snapshot, report, problems)
    except ArchiveError as error:
        print(f"ERRORE: {error}", file=sys.stderr)
        return 2
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
