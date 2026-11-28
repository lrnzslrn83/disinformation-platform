"""Estrazione dei claim da un resoconto stenografico (PDF) dell'Assemblea del Senato.

Modulo condiviso, richiamato da notebooks/fact_checking_senato.ipynb. Legge il PDF e restituisce i claim:
non scrive file. Nulla dipende da una seduta particolare: pagine, numero, data, oratori e atti in esame
si ricavano dal PDF.

Ogni claim è fatto di frasi intere e testuali del resoconto. Quando la frase che contiene il fatto
non si capisce da sola, la citazione comprende anche le frasi da cui dipende (per una votazione,
quella che dice che cosa si è votato). "[...]" separa frasi non consecutive.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


# Da aumentare quando cambiano le regole di estrazione.
EXTRACTOR_VERSION = "6"
PDF_METHOD = "euristico_contestuale_pdf"

MONTHS = (
    "gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno",
    "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre",
)

from workers import affermazioni
from workers import decisioni_parlamentari as decisioni

# --- Struttura del resoconto -------------------------------------------------

PAGE_HEADER = re.compile(r"^\s*(?:Senato della Repubblica\b|\d+\s*ª\s*Seduta\b)")
UPPER = r"A-ZÀ-ÖØ-Þ"
NAME = rf"[{UPPER}][{UPPER}'’]+(?:[ -][{UPPER}][{UPPER}'’.]*)*"
GROUP = r"\((?:[^()]|\([^()]*\))*\)"
ROLE = (
    r"(?:vice ?ministro|viceministro|ministro|sottosegretari[oa]|segretari[oa]|relat(?:ore|rice)|"
    r"president[e]|vice ?presidente)\b"
)
# "NOME (Gruppo). testo" oppure "NOME, ruolo. testo". Una sigla in mezzo a un discorso non corrisponde.
SPEAKER_LINE = re.compile(
    rf"^\s*(?P<name>PRESIDENTE|{NAME})(?:\s*(?P<group>{GROUP}))?(?:,\s*(?P<role>{ROLE}[^.()]{{0,120}}))?\.\s+(?P<body>.*)$"
)
NARRATION = re.compile(rf"^\s*{NAME},\s*{ROLE}[^.]*,\s+d[àa] (?:lettura|annunzio)\b")
HEADING_END = re.compile(r"\(ore \d{1,2}[,.]\d{2}\)$")
SENTENCE_END_CHARS = (".", "!", "?", ":", "»", "…", ").")
NEUTRAL_HEADINGS = re.compile(r"^(?:Presidenza\b|RESOCONTO STENOGRAFICO)", re.I)
FUTURE_AGENDA = re.compile(r"^Ordine del giorno\s+per l[ea] sedut[ae]\b", re.I)
ACT_NUMBER = re.compile(r"\((?:[SC]\.\s*)?(\d{1,4}(?:-[A-Z](?:/[A-Z])?)?)\)|disegn[oi] di legge n\.\s*(\d{1,4})", re.I)
STAGE_DIRECTION = re.compile(
    r"\((?:Segue|Applausi|Vivi |Prolungati |Il Presidente|La seduta|La richiesta|v\.|Brusio|Commenti|Proteste|"
    r"Richiami|Reiterat|Il senatore|La senatrice|I senatori|Congratulazioni|Ilarità)(?:[^()]|\([^()]*\))*\)\.?"
)
# Il punto dopo queste abbreviazioni non chiude la frase.
ABBREVIATION = re.compile(
    r"(?:(?<![\w])(?:n|nn|art|artt|v|on|sen|prof|dott|ing|avv|pag|pagg|cfr|co|lett|lgs|ss|tab|all)|"
    r"(?<![\w])[A-Z]|\.[A-Za-z])\.$"
)

# --- Che cosa è un claim -----------------------------------------------------

# Il testo riporta l'esito di una votazione o di una decisione.
OUTCOME = re.compile(
    r"\b(?:il senato (?:non )?approva\b|"
    r"(?:è|sono|risulta|risultano)(?: stat[oaie])?(?: quindi| pertanto)? "
    r"(?:approvat|respint|bocciat|accolt|improcedibil|improponibil|inammissibil|ritirat|assorbit|preclus|decadut)\w*|"
    r"ha(?:nno)? espresso parere (?:contrario|favorevole|non ostativo)|"
    r"dichiar\w+ (?:improcedibil|improponibil|inammissibil)\w*|"
    r"essendo stat[oaie] (?:accolt|approvat|respint)\w*|non (?:verrà|sarà) (?:post|mess)[oaie] ai voti|"
    r"già (?:approvat|modificat|respint)\w* dall)",
    re.I,
)
# Che cosa è stato deciso: se la frase con l'esito non lo dice, si recupera dalle frasi precedenti.
DECISION_OBJECT = re.compile(
    r"\b(?:emendament\w*|ordin[ei] del giorno(?!\s+rec)|subemendament\w*|disegn[oi] di legge|processo verbale|"
    r"mozion[ei]|risoluzion[ei]|question[ei] (?:pregiudizial|sospensiv)\w*|propost[ae]|articol[oi] \d+(?!\d)|"
    r"decreto-legge|doc\.|documento [IVX]+)",
    re.I,
)
BARE_RESULT = re.compile(
    r"^(?:il senato (?:non )?approva|(?:non )?(?:è|sono) (?:approvat|respint|accolt)\w+)\b", re.I
)
VOCATIVE = re.compile(
    r"^(?:(?:sì|no|bene|ebbene|dunque|infine|allora),?\s+)?(?:signora? presidente|signor[ei] del governo|"
    r"onorevol[ei] (?:senator[ie]|colleg\w+|president\w+)|colleghe e colleghi|(?:onorevoli )?colleghi)\s*[,.:]?\s*",
    re.I,
)
# Formule che regolano i lavori: da sole non affermano nulla di verificabile.
PROCEDURE_ANYWHERE = re.compile(
    r"\b(?:(?:indìco|indico|dispongo) (?:la votazione|le votazioni)|metto ai voti|"
    r"nell.allegato B|in allegato al Resoconto|domando di parlare|ne ha facoltà|ha facoltà di (?:parlare|intervenire)|"
    r"venga effettuata (?:a|mediante)|si intendono illustrati|"
    r"passiamo (?:ora |quindi |dunque )?(?:alla (?:votazione|discussione)|all.esame)|tornerà a riunirsi)",
    re.I,
)
PROCEDURE_START = re.compile(
    r"^(?:passiamo (?:ora )?(?:al|all|alla|ai|agli|alle)\b|procediamo\b|invito\b|chiedo\b|chiediamo\b|ne chiediamo\b|"
    r"a nome del presidente del gruppo|ordino la chiusura|(?:come da accordi[^,]*,[^,]*, )?sospend|"
    r"la seduta è (?:aperta|tolta|sospesa|ripresa)|dichiaro (?:aperta|chiusa)|(?:la )?ringrazio\b|saluto\b|"
    r"a nome dell.assemblea|insisto\b|si dia lettura|(?:il mio )?(?:esprimo|il) parere\b|in attesa che decorra|"
    r"grazie\b|prego\b|annuncio\b)",
    re.I,
)
QUANTITY = re.compile(
    r"\d[\d.,]*\s*(?:%|per cento|euro\b|mila\b|milion\w*|miliard\w*)|\b(?:milion[ei]|miliard[oi])\b|%", re.I
)
# Aperture di intervento: si scartano solo se non portano numeri.
SPEECH_FRAMING = re.compile(r"^(?:intervengo\b|vorrei\b|desidero\b|concludo\b|mi (?:preme|permetto|sia consentito))", re.I)

FACT_MARKER = re.compile(
    r"\b(?:disegno di legge|decreto-legge|decreto legislativo|emendamento|legge|votazione|voti|approvat\w*|"
    r"respint\w*|bocciat\w*|stanziat\w*|erogat\w*|trasmess\w*|entrata in vigore|milion\w*|miliard\w*|percent\w*|"
    r"per cento|entro|scad\w*|rispetto a|più del|meno del|doppio|metà|istat|inps|inail)(?!\w)|%|\d",
    re.I,
)
FACT_VERB = re.compile(
    r"(?<!\w)(?:è|sono|era|erano|fu|furono|ha|hanno|aveva|avevano|abbiamo|siamo|sarà|saranno|prevede|prevedono|"
    r"rappresenta|costa|corrisponde|deriva|aumenta|aumentano|diminuisce|diminuiscono|salva|riduce|consente|"
    r"impone|entra|stanzia|introduce|incide)(?!\w)",
    re.I,
)
# Aperture che rimandano a quanto detto prima: soggetto o evento stanno in una frase precedente.
DEPENDS_ON_PREVIOUS = re.compile(
    r"^(?:(?:e|ma|però|poi|anche)\s+)?(?:"
    r"quest[oaie]\b|quest[’']|quell[oaie]\b|ciò\b|tal[ei]\b|ess[oaie]\b|lo stesso\b|la stessa\b|si tratta\b|"
    r"inoltre\b|infatti\b|quindi\b|dunque\b|pertanto\b|perciò\b|per questo\b|per tale\b|così\b|invece\b|"
    r"il che\b|di conseguenza\b|in tal senso\b|li\b|ne\b|(?:lo|la|le) (?:ha|hanno|è|sono)\b|"
    r"hanno\b|ha\b|sono\b|è\b|erano\b|era\b|sarà\b|saranno\b)",
    re.I,
)
EARLY_CONNECTIVE = re.compile(r"^(?:\S+[ ,]+){1,3}?(?:infatti|quindi|dunque|pertanto|perciò)\b", re.I)
MAX_CONTEXT_STEPS = 3
SHORT_SENTENCE_WORDS = 10
MAX_RESULT_LOOKBACK = 12


@dataclass
class Sentence:
    index: int
    text: str
    pages: list[int]
    speaker: str
    turn: int
    section: int
    heading: str
    act: str
    gap_before: bool = False  # nel PDF c'è altro testo (titolo o didascalia) tra questa frase e la precedente


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def normalize(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value.lower())
    normalized = "".join(character for character in normalized if not unicodedata.combining(character))
    return " ".join(re.findall(r"[a-z0-9%]+", normalized))


def read_report(pdf_path: Path) -> tuple[list[tuple[int, list[str]]], dict[str, str]]:
    """Righe delle pagine del resoconto stenografico (senza indice e allegati) e dati della seduta."""
    from pypdf import PdfReader

    pages: list[tuple[int, list[str]]] = []
    metadata: dict[str, str] = {}
    for number, page in enumerate(PdfReader(str(pdf_path)).pages, start=1):
        lines = (page.extract_text() or "").splitlines()
        header = " ".join(" ".join(lines[:4]).split())
        match = re.search(
            r"([IVXL]+) LEGISLATURA.*?(\d+)\s*ª Seduta ASSEMBLEA - RESOCONTO STENOGRAFICO (\d{1,2}) (\w+) (\d{4})",
            header,
        )
        if not match:
            continue
        legislature, sitting, day, month, year = match.groups()
        if not metadata:
            roman = {"I": 1, "V": 5, "X": 10, "L": 50}
            values = [roman[c] for c in legislature]
            leg = sum(-v if i + 1 < len(values) and v < values[i + 1] else v for i, v in enumerate(values))
            month_number = MONTHS.index(month.lower()) + 1
            metadata = {
                "legislatura": str(leg),
                "numero": sitting,
                "data": f"{year}-{month_number:02d}-{int(day):02d}",
                "data_estesa": f"{int(day)} {month.lower()} {year}",
            }
        pages.append((number, [line for line in lines if not PAGE_HEADER.match(line)]))
    if not pages:
        raise ValueError(f"{pdf_path.name}: nessuna pagina di resoconto stenografico dell'Assemblea riconosciuta.")
    return pages, metadata


def hyphenated_compounds(pages: list[tuple[int, list[str]]]) -> set[str]:
    """Composti scritti col trattino dentro una riga: a fine riga il trattino va conservato."""
    text = "\n".join(line for _, lines in pages for line in lines)
    return {word.lower() for word in re.findall(r"[^\W\d_]+-[^\W\d_]+", text)}


def split_blocks(pages: list[tuple[int, list[str]]]) -> list[list[tuple[int, str]]]:
    blocks: list[list[tuple[int, str]]] = [[]]
    for page, lines in pages:
        for line in lines:
            if line.strip():
                # Una riga di oratore apre sempre un blocco nuovo.
                if blocks[-1] and (SPEAKER_LINE.match(line) or NARRATION.match(line)):
                    blocks.append([])
                blocks[-1].append((page, line.strip()))
            elif blocks[-1]:
                blocks.append([])
        if blocks[-1]:
            blocks.append([])
    return [block for block in blocks if block]


def block_text(block: list[tuple[int, str]]) -> str:
    return " ".join(line for _, line in block)


def is_heading(blocks: list[list[tuple[int, str]]], position: int, after_boundary: bool) -> bool:
    """Un titolo è un blocco isolato, dopo una frase conclusa, seguito da un intervento o da un altro titolo."""
    block = blocks[position]
    first, text = block[0][1], block_text(block)
    if SPEAKER_LINE.match(first) or NARRATION.match(first) or STAGE_DIRECTION.match(text):
        return False
    if HEADING_END.search(text):
        return True
    if not after_boundary or text.endswith(SENTENCE_END_CHARS) or len(text) > 600:
        return False
    if position + 1 >= len(blocks):
        return False
    following = blocks[position + 1][0][1]
    return bool(
        SPEAKER_LINE.match(following)
        or re.match(r"^\((?:Segue|Il Presidente|\d{1,4}\))", following)
        or HEADING_END.search(block_text(blocks[position + 1]))
    )


def parse_sentences(pages: list[tuple[int, list[str]]]) -> list[Sentence]:
    compounds = hyphenated_compounds(pages)
    blocks = split_blocks(pages)
    sentences: list[Sentence] = []
    speaker, turn, section, heading, act = "incerto", 0, 0, "", ""
    interrupted = False
    text = ""
    char_pages: list[int] = []

    def append(line: str, page: int) -> None:
        nonlocal text, char_pages
        if text.endswith("-") and len(text) > 1 and text[-2].isalpha() and line[:1].islower():
            left = re.search(r"([^\W\d_]+)-$", text)
            right = re.match(r"[^\W\d_]+", line)
            if not (left and right and f"{left.group(1)}-{right.group(0)}".lower() in compounds):
                text, char_pages = text[:-1], char_pages[:-1]
        elif text:
            text += " "
            char_pages.append(page)
        line = re.sub(r"\s+", " ", line)
        text += line
        char_pages.extend([page] * len(line))

    def emit(start: int, end: int) -> None:
        nonlocal interrupted
        while start < end and text[start] == " ":
            start += 1
        while end > start and text[end - 1] == " ":
            end -= 1
        if any(character.isalnum() for character in text[start:end]):
            sentences.append(
                Sentence(len(sentences), text[start:end], sorted(set(char_pages[start:end])),
                         speaker, turn, section, heading, act, interrupted)
            )
            interrupted = False

    def split_range(start: int, end: int) -> None:
        cursor = start
        for match in re.finditer(r"[.!?…][»”\"’)]*(?= +[«“\"(]*[A-ZÀ-ÖØ-Þ0-9])", text[start:end]):
            stop = start + match.end()
            if match.group(0) == "." and ABBREVIATION.search(text[max(start, stop - 12):stop]):
                continue
            emit(cursor, stop)
            cursor = stop
        emit(cursor, end)

    def flush() -> None:
        nonlocal text, char_pages, interrupted
        cursor = 0
        # Le didascalie (applausi, esito richiesta, rinvii agli allegati) non sono parole dell'oratore.
        for match in STAGE_DIRECTION.finditer(text):
            before, after = text[cursor:match.start()].rstrip(), text[match.end():].lstrip()
            # Se la frase continua dopo la didascalia, questa resta al suo posto: la citazione è testuale.
            if before and not before.endswith(SENTENCE_END_CHARS) and after[:1] and (after[0].islower() or after[0] in ",;:-–"):
                continue
            split_range(cursor, match.start())
            interrupted = True
            cursor = match.end()
        split_range(cursor, len(text))
        text, char_pages = "", []

    skipping = False
    for position, block in enumerate(blocks):
        first = block[0][1]
        previous_text = text.rstrip()
        at_boundary = not previous_text or previous_text.endswith(SENTENCE_END_CHARS) or previous_text.endswith(")")
        if is_heading(blocks, position, at_boundary):
            flush()
            interrupted = True
            title = " ".join(
                (lambda joined: joined)(_join_block(block, compounds)).split()
            )
            if FUTURE_AGENDA.match(title):
                skipping = True  # calendario delle sedute successive
            if not NEUTRAL_HEADINGS.match(title):
                section += 1
                heading = title
                numbers = list(dict.fromkeys(a or b for a, b in ACT_NUMBER.findall(title)))
                act = ", ".join(f"DDL n. {number}" for number in numbers)
            continue
        if skipping:
            continue
        if NARRATION.match(first):
            flush()
            interrupted = True
            speaker = "incerto"
            turn += 1
            continue
        for index, (page, line) in enumerate(block):
            match = SPEAKER_LINE.match(line + " ") if index == 0 else None
            if match:
                flush()
                speaker = match.group("name").strip()
                turn += 1
                line = match.group("body").strip()
                if not line:
                    continue
            append(line, page)
    flush()
    return sentences


def _join_block(block: list[tuple[int, str]], compounds: set[str]) -> str:
    joined = ""
    for _, line in block:
        if joined.endswith("-") and len(joined) > 1 and joined[-2].isalpha() and line[:1].islower():
            left = re.search(r"([^\W\d_]+)-$", joined)
            right = re.match(r"[^\W\d_]+", line)
            if not (left and right and f"{left.group(1)}-{right.group(0)}".lower() in compounds):
                joined = joined[:-1]
            joined += line
        else:
            joined = f"{joined} {line}" if joined else line
    return joined


def without_vocative(text: str) -> str:
    return VOCATIVE.sub("", text.lstrip("«“\" -–—"))


def names_object(sentence: str) -> bool:
    return bool(DECISION_OBJECT.search(decisioni.mask_procedural_references(sentence)))


def classify(sentence: str, speaker: str = "") -> str:
    """'decisione', 'affermazione' oppure '' (non è un claim)."""
    kind = _classify(sentence, speaker)
    if kind or speaker == "PRESIDENTE":
        return kind
    # Scartata come formula, appello o commento: resta se contiene un fatto identificabile.
    return "affermazione" if affermazioni.rescue(without_vocative(sentence)) else ""


def _classify(sentence: str, speaker: str) -> str:
    core = without_vocative(sentence)
    if sentence.rstrip("»”\" ").endswith("?") or not core:
        return ""
    if OUTCOME.search(core):
        # Chi chiede o condiziona un voto non ne riporta l'esito.
        if re.match(r"^(?:chiedo|chiediamo|se|qualora)\b", core, re.I):
            return ""
        if not decisioni.not_a_decision(core, speaker):
            return "decisione"
        # Dichiarazioni di voto, pareri di altri organismi e richiami generici restano affermazioni.
    if PROCEDURE_ANYWHERE.search(core) or PROCEDURE_START.match(core):
        return ""
    if SPEECH_FRAMING.match(core) and not re.search(r"\d", core):
        return ""
    # Una frase breve resta solo se porta una cifra o una quantità: il resto del fatto si recupera dal contesto.
    if (len(core.split()) < 7 or len(core) < 35) and not (QUANTITY.search(core) or any(c.isdigit() for c in core)):
        return ""
    return "affermazione" if FACT_MARKER.search(core) or FACT_VERB.search(core) else ""


def depends_on_previous(sentence: str) -> bool:
    core = without_vocative(sentence)
    return bool(DEPENDS_ON_PREVIOUS.match(core) or EARLY_CONNECTIVE.match(core))


def needs_object(sentence: str) -> bool:
    return bool(BARE_RESULT.match(without_vocative(sentence))) or not names_object(sentence)


def support_for(sentences: list[Sentence], core: Sentence, kind: str) -> tuple[list[int], str]:
    """Indici delle frasi che compongono la citazione e un eventuale avviso per chi rivede."""
    chosen = [core.index]
    if kind == "decisione":
        if not needs_object(core.text):
            return chosen, ""
        # L'oggetto del voto lo dice chi dà l'esito (di norma la Presidenza), anche prima di un'interruzione.
        for position in range(core.index - 1, max(-1, core.index - 1 - MAX_RESULT_LOOKBACK), -1):
            previous = sentences[position]
            if previous.section != core.section:
                break
            if previous.speaker == core.speaker and names_object(previous.text):
                chosen.insert(0, position)
                # "Metto ai voti il ..." può a sua volta dipendere da una frase precedente.
                return chosen, ""
        return chosen, "oggetto della decisione non individuato: leggere il contesto"
    first = core
    short = len(without_vocative(core.text).split()) <= SHORT_SENTENCE_WORDS
    for step in range(MAX_CONTEXT_STEPS):
        # Una frase molto breve raramente dice da sola di che cosa parla: si recupera almeno la precedente.
        if not depends_on_previous(first.text) and not (short and step == 0):
            return chosen, ""
        position = first.index - 1
        if position < 0 or sentences[position].turn != first.turn or sentences[position].section != first.section:
            if not depends_on_previous(first.text):
                return chosen, ""
            return chosen, "la frase rimanda a qualcosa detto prima dell'intervento: leggere il contesto"
        first = sentences[position]
        chosen.insert(0, position)
    warning = "contesto forse incompleto: leggere le frasi precedenti" if depends_on_previous(first.text) else ""
    return chosen, warning


def join_parts(sentences: list[Sentence], indexes: list[int]) -> list[str]:
    """Raggruppa le frasi consecutive in frammenti testuali."""
    parts: list[list[int]] = []
    for index in indexes:
        if parts and index == parts[-1][-1] + 1 and not sentences[index].gap_before:
            parts[-1].append(index)
        else:
            parts.append([index])
    return [" ".join(sentences[i].text for i in part) for part in parts]


AMMISSIBILITA = re.compile(r"improcedibil|improponibil|inammissibil|preclus", re.I)
COMMITTEE_OPINION = re.compile(r"ha(?:nno)? espresso parere", re.I)


def decision_type(text: str) -> str:
    """Distingue il voto dell'Aula dal parere di una Commissione e dalle altre decisioni."""
    core = without_vocative(text)
    if BARE_RESULT.match(core) or re.search(r"\bil senato (?:non )?approva\b", core, re.I):
        return "voto_in_aula"
    if AMMISSIBILITA.search(core):
        return "ammissibilita"
    if COMMITTEE_OPINION.search(core):
        return "parere_commissione"
    return "decisione_riferita"


def claim_type(text: str) -> str:
    lowered = text.lower()
    if re.search(r"\b(?:vot|approvat|respint|bocciat|improcedibil|improponibil)\w*|il senato (?:non )?approva", lowered):
        return "votazione"
    if re.search(r"\b(?:disegno di legge|decreto-legge|emendamento|legge|articolo)\b", lowered):
        return "atto_parlamentare"
    if re.search(r"\d", lowered) and re.search(r"%|per cento|milion|miliard|euro|mila", lowered):
        return "dato_quantitativo"
    if re.search(r"istat|inps|inail|occupaz|inflazione|\bpil\b|popolaz", lowered):
        return "statistica"
    if re.search(r"\b(?:scadenza|entro|fino al)\b", lowered):
        return "scadenza"
    return "fatto_generico"


def modality(text: str) -> str:
    lowered = text.lower()
    flags: list[str] = []
    if re.search(r"\b(?:non|mai|nessun\w*|né)\b", lowered):
        flags.append("negazione")
    if re.search(r"\b(?:se|qualora|purché|a condizione)\b", lowered):
        flags.append("condizione")
    if re.search(r"\b(?:secondo|ha detto|hanno detto|afferma|sostiene)\b", lowered):
        flags.append("discorso_riportato")
    return "|".join(flags) or "affermazione"


def extract_claims(sentences: list[Sentence]) -> tuple[list[dict[str, object]], dict[str, int]]:
    candidates: list[dict[str, object]] = []
    for sentence in sentences:
        kind = classify(sentence.text, sentence.speaker)
        if kind:
            indexes, warning = support_for(sentences, sentence, kind)
            if (
                kind == "decisione"
                and decision_type(sentence.text) == "parere_commissione"
                and not sentence.act
                and not any(DECISION_OBJECT.search(sentences[i].text) for i in indexes)
            ):
                continue
            candidates.append({"core": sentence, "kind": kind, "indexes": indexes, "warning": warning,
                               "recuperata": kind == "affermazione" and not _classify(sentence.text, sentence.speaker)})
    # Un'affermazione interamente contenuta nella citazione di un'altra non si ripete.
    covering: dict[int, list[set[int]]] = {}
    for item in candidates:
        if item["recuperata"]:
            continue
        for index in item["indexes"]:
            covering.setdefault(index, []).append(set(item["indexes"]))
    kept = [
        item for item in candidates
        if item["kind"] == "decisione"
        or affermazioni.carries_own_fact(item["core"].text)
        or not any(set(item["indexes"]) < other for other in covering.get(item["core"].index, []))
    ]
    grouped: dict[tuple[str, str], dict[str, object]] = {}
    for item in kept:
        parts = join_parts(sentences, item["indexes"])
        key = (item["core"].act, normalize(" ".join(parts)))
        if key in grouped:
            grouped[key]["occurrences"] += 1
            continue
        grouped[key] = {**item, "parts": parts, "occurrences": 1}
    stats = {
        "frasi": len(sentences),
        "candidati": len(candidates),
        "assorbiti_come_contesto": len(candidates) - len(kept),
        "ripetizioni_identiche": len(kept) - len(grouped),
        "claim": len(grouped),
    }
    return list(grouped.values()), stats


def act_titles(sentences: list[Sentence]) -> dict[str, str]:
    """Titolo completo di ogni atto: il titolo dell'ordine del giorno più lungo che ne riporta il numero.

    Le riprese di una discussione indicano solo il numero, quindi il titolo va preso dalla prima apertura.
    """
    titles: dict[str, str] = {}
    for sentence in sentences:
        if not sentence.act or "," in sentence.act:
            continue
        number = sentence.act.rsplit(" ", 1)[-1]
        match = re.search(rf"\({re.escape(number)}\)\s*(.+)", sentence.heading)
        if match and len(match.group(1)) > len(titles.get(sentence.act, "")):
            titles[sentence.act] = match.group(1).strip()
    return titles


DECISION_FIELDS = ("oggetto_decisione", "esito_decisione", "organo_decisione", "passaggi_collegati")


def decision_details(sentences: list[Sentence], core: Sentence, kind: str, quote: str) -> dict[str, str]:
    """Oggetto, organo ed esito come li dichiara il testo, più gli eventuali passaggi collegati."""
    empty = {**{key: "" for key in DECISION_FIELDS}, "avviso": ""}
    text = without_vocative(core.text)
    if not kind:
        if not OUTCOME.search(text):
            return empty
        reason = decisioni.not_a_decision(text, core.speaker)
        external = decisioni.external_opinion(text)
        if external:
            return {**empty, "organo_decisione": external["organo"], "esito_decisione": f"parere {external['polarita']}",
                    "oggetto_decisione": external["oggetto"], "avviso": reason}
        return {**empty, "avviso": reason}
    target = decisioni.decision_object(core.text, quote)
    found = decisioni.opinion(core.text)
    organ = {
        "voto_in_aula": "Assemblea del Senato", "ammissibilita": "Presidenza del Senato",
        "parere_commissione": found["organo"] if found else "",
    }.get(kind, "")
    outcome = decisioni.decision_outcome(kind, text)
    linked: list[dict[str, object]] = []
    notes = []
    items = re.findall(decisioni.ITEM, target) if re.match(r"(?:ordin|emendament|subemendament)", target, re.I) else []
    flags = decisioni.agenda_flags(core.text)
    if len(items) == 1 and (flags["accolto"] or flags["non_posto"]):
        linked = decisioni.linked_agenda_passages(sentences, core.index, items[0])
        if linked and not flags["accolto"]:
            notes.append("in passaggi distinti c'è una proposta di accoglimento (passaggi_collegati): la frase "
                         "dell'esito non dichiara l'accoglimento, quindi non è attribuito")
    return {
        "oggetto_decisione": target, "esito_decisione": outcome, "organo_decisione": organ,
        "passaggi_collegati": json.dumps(linked, ensure_ascii=False) if linked else "", "avviso": "; ".join(notes),
    }


STATEMENT_FIELDS = ("proposizione", "modalita_fatto", "parti_escluse", "riferimenti_risolti")


def statement_details(sentences: list[Sentence], core: Sentence, kind: str, quote: str) -> dict[str, str]:
    """Per un'affermazione: la parte verificabile (parole della citazione), tempi e condizioni, antecedenti."""
    if kind != "affermazione":
        return {key: "" for key in STATEMENT_FIELDS}
    text = without_vocative(core.text)
    found = affermazioni.proposition(text)
    previous = [(s.text, s.pages) for s in sentences[max(0, core.index - 12) : core.index]
                if s.turn == core.turn and s.section == core.section]
    references = affermazioni.resolve_references(found["testo"], previous)
    return {
        "proposizione": found["testo"],
        "modalita_fatto": "; ".join(found["modalita"]),
        "parti_escluse": json.dumps(found["escluse"], ensure_ascii=False) if found["escluse"] else "",
        "riferimenti_risolti": json.dumps(references, ensure_ascii=False) if references else "",
    }


def to_rows(
    sentences: list[Sentence], claims: list[dict[str, object]], metadata: dict[str, str], source: str
) -> list[dict[str, str]]:
    seduta_id = f"sen_{metadata['legislatura']}_{metadata['numero']}_{metadata['data'].replace('-', '_')}"
    now = utc_now()
    titles = act_titles(sentences)
    rows: list[dict[str, str]] = []
    for item in claims:
        core: Sentence = item["core"]
        indexes: list[int] = item["indexes"]
        quote = " [...] ".join(item["parts"])
        pages = sorted({page for index in indexes for page in sentences[index].pages})
        around = [
            s for s in sentences[max(0, indexes[0] - 2): indexes[-1] + 2] if s.section == core.section
        ]
        context, last_turn = [], None
        for s in around:
            context.append(f"{s.speaker}: {s.text}" if s.turn != last_turn else s.text)
            last_turn = s.turn
        about = f"Seduta del Senato n. {metadata['numero']} del {metadata['data_estesa']}"
        if core.act:
            about += f", {core.act}"
        decision = decision_type(core.text) if item["kind"] == "decisione" else ""
        details = decision_details(sentences, core, decision, quote)
        statement = statement_details(sentences, core, item["kind"], quote)
        if decision == "parere_commissione":
            about += " (parere di una Commissione, non esito di un voto dell'Assemblea)"
        rows.append(
            {
                "schema_version": "1.0",
                "seduta_id": seduta_id,
                "claim_id": "clm_" + hashlib.sha256(
                    f"{seduta_id}|{core.act}|{normalize(quote)}".encode("utf-8")
                ).hexdigest()[:20],
                "fonte_intervento": "Senato - Assemblea",
                "file_origine": source,
                "data_seduta": metadata["data"],
                "pagina": str(pages[0]),
                "pagine": json.dumps(pages),
                "oratore": core.speaker,
                "identita_parlante": "incerta" if core.speaker == "incerto" else "da resoconto ufficiale",
                "citazione": quote,
                "frase_nucleo": core.text,
                "frammenti_citazione": json.dumps(item["parts"], ensure_ascii=False),
                "atto_in_esame": core.act,
                "titolo_atto": titles.get(core.act, ""),
                "titolo_sezione": core.heading,
                "contesto": " ".join(context),
                "tipo_estrazione": item["kind"],
                "tipo_decisione": decision,
                **{key: details[key] for key in DECISION_FIELDS},
                **statement,
                "fonte_claim": "pdf",
                "parlante": core.speaker,
                "avviso_estrazione": "; ".join(part for part in (item["warning"], details["avviso"]) if part),
                "timestamp_inizio": "",
                "timestamp_fine": "",
                "minuto_riascolto": "",
                "domanda_verifica": f"{about}. La dichiarazione è accurata? «{quote}»",
                "claim_type": claim_type(core.text),
                "modalita": modality(core.text),
                "occorrenze": str(item["occurrences"]),
                "passaggi_estrazione": json.dumps([item["kind"]]),
                "metodo_estrazione": PDF_METHOD,
                "esito_proposto": "da_verificare",
                "motivazione_esito": "Affermazione estratta dal resoconto; ricerca non ancora eseguita.",
                "ricerca_completata": "false",
                "stato_revisione": "da_revisionare",
                "esito_umano": "",
                "note_revisore": "",
                "presente_nell_ultima_estrazione": "true",
                "metodo_esito": "",
                "estratto_il_utc": now,
                "creato_il_utc": now,
                "aggiornato_il_utc": now,
            }
        )
    return rows


def extract_from_pdf(pdf_path: Path, source_url: str = "") -> tuple[list[dict[str, str]], dict[str, object]]:
    """Claim del resoconto e informazioni sull'estrazione (seduta, pagine lette, conteggi)."""
    pages, metadata = read_report(pdf_path)
    sentences = parse_sentences(pages)
    claims, stats = extract_claims(sentences)
    rows = to_rows(sentences, claims, metadata, source_url or Path(pdf_path).name)
    info = {**metadata, "pagine_lette": [pages[0][0], pages[-1][0]], **stats}
    return rows, info


def compact(text: str) -> str:
    """Solo lettere e cifre: spazi, trattini e punteggiatura cambiano con l'impaginazione."""
    return "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if c.isalnum())


def quote_fragments(claim: dict[str, str]) -> list[str]:
    saved = claim.get("frammenti_citazione")
    if saved:
        return [str(part) for part in json.loads(saved)]
    return [part.strip() for part in str(claim.get("citazione", "")).split("[...]") if part.strip()]


def fragments_in_order(page_lines: dict[int, list[str]], page_numbers: list[int], fragments: list[str]) -> bool:
    """True se ogni frammento si trova nelle pagine indicate, nell'ordine dato e senza sovrapporsi."""
    if not fragments or any(number not in page_lines for number in page_numbers):
        return False
    text = compact(" ".join(line for number in sorted(page_numbers) for line in page_lines[number]))
    position = 0
    for fragment in fragments:
        wanted = compact(fragment)
        found = text.find(wanted, position)
        if not wanted or found < 0:
            return False
        position = found + len(wanted)
    return True
