"""Scelta del passaggio e accettazione di una fonte, per claim da resoconto PDF o da SRT.

Tutto ciò che motiva l'accettazione viene dal testo del documento acquisito: titolo e snippet del provider
non entrano qui. Il modulo confronta parole, numeri e riferimenti: dice se un brano riguarda il fatto cercato
e che cosa manca, non se lo conferma o lo smentisce.

Il fatto da cercare è un dizionario:
    nucleo            frase principale (testo originale)
    contesto          frasi della fonte necessarie a identificare il fatto (lista, vuota se non servono)
    serve_contesto    True se la frase principale da sola non identifica il fatto
    contesto_intervento  frasi precedenti garantite dello stesso intervento ([] se non si può garantirlo)
    riferimento       pronome o dimostrativo della frase principale che rimanda altrove ("tutto ciò"), o ""
    decisione         "" oppure voto | parere | ammissibilita | accoglimento | verbale | gia_approvato
    oggetto           oggetto della decisione ("emendamento 2.1", "ordine del giorno G2.100", ...)
    esito             esito dichiarato dal claim ("positivo", "negativo", testo del parere, ...)
    atti              numeri del disegno di legge (stringhe), eventualmente vuoto
    richiama_atto     True se la frase principale parla di "questo decreto/disegno di legge"
    decreto           numero del decreto-legge convertito, o ""
    legislatura       intero o None
    seduta            numero della seduta (stringa) o ""
    parlante          chi pronuncia la frase: non è per questo il soggetto del fatto
    data_seduta       "11 novembre 2026" o ""
    commissione       numero della Commissione del parere, o ""
    evento            per un evento di un atto dichiarato da un'affermazione:
                      {"tipo", "provenienza", "destinazione", "organo"}, altrimenti assente o None
    identificativi    atti citati dal claim: {"decreto"|"legge"|"senato"|"camera"|"ddl": [numeri]}
    ramo              per l'approvazione di un intero atto: "senato" o "camera"
    decreto_anno      anno del decreto-legge convertito, o ""
    organo_esterno    organismo non parlamentare di cui un'affermazione riferisce il parere, o ""
"""
from __future__ import annotations

import math
import re
import unicodedata
import urllib.parse
from bisect import bisect_right
from collections import Counter, OrderedDict
from functools import lru_cache
from typing import Any

from workers import decisioni_parlamentari as decisioni
from workers.affermazioni import person_list
from workers import antecedente, copertura, fatto_cercato, resoconto_senato, voci

SELECTOR_VERSION = "9"
# Le due regole della versione 9, separabili per verificarle una alla volta.
USE_ITEM_PASSAGES = False
USE_REBUILT_REFERENCE = True
MAX_PASSAGE = 1200
MAX_DECISION_PASSAGE = 1800
PARLIAMENT_DOMAINS = ("senato.it", "camera.it", "parlamento.it")


# --- Testo del documento --------------------------------------------------------------------------

@lru_cache(maxsize=None)
def _fold_char(char: str) -> str:
    if char in "’‘`´":
        return "'"
    base = unicodedata.normalize("NFKD", char)[0].lower()
    return base[0] if base else char


def fold(text: str) -> str:
    """Minuscole senza accenti; ha la stessa lunghezza del testo, quindi le posizioni coincidono."""
    return "".join(map(_fold_char, text))


JOINABLE = re.compile(r"(?<=[^\W\d_])-[ \t\r]*\n\s*(?=[a-zà-öø-ÿ])|\s+")


def clean_with_map(raw: str) -> tuple[str, list[int]]:
    """Ricompone le righe: sillabazioni unite, spazi singoli, "\\n" solo tra paragrafi.

    La seconda lista dice, per ogni carattere pulito, la sua posizione nel testo originale.
    """
    pieces: list[str] = []
    positions: list[int] = []
    last = 0

    def keep(start: int, end: int) -> None:
        pieces.append(raw[start:end])
        positions.extend(range(start, end))

    for match in JOINABLE.finditer(raw):
        keep(last, match.start())
        last = match.end()
        gap = match.group(0)
        if gap.startswith("-"):
            continue
        follows = raw[last : last + 1]
        if not positions or not follows or (follows in ".,;:" and not raw[last + 1 : last + 2].isdigit()):
            continue
        pieces.append("\n" if gap.count("\n") >= 2 else " ")
        positions.append(match.start())
    keep(last, len(raw))
    return "".join(pieces), positions


def clean(raw: str) -> str:
    return clean_with_map(raw)[0].strip()


def _segments(text: str) -> list[tuple[int, int]]:
    """Frasi del testo pulito come intervalli; i blocchi senza punteggiatura sono spezzati a ~500 caratteri."""
    spans: list[tuple[int, int]] = []
    start = 0
    for match in re.finditer(r"\n|(?<=[.!?;…])[»”\"')\]]*[ ]+(?=[«“\"'(\[]*[A-ZÀ-Ü0-9])", text):
        if match.group(0) != "\n" and resoconto_senato.ABBREVIATION.search(
            text[max(start, match.start() - 12) : match.end()].rstrip()
        ):
            continue
        spans.append((start, match.start() if match.group(0) == "\n" else match.end()))
        start = match.end()
    spans.append((start, len(text)))
    result: list[tuple[int, int]] = []
    for begin, end in spans:
        while end - begin > 600:
            cut = text.rfind(" ", begin + 250, begin + 500)
            cut = cut + 1 if cut > 0 else begin + 500
            result.append((begin, cut))
            begin = cut
        if text[begin:end].strip():
            result.append((begin, end))
    return result


class Document:
    def __init__(self, document: dict[str, Any]) -> None:
        pages = document.get("page_texts") or []
        self.url = str(document.get("url") or "")
        self.record = is_speech_record(document)
        if any(str(page.get("text") or "").strip() for page in pages):
            self.raw = "\n".join(str(page.get("text") or "") for page in pages)
            self.page_starts, self.page_numbers, offset = [], [], 0
            for page in pages:
                self.page_starts.append(offset)
                self.page_numbers.append(page.get("page"))
                offset += len(str(page.get("text") or "")) + 1
        else:
            self.raw = str(document.get("text") or "")
            self.page_starts, self.page_numbers = [], []
        self.text, self.positions = clean_with_map(self.raw)
        self.folded = fold(self.text)
        self.segments = _segments(self.text)
        self.segment_starts = [start for start, _ in self.segments]
        self._words: list[set[str]] | None = None
        self._acts: list[tuple[int, str, str, str]] | None = None
        self._links: list[tuple[str, str, int, int]] | None = None

    @property
    def words(self) -> list[set[str]]:
        if self._words is None:
            self._words = [word_keys(self.folded[a:b]) for a, b in self.segments]
        return self._words

    def segment_at(self, position: int) -> int:
        return max(bisect_right(self.segment_starts, position) - 1, 0)

    def raw_span(self, start: int, end: int) -> tuple[int, int]:
        while start < end and self.text[start].isspace():
            start += 1
        while end > start and self.text[end - 1].isspace():
            end -= 1
        return (self.positions[start], self.positions[end - 1] + 1) if end > start else (0, 0)

    def pages_of(self, start: int, end: int) -> list[int]:
        if not self.page_starts:
            return []
        first, last = self.raw_span(start, end)
        low = bisect_right(self.page_starts, first) - 1
        high = bisect_right(self.page_starts, max(last - 1, first)) - 1
        return [number for number in self.page_numbers[max(low, 0) : high + 1]]

    def chamber(self) -> str:
        """"camera", "senato" oppure "": chi ha prodotto il documento."""
        host = (urllib.parse.urlparse(self.url).hostname or "").lower()
        head = self.folded[:1500]
        if host.endswith("camera.it") or re.search(r"atti parlamentari .{0,20}camera dei deputati", head):
            return "camera"
        if host.endswith("senato.it") or re.search(r"senato della repubblica", head):
            return "senato"
        return ""

    def legislature(self) -> int | None:
        found: set[int] = set()
        for match in re.finditer(r"\blegislatura\s+(\d{1,2})\s?[ªa°^]?\s*-", self.folded):
            found.add(int(match.group(1)))
        for match in re.finditer(r"\b([xvi]{2,6})\s+legislatura\b", self.folded[:4000]):
            found.add(_from_roman(match.group(1)))
        if not found:
            match = re.search(r"(?:[?&]leg=|/leg)(\d{1,2})\b", self.url.lower())
            if match and int(match.group(1)) > 0:
                found.add(int(match.group(1)))
        return found.pop() if len(found) == 1 else None

    def acts(self) -> list[tuple[int, str, str, str]]:
        """(posizione, numero, camera, tipo): intestazioni dell'ordine del giorno e citazioni di atti."""
        if self._acts is None:
            found: dict[int, tuple[int, str, str, str]] = {}
            for pattern, chamber, kind in ACT_PATTERNS:
                for match in pattern.finditer(self.folded):
                    found.setdefault(match.start(1), (match.start(1), match.group(1), chamber, kind))
            self._acts = sorted(found.values())
        return self._acts


HEADING_WORDS = (
    r"conversione|delega|disposizioni|modific|norme|istituzione|ratifica|introduzione|interventi|"
    r"dichiarazione|misure|proroga|riforma|bilancio|rendiconto|revisione|legge\b"
)
ACT_PATTERNS = (
    (re.compile(r"\ba\.\s?c\.\s*(?:n\.\s*)?(\d{1,4})\b"), "camera", "citazione"),
    (re.compile(r"\batto camera\s*(?:n\.\s*)?(\d{1,4})\b"), "camera", "citazione"),
    (re.compile(r"\((?:c\.|camera)\s*(\d{2,4})(?:-[a-z])?\)"), "camera", "citazione"),
    (re.compile(r"\ba\.\s?s\.\s*(?:n\.\s*)?(\d{1,4})\b(?!\s*/)"), "senato", "citazione"),
    (re.compile(r"\batto senato\s*(?:n\.\s*)?(\d{1,4})\b"), "senato", "citazione"),
    (re.compile(rf"\((\d{{2,4}})(?:-[a-z](?:/[a-z])?)?\)\s*[\"«]?(?={HEADING_WORDS})"), "", "intestazione"),
    (re.compile(r"\b(?:disegn[oi] di legge|ddl|d\.d\.l\.)(?:\s+senato)?\s*n\.\s*(\d{1,4})\b"), "", "citazione"),
    (re.compile(r"\bdisegn[oi] di legge:?\s*\((\d{2,4})(?:-[a-z])?\)"), "", "intestazione"),
)


def _from_roman(value: str) -> int:
    numbers = {"i": 1, "v": 5, "x": 10}
    total, previous = 0, 0
    for char in reversed(value):
        current = numbers[char]
        total += -current if current < previous else current
        previous = max(previous, current)
    return total


_DOCUMENTS: OrderedDict[tuple, Document] = OrderedDict()


def parsed(document: dict[str, Any]) -> Document:
    key = (document.get("url"), len(str(document.get("text") or "")), document.get("content_hash"),
           hash(str(document.get("text") or "")))
    if key not in _DOCUMENTS:
        _DOCUMENTS[key] = Document(document)
        while len(_DOCUMENTS) > 8:
            _DOCUMENTS.popitem(last=False)
    return _DOCUMENTS[key]


def passage_at(document: dict[str, Any], start: int, end: int) -> str:
    """Ritrova un brano salvato dalle sue posizioni nel testo del documento."""
    return clean(parsed(document).raw[start:end])


BLOCKED_PAGE = re.compile(
    r"checking your browser|enable javascript|javascript is (?:disabled|required)|abilitare javascript|"
    r"attiva(?:re)? javascript|access denied|accesso negato|just a moment\.\.\.|captcha|request unsuccessful|"
    r"403 forbidden|404 not found|pagina non trovata"
)


LOGIN_WALL = re.compile(
    r"accedi per (?:continuare|leggere|visualizzare)|effettua l'accesso per|accedi o (?:iscriviti|registrati)|"
    r"iscriviti per (?:continuare|leggere)|crea un account per continuare|sign in to (?:continue|view|see)|"
    r"log ?in to (?:continue|view|see)|join linkedin to|you must be logged in"
)
FOOTER_WORDS = re.compile(
    r"copyright|\u00a9|privacy|\btermini\b|cookie|contattaci|\binformazioni\b|\bstampa\b|creator|pubblicit|"
    r"accessibilit|note legali|sviluppatori|\bterms\b|contact us"
)
REAL_SENTENCE = re.compile(r"(?:[^\W\d_]+[\u2019']?[ ,:;]+){7,}[^\W\d_]+[.!?]")


def unreadable_reason(text: str) -> str:
    """Perché il testo acquisito non si può usare ('' se è leggibile)."""
    stripped = re.sub(r"\s+", " ", text or "").strip()
    if len(stripped) < 80:
        return f"testo assente o quasi assente ({len(stripped)} caratteri)"
    if len(stripped) < 3000 and BLOCKED_PAGE.search(stripped.lower()):
        return "pagina di blocco, errore o richiesta di JavaScript invece del contenuto"
    if len(stripped) < 3000 and LOGIN_WALL.search(stripped.lower()):
        return "schermata di accesso invece del contenuto"
    if len(stripped) < 1500 and not REAL_SENTENCE.search(stripped) and len(set(FOOTER_WORDS.findall(stripped.lower()))) >= 4:
        return "solo piè di pagina o menu del sito, senza il contenuto"
    sample = stripped[:20000]
    visible = sample.replace(" ", "")
    if sum(char.isalpha() for char in visible) / len(visible) < 0.4:
        return "testo estratto senza parole riconoscibili"
    tokens = sample.split()
    if sample.count("�") > len(sample) * 0.02 or sum(map(len, tokens)) / len(tokens) > 25:
        return "testo estratto corrotto"
    if sum(len(token) == 1 and token.isalpha() for token in tokens) / len(tokens) > 0.45:
        return "testo estratto con lettere separate"
    return ""


# --- Parole, numeri, periodi, territori -----------------------------------------------------------

STOPWORDS = set(
    """il lo la i gli le un uno una di a da in con su per tra fra e ed o ma se che chi cui non né del dello della dei
    degli delle al allo alla ai agli alle dal dallo dalla dai dagli dalle nel nello nella nei negli nelle sul sullo
    sulla sui sugli sulle col coi dell all dall nell sull quell quest anche ancora sempre solo soltanto circa quasi
    oltre piu meno molto molti molta poco tutto tutti tutta tutte ogni questo questa questi queste quello quella
    quelli quelle quel suo sua suoi sue loro nostro nostra nostri nostre vostro vostra vostri vostre mio mia
    essere stato stata stati state sono siamo siete era erano sara saranno sia avere abbiamo avete hanno aveva avevano
    avuto fatto fatta fatti fare viene vengono venire quindi infatti dunque pertanto perche quando come dove mentre
    cosa cose parte modo caso punto proprio appunto naturalmente davvero invece quale quali quanto quanta quanti
    addirittura inoltre poi gia ora oggi ieri domani qui li ci vi ne si mi ti ce essa esso essi presidente signor
    signora onorevole onorevoli colleghi senatore senatrice senatori ministro vorrei voglio ricordare dire detto
    ricordo parlare parlando prima dopo senza contro verso fino durante altro altra altri altre stesso stessa solo
    pari fronte grazie ben anno anni euro percento cento miliardi miliardo milioni milione mila cio arrivato
    arrivata arrivati arrivate""".split()
)


def stem(word: str) -> str:
    """Radice grezza: unisce singolare, plurale e genere (iscritti/iscritto, approva/approvato no)."""
    if len(word) >= 5 and word[-1] in "aeiou":
        word = word[:-1]
        if word.endswith(("ch", "gh")):
            word = word[:-1]
        elif word.endswith("i") and len(word) >= 5:
            word = word[:-1]
    return word


def word_keys(text: str) -> set[str]:
    """Radici delle parole e, con il prefisso "=", le parole intere: i nomi propri si confrontano solo intere."""
    words = re.findall(r"[a-z]+", fold(text))
    return {stem(word) for word in words} | {"=" + word for word in words}


def content_terms(text: str) -> dict[str, str]:
    """{radice: parola come compare nel testo} per le parole che distinguono un fatto."""
    terms: dict[str, str] = {}
    for match in re.finditer(r"[a-z]+", fold(text)):
        word = match.group(0)
        if len(word) > 2 and word not in STOPWORDS and word not in MONTH_SET:
            terms.setdefault(stem(word), text[match.start() : match.end()])
    return terms


MONTHS = tuple(fold(month) for month in resoconto_senato.MONTHS)
MONTH_SET = set(MONTHS)
SPELLED = {"un": 1, "due": 2, "tre": 3, "quattro": 4, "cinque": 5, "sei": 6, "sette": 7, "otto": 8, "nove": 9,
           "dieci": 10}
SCALES = {"mila": 1e3, "milione": 1e6, "milioni": 1e6, "mln": 1e6, "miliardo": 1e9, "miliardi": 1e9, "mld": 1e9}
QUANTITY = re.compile(
    r"(?<![\w.,/])(?P<number>\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?|"
    + "|".join(SPELLED)
    + r")(?![\w]|[.,]\d|/)"
    r"(?:\s*(?P<percent>%|per ?cento\b|punti percentuali)|\s+(?P<scale>mila|milion[ei]|miliard[oi]|mld|mln)\b)?"
    r"(?:\s*(?:di\s+)?(?P<euro>euro\b|€))?"
    r"(?:\s+(?:di\s+)?(?P<noun>[a-z]{3,}))?"
)
REFERENCE_BEFORE = re.compile(
    r"(?:\bn\.|\bnumero|\barticol[oi]|\bart\.|\bcomma|\blegge|\bemendament[oi]|\bem\.|\bseduta|\bpag(?:ina|\.)|"
    r"\bddl|\ba\.s\.|\ba\.c\.|\ballegato|\btabella)\s*$"
)


def quantities(text: str) -> list[dict[str, Any]]:
    """Cifre con unità: percentuali, importi, conteggi di qualcosa. Anni, date e numeri di atti sono esclusi."""
    folded, found = fold(text), []
    for match in QUANTITY.finditer(folded):
        raw, noun = match.group("number"), match.group("noun") or ""
        scale, percent = match.group("scale"), match.group("percent")
        if raw in SPELLED:
            if not scale:
                continue
            value = float(SPELLED[raw])
        else:
            if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?", raw):
                value = float(raw.replace(".", "").replace(",", "."))
            else:
                value = float(raw.replace(",", "."))
        if REFERENCE_BEFORE.search(folded[max(0, match.start() - 20) : match.start()]):
            continue
        if noun in MONTH_SET:
            continue
        money = bool(match.group("euro"))
        if percent:
            unit = "percentuale"
        elif money:
            unit = "euro"
        elif scale and scale != "mila":
            unit = "milioni"  # importo o conteggio: la parola "euro" manca
        elif noun and noun not in STOPWORDS - {"anni", "anno"}:
            unit = "n:" + stem(noun)
        else:
            continue
        if not (percent or scale or money) and re.fullmatch(r"(?:19|20)\d{2}", raw):
            continue
        value *= SCALES.get(scale or "", 1)
        shown = text[match.start() : match.end("euro") if money else match.end("scale") if scale
                     else match.end("percent") if percent else match.end()]
        # "da +4,2% a +5,4%": il primo è il valore di partenza, non il dato riportato.
        initial = bool(re.search(r"\bda\s+[+\-]?\s?$", folded[max(0, match.start() - 6) : match.start()]))
        found.append({"value": value, "unit": unit, "text": shown.strip(), "partenza": initial})
    return found


def same_unit(first: str, second: str) -> bool:
    return first == second or {first, second} == {"euro", "milioni"}


def periods(text: str) -> tuple[set[str], set[str]]:
    folded = fold(text)
    years = set(re.findall(r"(?<![\w.,/])(19\d{2}|20[0-3]\d)(?![\w]|[.,]\d)", folded))
    # "articolo 5 ... legge n. 2016": un numero di atto non è un anno.
    for match in re.finditer(r"\bn\.\s*((?:19|20)\d{2})\b", folded):
        years.discard(match.group(1))
    return years, {month for month in MONTHS if re.search(rf"\b{month}\b", folded)}


RELATIVE_PERIOD = re.compile(
    r"\b(?:quest'anno|l'anno scorso|lo scorso (?:anno|mese)|(?:ad|a) oggi|quest'ultimo|negli ultimi \w+|"
    r"nell'ultimo \w+|il mese scorso|attualmente|finora|ad ora)\b"
)
TERRITORIES = {
    "stato": {
        "Italia": r"itali(?:a|an[oaie])", "Francia": r"franc(?:ia|es[ei])", "Germania": r"german(?:ia)|tedesc\w+",
        "Spagna": r"spagn(?:a|ol[oaie])", "Grecia": r"grec(?:ia|[oaie])", "Portogallo": r"portog\w+",
        "Regno Unito": r"regno unito|britannic\w+", "Stati Uniti": r"stati uniti|statunitens\w+",
        "Cina": r"cina|cines[ei]", "Russia": r"russ(?:ia|[oaie])", "Polonia": r"polon\w+", "Austria": r"austri\w+",
    },
    "regione": {
        name: pattern for name, pattern in (
            ("Abruzzo", "abruzzo"), ("Basilicata", "basilicata"), ("Calabria", "calabria"), ("Campania", "campania"),
            ("Emilia-Romagna", "emilia[- ]romagna"), ("Friuli", "friuli"), ("Lazio", "lazio"),
            ("Liguria", "liguria"), ("Lombardia", "lombardia"), ("Molise", "molise"), ("Piemonte", "piemonte"),
            ("Puglia", "puglia"), ("Sardegna", "sardegna"), ("Sicilia", "sicilia"), ("Toscana", "toscana"),
            ("Trentino-Alto Adige", "trentino"), ("Umbria", "umbria"), ("Valle d'Aosta", "valle d'aosta"),
            ("Veneto", "veneto"), ("Marche", "regione marche|nelle marche"),
        )
    },
    "area": {"Unione europea": r"unione europea|\bue\b", "area euro": r"area (?:dell')?euro|eurozona"},
}


def territories(text: str) -> dict[str, set[str]]:
    folded = fold(text)
    return {
        level: {name for name, pattern in names.items() if re.search(rf"\b(?:{pattern})\b", folded)}
        for level, names in TERRITORIES.items()
    }


NOT_NAMES = STOPWORDS | set(
    """governo senato camera italia aula parlamento repubblica commissione stato consiglio ministri assemblea
    costituzione regolamento paese gruppo legge decreto europa maggioranza opposizione conversione disposizioni
    disegno""".split()
)


def proper_names(text: str) -> dict[str, str]:
    names: dict[str, str] = {}
    for match in re.finditer(r"(?<=[a-zà-ÿ,;:] )(?:[A-Z][a-zà-ÿ’']+|[A-Z]{2,})", text):
        word = match.group(0).split("’")[0].split("'")[0]
        if len(word) > 2 and fold(word) not in NOT_NAMES and fold(word) not in MONTH_SET:
            names.setdefault("=" + fold(word), word)
    return names


def _clauses(text: str) -> list[str]:
    parts = [part.strip(" .:;,") for part in re.split(r"[;:]|,\s+(?=(?:ma|mentre|e|però|che|con)\b)|,(?=\s)", text)]
    merged: list[str] = []
    for part in parts:
        if not part:
            continue
        # Un inciso senza due parole informative o cifre non è una parte autonoma del claim.
        if merged and len(content_terms(part)) < 2 and not quantities(part):
            merged[-1] += ", " + part
        else:
            merged.append(part)
    if len(merged) > 1 and len(content_terms(merged[0])) < 2 and not quantities(merged[0]):
        merged[:2] = [", ".join(merged[:2])]
    return merged


# --- Risultato ------------------------------------------------------------------------------------

def _result(**values: Any) -> dict[str, Any]:
    base = {
        "accettato": False, "categoria": "non_pertinente", "motivo": "", "brano": "", "frase_pertinente": "",
        "pagine": [], "inizio": 0, "fine": 0, "riferimento": "", "contesto_documento": "", "punteggio": 0.0,
        "elementi_trovati": [], "elementi_mancanti": [], "elementi_incompatibili": [], "confronto": "",
        "copertura": "", "parte_coperta": "", "parte_non_coperta": "", "tipo_verifica": "testuale", "voci": [],
    }
    base.update(values)
    return base


def _located(source: Document, start: int, end: int, focus: tuple[int, int], max_chars: int) -> dict[str, Any]:
    """Brano salvato, pagine e posizioni. La frase in `focus` è sempre contenuta nel brano."""
    if end - start > max_chars:
        start, end = focus[0], min(max(focus[1], focus[0] + max_chars), end)
        end = min(end, start + max_chars)
    raw_start, raw_end = source.raw_span(start, end)
    pages = source.pages_of(start, end)
    passage = clean(source.raw[raw_start:raw_end])
    references = []
    if pages:
        references.append(f"pagina {pages[0]}" if len(pages) == 1 else f"pagine {pages[0]}-{pages[-1]}")
    article = re.search(r"\b(?:articolo|art\.)\s+\d+\w*", passage, re.I)
    table = re.search(r"\b(?:tabella|tavola|prospetto)\s*[0-9][0-9.]*", passage, re.I)
    references += [match.group(0) for match in (article, table) if match]
    references.append(f"caratteri {raw_start}-{raw_end} del testo acquisito")
    return {
        "brano": passage, "pagine": pages, "inizio": raw_start, "fine": raw_end,
        "riferimento": "; ".join(references),
        "frase_pertinente": clean(source.raw[slice(*source.raw_span(*focus))])[:max_chars],
    }


# --- Voti, pareri, ammissibilità ------------------------------------------------------------------

ITEM = r"(?:g\d+(?:\.\d+)*|\d+(?:\.\d+)+)"
NOT_FROM_CAMERA = r"(?!\s+(?:da|dal|dalla|dall'|dai))"
VOTE_FORMULA = re.compile(
    r"(?P<negativo>\bil senato non approva\b|\bnon (?:e |sono |viene |vengono )?approvat[oaie]\b|"
    r"\b(?:respint|bocciat)[oaie]\b|\bresp\.(?!\w))"
    r"|(?P<positivo>\bil senato approva\b|(?<!non )\bapprovat[oaie]\b" + NOT_FROM_CAMERA + r"|\bappr\.(?!\w))"
)
# In un resoconto contano solo le formule con cui l'esito viene proclamato: nei discorsi "bocciato" o
# "approvato" raccontano altri voti.
VOTE_RECORD_FORMULA = re.compile(
    r"(?P<negativo>\b(?:il senato|la camera) (?:non approva|respinge)\b|"
    r"\bnon (?:e |sono )?approvat[oaie](?=\s*[.;(])|\b(?:e |sono |risulta |risultano )respint[oaie](?=\s*[.;(])|"
    r"\bresp\.(?!\w))"
    r"|(?P<positivo>\b(?:il senato|la camera) approva\b|\b(?:e|sono) approvat[oaie](?=\s*[.;(])|\bappr\.(?!\w))"
)
OPINION_FORMULA = re.compile(r"\bparer[ei] (?:(?:in parte|del tutto) )?(non ostativ[oi]|contrari[oi]|favorevol[ei])")
ADMISSIBILITY_FORMULA = re.compile(r"\b(improcedibil|improponibil|inammissibil|preclus|ammissibil)\w*")
ACCEPTANCE_FORMULA = re.compile(
    r"\baccolt[oaie]\b(?:[^.;]{0,30}?come raccomandazione)?|\bnon (?:verra |verranno |sara |saranno |viene |e )?(?:post|mess)[oaie] ai voti\b"
)
MINUTES_FORMULA = re.compile(r"\b(?:approvat[oa]|si intende approvato)\b")
REFERRED_FORMULA = re.compile(r"\b(?:approvat|modificat|respint)[oaie] (?:in prima lettura )?dall(?:a camera|a camera dei deputati| ?senato)")
FORMULAS = {
    "voto": VOTE_FORMULA, "parere": OPINION_FORMULA, "ammissibilita": ADMISSIBILITY_FORMULA,
    "accoglimento": ACCEPTANCE_FORMULA, "verbale": MINUTES_FORMULA, "gia_approvato": REFERRED_FORMULA,
}
KIND_NAMES = {
    "voto": "voto", "parere": "parere", "ammissibilita": "ammissibilità", "accoglimento": "accoglimento",
    "verbale": "approvazione del processo verbale", "gia_approvato": "precedente approvazione",
}


def _outcome_of(kind: str, match: re.Match) -> str:
    if kind == "voto":
        return "negativo" if match.group("negativo") else "positivo"
    if kind == "parere":
        word = match.group(1)
        return "non ostativo" if word.startswith("non ost") else "contrario" if word.startswith("contr") else "favorevole"
    if kind == "ammissibilita":
        return "ammissibile" if match.group(1) == "ammissibil" else match.group(1) + "e"
    return match.group(0)


def _opposite(kind: str, claimed: str, found: str) -> bool:
    if not claimed:
        return False
    if kind == "voto":
        return claimed != found
    if kind == "parere":
        return (claimed == "contrario") != (found == "contrario")
    if kind == "ammissibilita":
        return (claimed == "ammissibile") != (found == "ammissibile")
    return False


def _object_spec(target: str) -> tuple[str, list[str]]:
    folded = fold(target)
    if "emendament" in folded:
        return "emendamento", list(dict.fromkeys(re.findall(ITEM, folded)))
    if "ordin" in folded and "giorno" in folded:
        return "ordine del giorno", list(dict.fromkeys(re.findall(ITEM, folded)))
    if folded.startswith("articol"):
        return "articolo", re.findall(r"\d+(?:-\w+)?", folded)[:1]
    if folded.startswith("disegno di legge"):
        return "disegno di legge", []
    if folded.startswith("mozion"):
        return "mozione", re.findall(r"\d+(?:\.\d+)?", folded)[:1]
    if folded.startswith("processo verbale"):
        return "processo verbale", []
    question = re.match(r"question[ei] (pregiudizial|sospensiv)", folded)
    if question:
        return f"questione {question.group(1)}", []
    return "", []


def _item_pattern(item: str) -> str:
    return rf"(?<![\w.]){re.escape(item)}(?!\w|\.\d)"


WHOLE_BILL = r"nel suo complesso|composto del solo articolo"


def _occurrences(source: Document, kind: str, items: list[str], target: str = "") -> list[tuple[int, int, set[str]]]:
    """(inizio, fine, numeri trovati) di ogni menzione dell'oggetto."""
    folded, found = source.folded, []
    if kind in {"emendamento", "ordine del giorno", "mozione"} and items:
        for item in items:
            for match in re.finditer(_item_pattern(item), folded):
                before = folded[max(0, match.start() - 140) : match.start()].split("\n")[-1]
                keyword = {"emendamento": r"emendament|\bem\.", "ordine del giorno": r"ordin[ei] del giorno|\bodg\b",
                           "mozione": r"mozion"}[kind]
                if item.startswith("g") or re.search(keyword, before):
                    found.append((match.start(), match.end(), {item}))
    else:
        pattern = {
            "articolo": rf"\barticolo {re.escape(items[0])}(?!\w|\.\d)" if items else r"(?!)",
            "disegno di legge": rf"\bdisegno di legge,?\s+(?:{WHOLE_BILL})" if re.search(WHOLE_BILL, fold(target))
            else r"\bdisegno di legge\b",
            "processo verbale": r"\bprocesso verbale\b",
            "questione pregiudizial": r"\bquestion[ei] pregiudizial[ei]\b",
            "questione sospensiv": r"\bquestion[ei] sospensiv[ae]\b",
        }.get(kind, r"(?!)")
        found = [(m.start(), m.end(), set(items)) for m in re.finditer(pattern, folded)]
    return sorted(found, key=lambda entry: entry[0])


def _span_end(source: Document, start: int, kind: str, items: list[str]) -> int:
    """La decisione sull'oggetto va cercata prima che si passi a un altro oggetto."""
    limit = min(start + MAX_DECISION_PASSAGE, len(source.text))
    window = source.folded[start:limit]
    stops = [len(window)]
    if kind == "disegno di legge":
        other = re.search(r"\bemendament[oi]\b|\bem\. \d|\bordine del giorno g", window[16:])
        if other:
            stops.append(other.start() + 16)
    other = re.search(r"\b(?:metto ai voti|passiamo (?:alla votazione|all'esame)?\s*)(?: ?dell'| ?l'| ?all')articolo", window[20:])
    if other and kind != "articolo":
        stops.append(other.start() + 20)
    if kind in {"emendamento", "ordine del giorno"}:
        keyword = r"emendament[oi]|\bem\." if kind == "emendamento" else r"ordin[ei] del giorno"
        for match in re.finditer(rf"(?:{keyword})\s+({ITEM})", window):
            number = match.group(1)
            # "identico all'emendamento 4.4" non apre un altro oggetto.
            if number not in items and not re.search(r"identic\w+ (?:all'|a )$", window[: match.start()]):
                stops.append(match.start())
                break
    return start + min(stops)


def _governing_act(source: Document, position: int, segment: tuple[int, int]) -> tuple[str, str, int | None]:
    """(numero dell'atto che governa la menzione, camera, posizione della citazione). '' se non si capisce."""
    acts = source.acts()
    inside = [act for act in acts if segment[0] <= act[0] < segment[1]]
    if inside:
        nearest = min(inside, key=lambda act: abs(act[0] - position))
        return nearest[1], nearest[2], nearest[0]
    before = [act for act in acts if act[0] < position]
    headings = [act for act in before if act[3] == "intestazione"]
    if headings:
        return headings[-1][1], headings[-1][2], headings[-1][0]
    recent = [act for act in before if position - act[0] <= 2500]
    if recent:
        if len({act[1] for act in recent}) == 1:
            return recent[-1][1], recent[-1][2], recent[-1][0]
        return "", "", None
    if len({act[1] for act in acts}) == 1 and acts[0][0] < 3000:
        return acts[0][1], acts[0][2], acts[0][0]
    return "", "", None


def _assess_occurrence(source: Document, fact: dict[str, Any], kind: str, items: list[str],
                       occurrence: tuple[int, int, set[str]]) -> dict[str, Any]:
    decision = fact["decisione"]
    position = occurrence[0]
    index = source.segment_at(position)
    segment = source.segments[index]
    folded = source.folded
    found, missing, wrong = [], [], []

    # Numeri dello stesso gruppo citati insieme ("emendamenti 1.12 e 1.13").
    nearby = folded[max(segment[0], position - 150) : min(segment[1] + 200, position + 300)]
    present = [item for item in items if re.search(_item_pattern(item), nearby)]
    label = f"{kind} {', '.join(item.upper() if item.startswith('g') else item for item in present or items)}".strip()
    found.append(f"oggetto: {label}")
    missing += [f"oggetto: {kind} {item}" for item in items if item not in present]

    formula, formula_end, outcome = None, segment[1], ""
    if decision in {"voto", "accoglimento", "verbale", "gia_approvato"}:
        end = _span_end(source, position, kind, items)
        pattern = VOTE_RECORD_FORMULA if decision == "voto" and source.record else FORMULAS[decision]
        limit = end if kind == "disegno di legge" else max(end, segment[1])
        formula = pattern.search(folded, position, limit)
        if formula is None:  # "il Senato ha bocciato l'emendamento 2.1": l'esito precede il numero
            formula = pattern.search(folded, segment[0], position)
    else:
        last = source.segments[min(index + 1, len(source.segments) - 1)]
        for low, high in (segment, (segment[0], last[1])):
            matches = list(FORMULAS[decision].finditer(folded, low, high))
            if matches:
                preceding = [m for m in matches if m.start() <= position]
                formula = preceding[-1] if preceding else matches[0]
                break
    start = segment[0]
    if formula:
        outcome = _outcome_of(decision, formula)
        formula_segment = source.segments[source.segment_at(formula.start())]
        start = min(segment[0], formula_segment[0])
        formula_end = max(segment[1], formula_segment[1], formula.end())
        found.append(f"tipo: {KIND_NAMES[decision]} («{source.text[formula.start():formula.end()]}»)")
    else:
        others = [KIND_NAMES[name] for name, pattern in FORMULAS.items()
                  if name != decision and name in {"voto", "parere", "ammissibilita"}
                  and pattern.search(folded, segment[0], segment[1])]
        missing.append(f"tipo: {KIND_NAMES[decision]}" + (f" (la frase registra: {', '.join(others)})" if others else ""))

    if decision == "parere" and fact.get("commissione"):
        committees = set(re.findall(r"\b(\d{1,2})\s?(?:a|ª|°|\^)\s?(?:e \d+\w? )?commissione", folded[start:formula_end]))
        if fact["commissione"] in committees:
            found.append(f"Commissione: {fact['commissione']}a")
        elif committees:
            wrong.append(f"Commissione: {', '.join(sorted(committees))}a invece della {fact['commissione']}a")
        else:
            missing.append(f"Commissione: {fact['commissione']}a")

    acts = [str(act) for act in fact.get("atti") or []]
    act_state, act_context = "non_richiesto" if kind == "processo verbale" else "mancante", ""
    if acts and kind != "processo verbale":
        number, chamber, where = _governing_act(source, position, (start, formula_end))
        chamber = chamber or ("camera" if source.chamber() == "camera" else "")
        if where is not None:
            low, high = max(0, where - 60), min(len(source.text), where + 160)
            raw_start, raw_end = source.raw_span(low, high)
            pages = source.pages_of(low, high)
            act_context = (f"atto citato nel documento: «{clean(source.raw[raw_start:raw_end])}» "
                           f"({'pagina ' + str(pages[0]) + '; ' if pages else ''}caratteri {raw_start}-{raw_end})")
        legislature = source.legislature()
        if chamber == "camera" and decision != "gia_approvato":
            act_state = "incompatibile"
            twin = next((l for l in chamber_links(source) if l[0] in acts and (not number or l[1] == number)), None)
            if twin:
                wrong.append(f"ramo: è il voto della Camera sullo stesso atto (C. {twin[1]} - S. {twin[0]}), "
                             "non il voto del Senato")
            else:
                wrong.append(f"atto: il documento riguarda la Camera{' (atto ' + number + ')' if number else ''}, "
                             f"non il DDL Senato {', '.join(acts)}")
        elif legislature and fact.get("legislatura") and legislature != fact["legislatura"]:
            act_state = "incompatibile"
            wrong.append(f"legislatura: {legislature}a invece della {fact['legislatura']}a")
        elif number in acts:
            act_state = "trovato"
            found.append(f"atto: DDL {number}")
        elif number:
            act_state = "incompatibile"
            wrong.append(f"atto: la menzione è nel DDL {number}, non nel DDL {', '.join(acts)}")
        elif fact.get("decreto") and re.search(
            rf"decreto-legge[^.;\n]{{0,80}}\bn\.\s*{fact['decreto']}\b", folded[max(0, position - 6000) : formula_end]
        ):
            act_state = "trovato"
            found.append(f"atto: conversione del decreto-legge n. {fact['decreto']}")
        else:
            missing.append(f"atto: DDL {', '.join(acts)} non identificato accanto alla menzione")
    elif kind != "processo verbale":
        missing.append("atto: il claim non lo identifica")

    if decision == "verbale":
        head = folded[:3000] + " " + folded[max(0, position - 600) : formula_end]
        numbers = set(re.findall(r"\bseduta\s+n\.\s*(\d+)|\b(\d+)\s?(?:a|ª)\s+seduta", head))
        numbers = {a or b for a, b in numbers}
        dated = fact.get("data_seduta") and fold(fact["data_seduta"]) in head
        if fact.get("seduta") and (fact["seduta"] in numbers or dated):
            found.append(f"seduta: {fact['seduta'] if fact['seduta'] in numbers else fact['data_seduta']}")
        elif numbers and fact.get("seduta"):
            wrong.append(f"seduta: {', '.join(sorted(numbers))} invece della {fact['seduta']}")
        else:
            missing.append("seduta: numero o data non presenti")

    comparison, undocumented = "", ""
    if decision == "accoglimento" and formula:
        # Si confronta ciò che dice la frase su questo oggetto: accolto, come raccomandazione, non posto ai voti.
        low, high = min(segment[0], source.segments[source.segment_at(formula.start())][0]), max(formula_end, formula.end())
        claimed = decisioni.agenda_flags(fact.get("esito", ""))
        seen = decisioni.agenda_flags(source.text[low:high])
        recorded = decisioni.describe_agenda(seen)
        if claimed["accolto"] and not seen["accolto"]:
            undocumented = f"l'accoglimento non è registrato (il testo dice: {recorded or 'nulla'})"
        elif claimed["non_posto"] and not claimed["accolto"] and not seen["non_posto"]:
            undocumented = f"non registra che l'oggetto non è stato posto ai voti (il testo dice: {recorded})"
        else:
            if claimed["raccomandazione"] and not seen["raccomandazione"]:
                missing.append("qualificazione: «come raccomandazione» non presente")
            if claimed["non_posto"] and not seen["non_posto"]:
                missing.append("«non posto ai voti» non presente")
            if seen["raccomandazione"] and not claimed["raccomandazione"]:
                missing.append("qualificazione diversa: il documento dice «come raccomandazione», il claim no")
            comparison = f"esito nel documento: «{recorded}»; nel claim: «{fact.get('esito', '')}»"
    elif formula:
        if _opposite(decision, fact.get("esito", ""), outcome):
            comparison = f"esito opposto: nel documento «{outcome}», nel claim «{fact['esito']}»"
        elif fact.get("esito"):
            comparison = f"esito concorde: «{outcome}»"
    if undocumented:
        missing.append(undocumented)
    rank = 0 if wrong else 1 if not formula or undocumented else 3 if not missing else 2
    return {
        "rank": rank, "length": formula_end - start, "start": start, "end": formula_end, "focus": segment,
        "found": found, "missing": missing, "wrong": wrong, "comparison": comparison,
        "formula": bool(formula), "act_state": act_state, "act_context": act_context, "present": present,
        "outcome": outcome, "table": bool(formula) and formula.group(0) in {"resp.", "appr."},
        "undocumented": undocumented,
        "act_here": any(segment[0] <= act[0] < segment[1] and act[1] in acts for act in source.acts()),
    }


SESSION_BOUND = {"voto", "accoglimento", "verbale", "ammissibilita"}  # avvengono in una sola seduta d'Aula


# --- Lo stesso atto ha numeri diversi nei due rami -------------------------------------------------

ITER_PAIR = re.compile(r"\b(?P<first>[sc])\.\s?(?P<one>\d{2,4})\b(?P<between>(?:(?!\b[sc]\.\s?\d).){0,170}?)"
                       r"\b(?P<second>[sc])\.\s?(?P<two>\d{2,4})\b", re.S)


def chamber_links(source: "Document") -> list[tuple[str, str, int, int]]:
    """(numero Senato, numero Camera, inizio, fine) dei collegamenti che il documento scrive esplicitamente:
    una riga d'iter che passa da un ramo all'altro, la scheda di un atto che indica il numero nell'altro ramo,
    oppure "A.C. x (A.S. y)". La somiglianza del titolo non collega nulla.
    """
    if source._links is not None:
        return source._links
    text, links = source.folded, []

    def add(first: str, one: str, two: str, start: int, end: int) -> None:
        senate, camera = (one, two) if first == "s" else (two, one)
        links.append((senate, camera, start, end))

    for match in ITER_PAIR.finditer(text):
        between = match.group("between")
        # Tra le due sigle ci devono essere passaggi dell'iter, non l'inizio di un'altra legge.
        explicit = re.search(r"approvat|trasmess|assegnat|in corso|modificat", between) and not re.search(
            r"\blegge\b|decreto", between)
        adjacent = re.fullmatch(r"\s*\(\s*", between)
        if match.group("first") != match.group("second") and (explicit or adjacent):
            add(match.group("first"), match.group("one"), match.group("two"), match.start(), match.end())
    own = re.search(r"[?&]iddocumento=(\d{2,4})", source.url.lower())
    if own and source.chamber() == "camera" and re.search(rf"\bc\.\s?{own.group(1)}\b", text):
        for match in re.finditer(r"\blettura senato\b\s*disegno di legge:\s*(\d{2,4})\b", text):
            links.append((match.group(1), own.group(1), match.start(), match.end()))
    source._links = links
    return links


def claimed_act(fact: dict[str, Any]) -> dict[str, Any]:
    """Gli estremi dell'atto del claim: numero al Senato, decreto convertito e anno, altri citati."""
    identifiers = {key: list(values) for key, values in (fact.get("identificativi") or {}).items()}
    acts = [str(act) for act in fact.get("atti") or []]
    if acts:
        identifiers.setdefault("senato", []).extend(acts)
    if fact.get("decreto"):
        identifiers.setdefault("decreto", []).append(str(fact["decreto"]))
    return {**identifiers, "decreto_anno": str(fact.get("decreto_anno") or "")}


def match_mention(source: "Document", claimed: dict[str, Any], mention: tuple[int, str, str]) -> tuple[bool | None, str]:
    """(True stesso atto, False altro atto, None non confrontabile; come è stato identificato)."""
    position, kind, number = mention
    if kind == "camera":
        senate = set(claimed.get("senato", [])) | set(claimed.get("ddl", []))
        linked = [link for link in chamber_links(source) if link[1] == number]
        if linked and senate:
            if any(link[0] in senate for link in linked):
                return True, f"C. {number} collegato a S. {next(l[0] for l in linked if l[0] in senate)} dal documento"
            return False, f"C. {number}, che il documento collega a S. {linked[0][0]}"
    if kind == "decreto" and number in claimed.get("decreto", []) and claimed.get("decreto_anno"):
        around = source.folded[position : position + 40]
        year = re.match(r"\d+\s*(?:del|/|-)\s*((?:19|20)\d\d)", around) or re.search(
            r"\b((?:19|20)\d\d),?\s*(?:n\.\s*)?$", source.folded[max(0, position - 30) : position])
        if year and year.group(1) != claimed["decreto_anno"]:
            return False, f"decreto-legge n. {number} del {year.group(1)}"
    same = _same_act(claimed, kind, number)
    label = f"{ACT_LABELS[kind]} {number}"
    if same and kind == "decreto" and claimed.get("decreto_anno"):
        label += f" del {claimed['decreto_anno']}"
    return same, label


# --- Approvazione di un intero atto, anche con parole diverse da quelle del resoconto --------------

APPROVAL_WORD = re.compile(r"\b(?:approvat[oaie]|approva|approvazione|respint[oaie]|respinge)\b")
OTHER_OBJECT = re.compile(r"\b(?:emendament|ordin[ei] del giorno|parere|mozion|processo verbale|risoluzion|pregiudizial)\w*"
                          r"[^.;:]{0,80}$")
BRANCH = r"(camera|senato)"
# "dovrà essere approvato", "in attesa dell'approvazione": non è un voto avvenuto.
NOT_YET = re.compile(
    r"\b(?:deve|devono|dovra|dovranno|dovrebbe|potra|potrebbe|sara|saranno|verra|verranno|vada|"
    r"in attesa d\w+|prima d\w+|affinche|qualora|se)\b[^.;,]{0,30}$|\b(?:da|per essere)\s+$"
)


def approval_branch(source: "Document", match: re.Match, previous_end: int) -> str:
    """Quale ramo ha approvato, secondo le parole intorno al verbo ('' se non si capisce)."""
    text = source.folded
    after = re.match(rf"(?:\s+(?:in (?:prima|seconda|terza) lettura|definitivamente|in via definitiva|in assemblea))*"
                     rf",?\s+dal(?:la|l')?\s*{BRANCH}\b", text[match.end() : match.end() + 90])
    if after:
        return after.group(1)
    before = re.split(r"(?<=[.;]) ", text[max(previous_end, match.start() - 170) : match.start()])[-1]
    row = re.search(r"\b([sc])\.\s?\d{2,4}\b[^:]{0,45}:\s*$", before)  # "S.123 4 marzo 2030: approvato"
    if row:
        return "senato" if row.group(1) == "s" else "camera"
    if re.search(r"(?:\bha|\bl'ha|\blo ha|\bla ha|\bil senato|\bla camera(?: dei deputati)?)\s*(?:non |poi |quindi |definitivamente |in via definitiva )*$", before):
        mentioned = re.findall(rf"\b{BRANCH}\b", before)
        if mentioned:
            return mentioned[-1]
    if source.chamber() == "camera":
        # Iter di una scheda della Camera: "Discussione in Assemblea (… conclusa il …. Approvato)".
        recent = text[max(0, match.start() - 320) : match.start()]
        heading = list(re.finditer(r"(?:iter|discussione|esame) in assemblea", recent))
        if heading and "senato" not in recent[heading[-1].end() :]:
            return "camera"
    return ""


DATE = rf"\b(\d{{1,2}})\s+({'|'.join(MONTHS)})\s+(\d{{4}})\b"


def approval_date(source: "Document", match: re.Match, segment: tuple[int, int], previous_end: int) -> str:
    """La data di quell'approvazione: dopo il verbo prima di un altro evento, oppure subito prima (iter)."""
    tail = source.folded[match.end() : segment[1]]
    others = [m.start() for pattern in EVENTS.values() for m in re.finditer(pattern, tail)]
    tail = tail[: min(others, default=len(tail))]
    row = re.search(r"\b[sc]\.\s?\d{2,4}\b", tail)
    found = re.search(DATE, tail[: row.start()] if row else tail)
    if not found:
        before = source.folded[max(previous_end, match.start() - 90) : match.start()]
        earlier = list(re.finditer(DATE, before))
        found = earlier[-1] if earlier and re.search(r"[:.)]\s*$", before) else None
    return f"{int(found.group(1))} {found.group(2)} {found.group(3)}" if found else ""


def _assess_bill_approval(source: "Document", fact: dict[str, Any]) -> dict[str, Any]:
    wanted_branch = fact.get("ramo") or "senato"
    claimed = claimed_act(fact)
    mentions = act_identifiers(source.folded)
    named = [m for m in mentions if match_mention(source, claimed, m)[0]]
    wanted_date = fold(fact.get("data_seduta") or "") if fact["decisione"] == "voto" else ""
    wanted_outcome = "negativo" if fact.get("esito") == "negativo" else "positivo"
    options, previous_end = [], 0
    for match in APPROVAL_WORD.finditer(source.folded):
        since, previous_end = previous_end, match.end()
        before = source.folded[max(0, match.start() - 90) : match.start()]
        if OTHER_OBJECT.search(before) or re.search(r"\bsenza\s*$", before) or NOT_YET.search(before):
            continue
        index = source.segment_at(match.start())
        segment = source.segments[index]
        state, mention = _event_act(source, claimed, segment, mentions,
                                    lambda m: match_mention(source, claimed, m)[0])
        how = match_mention(source, claimed, mention)[1] if mention else ""
        branch = approval_branch(source, match, since)
        day = approval_date(source, match, segment, since)
        outcome = "negativo" if re.search(r"\bnon (?:e |ha |viene )?$", before) or match.group(0).startswith(("respint", "respinge")) else "positivo"
        found, missing, wrong = [], [], []
        if state == "trovato":
            found.append(f"atto: {how}")
        elif state == "incompatibile":
            wrong.append(f"atto: l'evento riguarda {how}")
        else:
            missing.append("atto: non identificato accanto all'approvazione")
        found.append(f"evento: approvazione («{source.text[match.start():match.end()]}»)")
        if branch == wanted_branch:
            found.append(f"ramo: {branch}")
        elif branch:
            wrong.append(f"ramo: approvazione del ramo {branch}, il claim riguarda il ramo {wanted_branch}")
        else:
            missing.append("ramo: il testo non dice quale Camera ha approvato")
        if day:
            if wanted_date and day != wanted_date:
                wrong.append(f"data: {day}, il voto del claim è del {wanted_date}")
            else:
                found.append(f"data: {day}")
        elif wanted_date:
            missing.append(f"data: non indicata (voto del claim: {wanted_date})")
        # Senza sapere quale ramo ha approvato il brano non documenta nulla: stesso atto, due voti diversi.
        rank = 0 if wrong else 1 if state != "trovato" or branch != wanted_branch else 3 if not missing else 2
        options.append({"rank": rank, "index": index, "segment": segment, "match": match.start(), "found": found,
                        "missing": missing, "wrong": wrong, "branch": branch, "day": day, "outcome": outcome,
                        "mention": mention, "state": state,
                        "definitive": bool(re.search(r"definitiv", source.folded[max(0, match.start() - 40) : match.end() + 40]))})
    legislature = source.legislature()
    if legislature and fact.get("legislatura") and legislature != fact["legislatura"]:
        reason = f"legislatura: {legislature}a invece della {fact['legislatura']}a"
        return _result(tipo_verifica="decisione", categoria="incompatibile", motivo=reason, elementi_incompatibili=[reason])

    def passage_of(option: dict[str, Any]) -> dict[str, Any]:
        start, end = _window(source, option["index"], 700)
        # Una sigla subito prima ("C.456 / 4 marzo: approvato") fa parte della prova: resta nel brano.
        if option["mention"] and 0 < start - option["mention"][0] <= 200:
            start = max(0, source.text.rfind(" ", 0, max(0, option["mention"][0] - 4)) + 1)
        values = _located(source, start, end, _event_focus(source, option), MAX_PASSAGE)
        contexts = []
        if option["mention"] and not start <= option["mention"][0] < end:
            contexts.append(_context_of(source, option["mention"][0]))
        if option["mention"] and option["mention"][1] == "camera":
            senate = set(claimed.get("senato", []))
            for link in chamber_links(source):
                if link[1] == option["mention"][2] and link[0] in senate:
                    raw = source.raw_span(max(0, link[2] - 60), min(len(source.text), link[3] + 60))
                    contexts.append(f"collegamento C. {link[1]} - S. {link[0]}: «{clean(source.raw[raw[0]:raw[1]])}»")
                    break
        values["contesto_documento"] = " | ".join(contexts)
        return values

    accepted = [option for option in options if option["rank"] >= 2]
    if not accepted:
        same_act = [o for o in options if o["state"] == "trovato"]
        if same_act:
            other = "; ".join(dict.fromkeys(
                f"approvazione del ramo {o['branch'] or 'non indicato'}" + (f" ({o['day']})" if o["day"] else "")
                for o in same_act))
            best = max(same_act, key=lambda o: (o["branch"] != "", -o["match"]))
            return _result(**passage_of(best), tipo_verifica="decisione", categoria="non_documenta_decisione",
                           motivo=f"stesso atto, ma documenta {other}; non l'approvazione del ramo {wanted_branch}"
                                  + (f" del {wanted_date}" if wanted_date else ""),
                           elementi_trovati=best["found"], elementi_mancanti=[f"approvazione del ramo {wanted_branch}"],
                           elementi_incompatibili=best["wrong"])
        if named:
            segment = source.segments[source.segment_at(named[0][0])]
            return _result(**_located(source, *segment, segment, MAX_PASSAGE), tipo_verifica="decisione",
                           categoria="non_documenta_decisione", motivo="cita l'atto, ma non ne registra l'approvazione",
                           elementi_mancanti=[f"approvazione del ramo {wanted_branch}"])
        if any(o["state"] == "incompatibile" for o in options):
            best = next(o for o in options if o["state"] == "incompatibile")
            return _result(**passage_of(best), tipo_verifica="decisione", categoria="incompatibile",
                           motivo="; ".join(best["wrong"]), elementi_incompatibili=best["wrong"])
        return _result(tipo_verifica="decisione", motivo="il testo non registra l'approvazione dell'atto cercato",
                       elementi_mancanti=["atto", "approvazione"])
    best = max(accepted, key=lambda o: (o["rank"], bool(o["day"]), o["definitive"], -(o["segment"][1] - o["segment"][0]), -o["match"]))
    found = best["found"] + (["il testo la qualifica come definitiva"] if best["definitive"] else [])
    comparison = (f"esito opposto: nel documento «{best['outcome']}»" if best["outcome"] != wanted_outcome
                  else f"esito concorde: «{best['outcome']}»")
    complete = best["rank"] == 3
    values = passage_of(best)
    values.update(
        accettato=True, categoria="raccolto", tipo_verifica="decisione", copertura="completa" if complete else "parziale",
        elementi_trovati=found, elementi_mancanti=best["missing"], confronto=comparison,
        punteggio=round(len(found) / max(1, len(found) + len(best["missing"])), 4),
        parte_coperta="; ".join(found), parte_non_coperta="; ".join(best["missing"]),
        motivo=f"il brano registra l'approvazione dell'atto nel ramo {wanted_branch}"
               + ("" if complete else "; non dimostrato: " + "; ".join(best["missing"])) + f"; {comparison}",
    )
    return _result(**values)


def assembly_sitting(source: Document) -> str:
    """Numero della seduta d'Aula di cui il documento è il resoconto ('' se non lo dichiara in modo univoco)."""
    found = set(re.findall(r"\baula\s*-\s*resoconto \w+ della seduta n\.\s*0*(\d+)", source.folded))
    if not found:
        head = source.folded[:4000]
        if re.search(r"assemblea|seduta pubblica", head):
            found = set(re.findall(r"\b(\d{1,4})\s?(?:a|\u00aa)\s+seduta", head))
    return found.pop() if len(found) == 1 else ""


def _assess_decision(source: Document, fact: dict[str, Any]) -> dict[str, Any]:
    kind, items = _object_spec(fact.get("oggetto", ""))
    if fact["decisione"] == "gia_approvato" and not kind:
        kind = "disegno di legge"
    sitting = assembly_sitting(source)
    if fact["decisione"] in SESSION_BOUND and fact.get("seduta") and sitting and sitting != fact["seduta"]:
        reason = f"resoconto di un'altra seduta d'Aula: n. {sitting} invece della n. {fact['seduta']}"
        return _result(categoria="incompatibile", motivo=reason, tipo_verifica="decisione",
                       elementi_incompatibili=[f"seduta: {sitting}"])
    whole_bill = fact["decisione"] == "gia_approvato" or (fact["decisione"] == "voto" and kind == "disegno di legge")
    if whole_bill and not source.record:
        return _assess_bill_approval(source, fact)
    occurrences = _occurrences(source, kind, items, fact.get("oggetto", ""))
    name = fact.get("oggetto") or kind or "oggetto della decisione"
    if not occurrences:
        return _result(motivo=f"l'oggetto «{name}» non compare nel testo", tipo_verifica="decisione",
                       elementi_mancanti=[f"oggetto: {name}"])
    options = [_assess_occurrence(source, fact, kind, items, entry) for entry in occurrences[:400]]
    # Per oggetti senza numero conta anche l'atto: si preferisce la menzione governata dall'atto giusto.
    # A parità vale il testo della seduta rispetto alle tabelle di voto, poi il brano più breve.
    best = max(options, key=lambda o: (o["rank"], o["act_state"] == "trovato", o["formula"], len(o["present"]),
                                       not o["table"], o["act_here"], -o["length"], -o["start"]))
    recorded = {o["outcome"] for o in options if o["rank"] == best["rank"] >= 2}
    if fact["decisione"] in {"voto", "parere"} and len(recorded) > 1:
        best["missing"] = [*best["missing"], "esito univoco: per lo stesso oggetto il documento riporta "
                           + " e ".join(sorted(recorded))]
        best["rank"] = 2
    values = _located(source, best["start"], best["end"], best["focus"], MAX_DECISION_PASSAGE)
    values.update(
        tipo_verifica="decisione", elementi_trovati=best["found"], elementi_mancanti=best["missing"],
        elementi_incompatibili=best["wrong"], confronto=best["comparison"], contesto_documento=best["act_context"],
        punteggio=round(len(best["found"]) / max(1, len(best["found"]) + len(best["missing"]) + len(best["wrong"])), 4),
    )
    # Il brano deve contenere sia l'oggetto sia la formula: altrimenti il motivo non sarebbe verificabile.
    if best["formula"] and best["end"] - best["start"] > MAX_DECISION_PASSAGE:
        return _result(**{**values, "categoria": "non_documenta_decisione",
                          "motivo": "oggetto e formula sono troppo distanti per attribuire la decisione"})
    if best["wrong"]:
        return _result(**{**values, "categoria": "incompatibile", "motivo": "; ".join(best["wrong"])})
    if best["undocumented"]:
        return _result(**{**values, "categoria": "non_documenta_decisione", "motivo": best["undocumented"]})
    if not best["formula"]:
        return _result(**{**values, "categoria": "non_documenta_decisione",
                          "motivo": f"«{name}» compare, ma il testo non ne registra: " + "; ".join(
                              part for part in best["missing"] if part.startswith("tipo:"))})
    covered = "; ".join(best["found"])
    complete = not best["missing"]
    values.update(
        accettato=True, categoria="raccolto", copertura="completa" if complete else "parziale",
        parte_coperta=covered, parte_non_coperta="; ".join(best["missing"]),
        motivo=f"il brano registra {KIND_NAMES[fact['decisione']]} sull'oggetto cercato"
               + ("" if complete else "; non dimostrato: " + "; ".join(best["missing"]))
               + (f"; {best['comparison']}" if best["comparison"] else ""),
    )
    return _result(**values)


# --- Statistiche e affermazioni -------------------------------------------------------------------

def _profile(fact: dict[str, Any]) -> dict[str, Any]:
    core = str(fact.get("nucleo") or "")
    context = " ".join(fact.get("contesto") or [])
    core_terms = content_terms(core)
    # Nomi di territori: si controllano come territorio, non come indicatore.
    for level in TERRITORIES.values():
        for pattern in level.values():
            for match in re.finditer(rf"\b(?:{pattern})\b", fold(core)):
                core_terms.pop(stem(match.group(0)), None)
    names = proper_names(core)
    for key in list(names):
        # Un nome proprio non si riduce alla radice: "Marco" non deve coincidere con "Marche".
        if core_terms.pop(stem(key[1:]), None) is not None:
            core_terms[key] = names[key]
    context_terms = {key: word for key, word in content_terms(context).items() if key not in core_terms}
    years, months = periods(core)
    if not years and fact.get("serve_contesto"):
        years = periods(context)[0]
    years -= {str(act) for act in fact.get("atti") or []}
    figures = quantities(core)
    context_figures = quantities(context) if fact.get("serve_contesto") and not figures else []
    return {
        "core": core, "terms": core_terms, "context": context_terms, "years": years, "months": months,
        "figures": figures, "context_figures": context_figures, "territories": territories(core),
        "names": names, "relative": RELATIVE_PERIOD.search(fold(core)),
    }


# Parole che richiamano un atto senza dire quale.
ACT_WORDS = {stem(word) for word in "provvedimento provvedimenti decreto decreti disegno legge testo delega riforma norma".split()}


def _required(count: int) -> int:
    return count if count < 2 else min(max(2, math.ceil(count * 0.35)), 5)


def _window(source: Document, index: int, max_chars: int) -> tuple[int, int]:
    """La frase scelta più le vicine che ci stanno intere: una frase lunga prima non la taglia mai."""
    start, end = source.segments[index]
    for neighbour in (index - 1, index + 1):
        if 0 <= neighbour < len(source.segments):
            low, high = source.segments[neighbour]
            if max(end, high) - min(start, low) <= max_chars:
                start, end = min(start, low), max(end, high)
    return start, end


def _focus_inside(source: Document, index: int, profile: dict[str, Any], max_chars: int) -> tuple[int, int]:
    """Per una "frase" più lunga del brano (elenchi senza punti) si tiene la parte più densa di termini."""
    start, end = source.segments[index]
    if end - start <= max_chars:
        return start, end
    wanted = set(profile["terms"]) | set(profile["context"])
    marks = [m.start() for m in re.finditer(r"[a-z]+", source.folded[start:end])
             if stem(m.group(0)) in wanted or "=" + m.group(0) in wanted]
    best = max(marks or [0], key=lambda mark: sum(mark <= other < mark + max_chars - 200 for other in marks))
    low = max(start, start + best - 150)
    return low, min(end, low + max_chars)


def _check_window(
    source: Document, profile: dict[str, Any], fact: dict[str, Any], index: int, span: tuple[int, int] | None = None,
    bounds: tuple[int, int] | None = None, focus_at: tuple[int, int] | None = None,
) -> dict[str, Any]:
    focus = _focus_inside(source, index, profile, MAX_PASSAGE)
    start, end = focus if focus != source.segments[index] else _window(source, index, MAX_PASSAGE)
    if span:  # il brano deve contenere tutto il collegamento, non solo la frase scelta
        low, high = source.segments[span[0]][0], source.segments[span[1]][1]
        if max(end, high) - min(start, low) <= MAX_PASSAGE:
            start, end = min(start, low), max(end, high)
        elif high - low <= MAX_PASSAGE:
            start, end = low, high
    if bounds:  # il brano è esattamente questo intervallo (passaggio su un emendamento)
        (start, end), focus = bounds, focus_at or bounds
    located = _located(source, start, end, focus, MAX_PASSAGE)
    passage, sentence = located["brano"], located["frase_pertinente"]
    words = word_keys(passage)
    sentence_words = word_keys(sentence)
    found, missing, wrong, notes = [], [], [], []

    terms, context = profile["terms"], profile["context"]
    hit = [word for key, word in terms.items() if key in words]
    context_hit = [word for key, word in context.items() if key in words]

    # Cifre e unità. Il confronto parte dalla frase pertinente; il resto del brano è contorno.
    statistic = bool(profile["figures"])
    window_figures = quantities(passage)
    sentence_figures = quantities(sentence)
    values_found, sentence_value = False, 0.0
    matched_units = {
        figure["unit"] for figure in profile["figures"]
        if any(same_unit(figure["unit"], other["unit"]) and not other["partenza"]
               and math.isclose(other["value"], figure["value"]) for other in window_figures)
    }
    for figure in profile["figures"] + profile["context_figures"]:
        comparable = [other for other in window_figures if same_unit(figure["unit"], other["unit"])]
        near = [other for other in sentence_figures if same_unit(figure["unit"], other["unit"])]
        equal = [other for other in comparable if math.isclose(other["value"], figure["value"])]
        current = [other for other in equal if not other["partenza"]]
        in_sentence_too = any(math.isclose(o["value"], figure["value"]) and not o["partenza"] for o in near)
        sentence_value += 1.5 if in_sentence_too else 0.5 if near else 0.0
        if current:
            found.append(f"valore e unità: {figure['text']}" + ("" if in_sentence_too else " (in una frase vicina)"))
            values_found = True
        if figure not in profile["figures"] or current:
            continue
        others = [other["text"] for other in (near or comparable) if not other["partenza"]
                  and not math.isclose(other["value"], figure["value"])]
        if others and figure["unit"] not in matched_units:
            notes.append(f"valore non coincidente: nel claim {figure['text']}; nella frase compaiono "
                         + ", ".join(dict.fromkeys(others[:4])) + " (verificare che sia lo stesso indicatore)")
        else:
            missing.append(f"valore con la stessa unità: {figure['text']}")
        if equal:
            missing.append(f"valore {figure['text']}: nel brano compare solo come valore di partenza")

    # Periodo.
    years, months = periods(passage)
    sentence_years, sentence_months = periods(sentence)
    if profile["years"]:
        if profile["years"] & years:
            found.append("periodo: " + ", ".join(sorted(profile["years"] & years)))
            missing += [f"periodo: {year}" for year in sorted(profile["years"] - years)]
        elif sentence_years:
            wrong.append(f"periodo: la frase riguarda {', '.join(sorted(sentence_years))}, "
                         f"il claim {', '.join(sorted(profile['years']))}")
        else:
            missing.append(f"periodo: {', '.join(sorted(profile['years']))}")
    if profile["months"]:
        if profile["months"] & months:
            found.append("mese: " + ", ".join(sorted(profile["months"] & months)))
        elif sentence_months:
            wrong.append(f"mese: la frase riguarda {', '.join(sorted(sentence_months))}, "
                         f"il claim {', '.join(sorted(profile['months']))}")
        else:
            missing.append(f"mese: {', '.join(sorted(profile['months']))}")
    if profile["relative"]:
        missing.append(f"periodo relativo «{profile['relative'].group(0)}»: non verificabile automaticamente")
    elif statistic and not profile["years"] and not profile["months"]:
        missing.append("periodo: il claim non lo indica, va controllato quello della fonte")

    # Territorio.
    passage_places, sentence_places = territories(passage), territories(sentence)
    for level, wanted in profile["territories"].items():
        if not wanted:
            continue
        if wanted & passage_places[level]:
            found.append("territorio: " + ", ".join(sorted(wanted & passage_places[level])))
        elif sentence_places[level]:
            wrong.append(f"territorio: la frase riguarda {', '.join(sorted(sentence_places[level]))}, "
                         f"il claim {', '.join(sorted(wanted))}")
        else:
            missing.append(f"territorio: {', '.join(sorted(wanted))}")

    # Nomi propri e atto richiamato.
    names_hit = [word for key, word in profile["names"].items() if key in words]
    if profile["names"]:
        if names_hit:
            found.append("nomi: " + ", ".join(names_hit))
        absent = [word for key, word in profile["names"].items() if key not in words]
        if absent:
            missing.append("nomi: " + ", ".join(absent))
    if fact.get("richiama_atto"):
        references = [rf"\b(?:disegno di legge|ddl|a\.s\.)\s*n?\.?\s*\(?{act}\b|\({act}\)" for act in fact.get("atti") or []]
        if fact.get("decreto"):
            references.append(rf"decreto-legge[^.;\n]{{0,80}}\bn\.\s*{fact['decreto']}\b")
        if references and any(re.search(pattern, source.folded) for pattern in references):
            found.append("atto: citato nel documento")
        else:
            missing.append("atto richiamato dal claim: non identificato nel documento")

    if fact.get("riferimento") and not (context and len(context_hit) >= min(2, len(context))):
        missing.append(f"riferimento «{fact['riferimento']}»: ciò a cui rimanda non compare nel brano")

    organ_missing = False
    if fact.get("organo_esterno"):
        wanted = content_terms(fact["organo_esterno"])
        organ_missing = not set(wanted) <= words
        if organ_missing:
            missing.append(f"organo: il brano non nomina «{fact['organo_esterno']}»")
        else:
            found.append(f"organo: {fact['organo_esterno']}")

    need = _required(len(terms))
    in_sentence = len({k for k in terms if k in sentence_words} | {k for k in context if k in sentence_words})
    has_value = values_found or any(note.startswith("valore non coincidente") for note in notes)
    enough = bool(terms) and len(hit) >= need
    context_required = bool(fact.get("serve_contesto") and context and len(terms) < 3)
    if context_required:
        # La frase principale da sola non identifica il fatto: servono anche parole del contesto.
        context_needed = min(2, len(context))
        enough = len(context_hit) >= context_needed and (enough or has_value or len(hit) + len(context_hit) >= need + 1)
    minimum = min(2, len(terms) + len(context)) if not has_value else 1
    relevant = enough and in_sentence >= minimum
    shortfall = ""
    if hit:
        found.insert(0, "argomento: " + ", ".join(hit))
    if context_hit and context_required:
        found.append("contesto identificativo: " + ", ".join(context_hit[:8]))
    absent_terms = [word for key, word in terms.items() if key not in words]
    if absent_terms:
        notes.append("parole della frase principale assenti: " + ", ".join(absent_terms[:12]))

    covered, uncovered = [], []
    for clause in _clauses(profile["core"]):
        clause_terms = content_terms(clause)
        share = sum(key in words for key in clause_terms) / len(clause_terms) if clause_terms else None
        figures_ok = all(
            any(same_unit(f["unit"], o["unit"]) and math.isclose(f["value"], o["value"]) for o in window_figures)
            for f in quantities(clause)
        )
        ok = figures_ok and (share is None and bool(quantities(clause) or context_hit) or (share or 0) >= 0.6)
        if context_required and not terms:
            ok = ok and len(context_hit) >= min(2, len(context))
        (covered if ok else uncovered).append(clause)

    if relevant and statistic and not has_value:
        relevant, shortfall = False, "tema simile, ma il brano non riporta cifre confrontabili: "
    elif relevant and not statistic and terms:
        # Poche parole sparse non bastano: serve una parte del claim coperta, o quasi tutte le sue parole.
        substantial = any(len(content_terms(clause)) >= 2 for clause in covered)
        if not substantial and len(hit) < math.ceil(len(terms) * 0.6):
            relevant, shortfall = False, "parole in comune sparse, nessuna parte del claim è coperta: "

    unresolved = any(item.startswith(("riferimento «", "atto richiamato")) for item in missing)
    if relevant and unresolved and len(set(terms) - ACT_WORDS) < 3 and not has_value and len(context_hit) < 2:
        relevant, shortfall = False, "poche parole comuni e il riferimento del claim non è identificato: "

    if relevant and organ_missing:
        relevant, shortfall = False, f"non nomina l'organismo del parere («{fact['organo_esterno']}»): "

    weight = 0.5 if context_required else 0.0
    score = (len(hit) + weight * len(context_hit)) / max(1.0, len(terms) + weight * len(context))
    focus_score = sentence_value + sum(key in sentence_words for key in terms) + weight * sum(
        key in sentence_words for key in context
    )
    return {
        **located, "relevant": relevant, "found": found, "missing": missing, "wrong": wrong, "notes": notes,
        "covered": covered, "uncovered": uncovered, "score": min(score, 1.0), "hit": len(hit),
        "context_hit": len(context_hit), "need": need, "has_value": has_value, "values_found": values_found,
        "focus_score": focus_score, "context_required": context_required, "shortfall": shortfall,
    }


def _rank_segments(source: Document, profile: dict[str, Any]) -> list[int]:
    wanted = set(profile["terms"]) | set(profile["context"])
    frequency: Counter[str] = Counter(key for words in source.words for key in words & wanted)
    total = max(len(source.words), 1)
    weight = {key: math.log(1 + total / (1 + frequency[key])) * (1.0 if key in profile["terms"] else 0.5)
              for key in wanted}
    scale = max(weight.values(), default=1.0)
    figures = profile["figures"] + profile["context_figures"]
    scored = []
    for index, words in enumerate(source.words):
        own = sum(weight[key] for key in words & wanted)
        around: set[str] = set()
        for neighbour in (index - 1, index + 1):
            if 0 <= neighbour < len(source.words):
                around |= source.words[neighbour] & wanted
        bonus = 0.0
        if figures:
            start, end = source.segments[index]
            if re.search(r"\d|\b(?:due|tre|quattro|cinque|sei|sette|otto|nove|dieci) (?:mil)", source.folded[start:end]):
                for other in quantities(source.text[start:end]):
                    for figure in figures:
                        if same_unit(figure["unit"], other["unit"]):
                            exact = math.isclose(figure["value"], other["value"])
                            bonus = max(bonus, scale * (2.5 if exact else 0.5))
        if own or bonus:
            scored.append((own + 0.35 * sum(weight[key] for key in around - words) + bonus, index))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [index for _, index in scored[:40]]


# --- Affermazioni con un legame da dimostrare (soggetto, azione e oggetto) -----------------------

def _linked_result(source: Document, fact: dict[str, Any], profile: dict[str, Any], frame: dict[str, Any],
                   item: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    check = _check_window(source, profile, fact, item["indice"], (item["prima"], item["dopo"]))
    values = {key: check[key] for key in ("brano", "frase_pertinente", "pagine", "inizio", "fine", "riferimento")}
    return values, check


def _linked_parts(profile: dict[str, Any], frame: dict[str, Any], item: dict[str, Any],
                  check: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Che cosa il brano collegato copre e che cosa resta da verificare."""
    core, passage = profile["core"], check["brano"]
    covered, open_parts = [], []
    # Chi compie o propone l'azione non si decide qui: il collegamento riguarda il contenuto (vedi copertura).
    if frame["percorso"] == "riferimento":
        covered.append(f"misura: {frame['riferimento']['azione']} {frame['riferimento']['oggetto']}")
        rest = [clause for clause in _clauses(core) if not fatto_cercato.PRO_VERB.search(clause)
                and not fatto_cercato.PRIMACY.search(clause)]
        open_parts += [f"resto della frase: {clause}" for clause in rest if len(content_terms(clause)) >= 2]
        if frame["compiuta"] and not fatto_cercato.START_DETAIL.search(passage):
            open_parts.append("decorrenza: non indicata nel brano")
    elif frame["percorso"] == "soggetto":
        covered.append(f"contenuto: {frame['oggetto_testo']}")
    else:
        covered.append(f"{frame['grandezza']['testo']} e azione su: {frame['oggetto_testo']}")
        clauses = _clauses(core)
        open_parts += [clause for clause in clauses[1:]]
        open_parts.append("quantità precisa e periodo: il claim non li indica")
    if frame["percorso"] != "grandezza":
        shown = quantities(passage)
        for figure in profile["figures"]:
            equal = any(same_unit(figure["unit"], other["unit"]) and math.isclose(figure["value"], other["value"])
                        for other in shown)
            (covered if equal else open_parts).append(f"cifra: {figure['text']}")
    return covered, open_parts


def _assess_linked(source: Document, fact: dict[str, Any], profile: dict[str, Any],
                   frame: dict[str, Any], lines: list[str]) -> dict[str, Any] | None:
    """None: il percorso lessicale può decidere (nessun soggetto nominato da dimostrare)."""
    sentences = [source.text[start:end] for start, end in source.segments]
    items = fatto_cercato.link(sentences, frame, source.text)
    subject = frame["soggetto"]
    # Il Governo spesso non è nominato negli atti: solo un soggetto diverso lo esclude.
    lenient = bool(subject and subject["governo"])
    by_state = {state: [i for i in items if i["stato"] == state]
                for state in ("collegato", "debole", "incompatibile", "non_compiuto")}
    kind = "statistica" if profile["figures"] else "testuale"
    usable = by_state["collegato"] or (by_state["debole"] if lenient else [])
    if usable:
        scored = []
        for item in usable[:60]:
            values, check = _linked_result(source, fact, profile, frame, item)
            figures = sum(any(same_unit(f["unit"], o["unit"]) and math.isclose(f["value"], o["value"])
                              for o in quantities(check["brano"])) for f in profile["figures"])
            rank = (not check["wrong"], figures, len(fatto_cercato.details(check["frase_pertinente"])),
                    len(fatto_cercato.details(check["brano"])), check["focus_score"], -item["indice"])
            scored.append((rank, item, values, check))
        _, item, values, check = max(scored, key=lambda entry: entry[0])
        covered, open_parts = _linked_parts(profile, frame, item, check)
        # Il collegamento è dimostrato: non servono le parole della frase che rimanda altrove o i nomi sciolti.
        missing = [m for m in check["missing"] if m.startswith(("periodo", "mese", "territorio", "organo", "atto"))]
        found = [*lines, *item["note"], *fatto_cercato.details(check["brano"])]
        found += [m for m in check["found"] if m.startswith(("valore", "periodo", "mese", "territorio", "atto"))]
        values.update(
            tipo_verifica=kind, elementi_trovati=found, elementi_mancanti=missing + open_parts,
            elementi_incompatibili=check["wrong"], parte_coperta=" | ".join(covered),
            parte_non_coperta=" | ".join(open_parts), punteggio=round(check["score"], 4),
            confronto="; ".join(n for n in check["notes"] if n.startswith("valore non coincidente")),
        )
        if check["wrong"]:
            return _result(**{**values, "categoria": "incompatibile", "motivo": "; ".join(check["wrong"])})
        values.update(
            accettato=True, categoria="raccolto", copertura="parziale" if open_parts or missing else "completa",
            motivo="il brano collega " + " | ".join(covered)
                   + ("; da verificare: " + " | ".join(open_parts) if open_parts else ""),
        )
        return _result(**values)
    for state, category in (("incompatibile", "incompatibile"), ("non_compiuto", "non_pertinente")):
        if by_state[state]:
            options = [(_linked_result(source, fact, profile, frame, item), item) for item in by_state[state][:40]]
            (values, check), item = max(options, key=lambda option: (option[0][1]["focus_score"], -option[1]["indice"]))
            return _result(**values, tipo_verifica=kind, categoria=category, motivo=item["motivo"],
                           elementi_trovati=lines,
                           elementi_incompatibili=[item["motivo"]] if state == "incompatibile" else [])
    if frame["percorso"] == "grandezza" or (frame["percorso"] == "soggetto" and lenient):
        return None
    wanted = "soggetto, azione e oggetto" if subject else "azione e oggetto"
    values = {}
    if by_state["debole"]:
        values, _ = _linked_result(source, fact, profile, frame, by_state["debole"][0])
    return _result(**values, tipo_verifica=kind, elementi_trovati=lines, motivo=(
        f"nessun brano collega {wanted}" + (f" ({subject['nome']})" if subject else "")
        + f": {frame['oggetto_testo']}. Parole o cifre sparse nella pagina non bastano"))


def _apply_coverage(source: Document, fact: dict[str, Any], profile: dict[str, Any], frame: dict[str, Any],
                    result: dict[str, Any], linked: bool, reference: dict[str, Any] | None = None,
                    wanted: list[str] | None = None, item_block: str = "",
                    whole_sentence: bool = False) -> dict[str, Any]:
    """Separa che cosa il brano documenta da che cosa resta aperto. Non cambia brano, accettazione o categoria."""
    core, passage = profile["core"], result["brano"]
    if not result["accettato"]:
        # Un brano scartato non documenta nulla ai fini dell'evidenza.
        result.update(parte_coperta="", parte_non_coperta=" | ".join(_clauses(core)))
        return result
    sentences = [passage[start:end] for start, end in _segments(passage)]
    words = word_keys(passage)
    by_words = {"si": result["parte_coperta"].split(" | "), "no": result["parte_non_coperta"].split(" | ")}

    def says(text: str) -> bool:
        if text in by_words["si"] or text in by_words["no"]:
            return text in by_words["si"]
        terms = content_terms(text)
        figures = all(any(same_unit(f["unit"], o["unit"]) and math.isclose(f["value"], o["value"])
                          for o in quantities(passage)) for f in quantities(text))
        share = sum(key in words for key in terms) / len(terms) if terms else 0.0
        return figures and (share >= 0.6 or not terms and bool(quantities(text)))

    parts = [] if linked and frame["percorso"] == "grandezza" else copertura.assess(
        core, [str(s) for s in fact.get("contesto") or []], frame, passage, sentences, source.text,
        [] if linked else _clauses(core), says,
        lambda text, sentence: len(set(content_terms(text)) & word_keys(sentence)),
        lambda text: len(content_terms(text)),
        lambda text: [word for key, word in proper_names(text).items() if key not in words],
        reference=reference, wanted=wanted or [], item_block=item_block, whole_sentence=whole_sentence,
    )
    independent = any(part["documentata"] and part["tipo"] == "contenuto" for part in parts)
    covered, open_parts, proofs = [], [], []
    missing = list(result["elementi_mancanti"])
    if linked:
        covered = [part for part in result["parte_coperta"].split(" | ") if part]
        open_parts = [part for part in result["parte_non_coperta"].split(" | ") if part]
        proofs = [f"documentato — {part} ← «{result['frase_pertinente']}»" for part in covered]
        if frame["percorso"] == "grandezza" and frame["primato"]:
            open_parts.append(f"primato: «{frame['primato']}» [questo controllo non dimostra un primato]")
            missing.append(open_parts[-1])
    if linked and whole_sentence:  # anche il contenuto collegato riguarda un altro numero o un atto non stabilito
        open_parts += [f"{part} [{item_block}]" for part in covered]
        covered, proofs = [], []
    covered += [copertura.as_text(part) for part in parts if part["documentata"]]
    proofs += [copertura.justification(part) for part in parts if part["documentata"]]
    added = [copertura.as_text(part) for part in parts if not part["documentata"]]
    open_parts += added
    missing += [text for text, part in zip(added, [p for p in parts if not p["documentata"]])
                if (linked or part["tipo"] != "contenuto") and text not in missing]
    stated = ("documentato dal brano: " + " | ".join(covered)) if covered else \
        "nessuna parte del claim è documentata dal brano"
    if open_parts:
        stated += "; da verificare: " + " | ".join(open_parts)
    base = "" if linked else result["motivo"].split("; parti del claim non coperte:")[0] + "; "
    result.update(
        parte_coperta=" | ".join(covered), parte_non_coperta=" | ".join(open_parts), elementi_mancanti=missing,
        elementi_trovati=[*result["elementi_trovati"], *proofs], motivo=base + stated,
        copertura="parziale" if open_parts or missing else "completa",
    )
    if item_block:
        result["contenuto_documentato"] = independent
    return result


# --- Affermazioni su un emendamento o un ordine del giorno ---------------------------------------

def _item_sentences(source: Document) -> list[tuple[int, int]]:
    """Le frasi del documento, senza il taglio dopo «em.»."""
    merged: list[tuple[int, int]] = []
    for start, end in source.segments:
        if merged and re.search(r"\bem\.\s*$", source.text[merged[-1][0] : merged[-1][1]], re.I):
            merged[-1] = (merged[-1][0], end)
        else:
            merged.append((start, end))
    return merged


def _item_act(source: Document, fact: dict[str, Any], position: int, span: tuple[int, int]) -> tuple[str, int | None]:
    """("confermato" | "ignoto" | "diverso", posizione della citazione dell'atto che governa la menzione)."""
    acts = [str(act) for act in fact.get("atti") or []]
    legislature = source.legislature()
    if legislature and fact.get("legislatura") and legislature != fact["legislatura"]:
        return "diverso", None
    if not acts:  # senza l'atto del claim non si può dire che sia lo stesso
        return "ignoto", None
    number, chamber, where = _governing_act(source, position, span)
    chamber = chamber or ("camera" if source.chamber() == "camera" else "")
    if chamber == "camera":
        return "diverso", where
    if number in acts:
        return "confermato", where
    if number:
        return "diverso", where
    if fact.get("decreto") and re.search(
        rf"decreto-legge[^.;\n]{{0,80}}\bn\.\s*{fact['decreto']}\b", source.folded[max(0, position - 6000) : span[1]]
    ):
        return "confermato", where
    return "ignoto", where


def _item_checks(source: Document, fact: dict[str, Any], profile: dict[str, Any], wanted: list[str]) -> list[dict[str, Any]]:
    """Una verifica per ogni passaggio del documento che parla dei numeri cercati (e non di un altro atto)."""
    sentences, found = _item_sentences(source), []
    cited = [position for position, _, _, _ in source.acts()]
    for place, (start, end) in enumerate(sentences):
        part = voci.own_part(source.text[start:end], wanted)
        if not part:
            continue
        low, high = start + part[0], start + part[1]
        if part[2]:  # un solo numero: il discorso continua finché non ne compare un altro o un altro atto
            for next_start, next_end in sentences[place + 1 : place + 3]:
                if (voci.mentions(source.text[next_start:next_end]) or next_end - low > MAX_PASSAGE
                        or any(next_start <= position < next_end for position in cited)):
                    break
                high = next_end
        position = next(low + item["inizio"] for item in voci.mentions(source.text[low:high]) if item["numero"] in wanted) \
            if voci.mentions(source.text[low:high]) else low
        state, where = _item_act(source, fact, position, (low, high))
        if state == "diverso":
            continue
        shown = low
        if part[0] == 0 and place:  # l'intestazione che identifica l'atto, se è la frase subito prima
            before_start, before_end = sentences[place - 1]
            if where is not None and before_start <= where < before_end \
                    and not voci.mentions(source.text[before_start:before_end]) and high - before_start <= MAX_PASSAGE:
                shown = before_start
        check = _check_window(source, profile, fact, source.segment_at(position), bounds=(shown, high), focus_at=(low, high))
        found.append({**check, "atto_voce": state, "posizione_voce": position})
    return found


def _item_block(source: Document, fact: dict[str, Any], wanted: list[str], result: dict[str, Any]) -> tuple[str, bool]:
    """Per un brano che non è un passaggio sui numeri cercati: (motivo, il brano parla di altro)."""
    passage = result["brano"]
    state, others = voci.status(passage, wanted)
    if state in ("presente", "misto"):
        start = source.text.find(passage[:60])
        places = [item for item in voci.mentions(source.text) if item["numero"] in wanted
                  and start >= 0 and start <= item["inizio"] < start + len(passage)]
        if places and all(_item_act(source, fact, item["inizio"], (item["inizio"], item["fine"]))[0] == "diverso"
                          for item in places):
            return f"altro atto: {voci.label(wanted)} citato dal brano appartiene a un atto diverso", True
        if state == "misto":
            return voci.explain(state, others, wanted), True
        return f"numero presente ma non collegato al fatto: nessuna frase su {voci.label(wanted)} lo riporta", False
    return voci.explain(state, others, wanted), state == "diverso"


# --- Ripresa («lo ha fatto») ricostruita dallo stesso intervento ---------------------------------

def _reference_result(source: Document, fact: dict[str, Any], frame: dict[str, Any],
                      reference: dict[str, Any]) -> tuple[dict[str, Any] | None, bool]:
    """(risultato dal passaggio che mostra azione e oggetto, o None; c'è solo un'azione promessa o negata)."""
    core = str(fact.get("nucleo") or "")
    rebuilt = core[: reference["pro_inizio"]] + reference["espressione"] + core[reference["pro_fine"] :]
    resolved = {**fact, "nucleo": rebuilt, "contesto": [], "serve_contesto": False, "riferimento": ""}
    profile = _profile(resolved)  # stessa soglia di sempre, sul claim con la ripresa sostituita
    action = copertura.claimed_action(core, [], frame, reference)
    options, unrealised = [], False
    for index, (start, end) in enumerate(source.segments):
        sentence = source.text[start:end]
        state = antecedente.shows(sentence, reference)
        unrealised = unrealised or state == "non_compiuto"
        if state != "collegato":
            continue
        check = _check_window(source, profile, resolved, index, (index, index))
        if not check["relevant"] or check["wrong"]:
            continue
        attributed = bool(action and action["attore"] and copertura._attributes(sentence, action, source.text)[0])
        numbers = copertura._identifiers(core)[0]
        identified = sum(copertura._has_number(number, check["brano"]) for number in numbers)
        options.append(((attributed, identified, len(check["covered"]), round(check["score"], 2), -index), check, sentence))
        if len(options) >= 80:
            break
    if not options:
        return None, unrealised
    _, best, sentence = max(options, key=lambda option: option[0])
    result = _lexical_result(profile, best, "statistica" if profile["figures"] else "testuale")
    note = (f"riferimento ricostruito dallo stesso intervento: «{reference['espressione'][:200]}»; "
            f"nel documento: «{sentence.strip()[:300]}»")
    result.update(parte_coperta="", parte_non_coperta="", elementi_trovati=[*result["elementi_trovati"], note])
    return result, unrealised


def _assess_statement(source: Document, fact: dict[str, Any]) -> dict[str, Any]:
    profile = _profile(fact)
    frame = fatto_cercato.build_frame(fact)
    lines = fatto_cercato.describe(frame, str(fact.get("parlante") or ""))
    wanted = voci.claimed(profile["core"]) if USE_ITEM_PASSAGES else []
    if wanted:
        return _assess_item_claim(source, fact, profile, frame, lines, wanted)
    reference = antecedente.reconstruct(fact) if USE_REBUILT_REFERENCE else None
    unrealised = False
    if reference and reference.get("pattern") and not frame["riferimento"]:
        # Si aggiunge al percorso consueto: senza un passaggio collegato, decide quello di sempre.
        rebuilt, unrealised = _reference_result(source, fact, frame, reference)
        if rebuilt:
            rebuilt["elementi_trovati"] = [*rebuilt["elementi_trovati"], *lines]
            return _apply_coverage(source, fact, profile, frame, rebuilt, linked=False, reference=reference)
    result, linked = _usual_choice(source, fact, profile, frame, lines)
    if unrealised and not result["accettato"]:
        result["motivo"] = "l'azione richiamata compare solo come promessa, proposta o negata; " + result["motivo"]
    return _apply_coverage(source, fact, profile, frame, result, linked, reference=reference)


def _assess_item_claim(source: Document, fact: dict[str, Any], profile: dict[str, Any], frame: dict[str, Any],
                       lines: list[str], wanted: list[str]) -> dict[str, Any]:
    """Prima i passaggi sul numero giusto dell'atto giusto; se nessuno riporta il fatto, il resto resta aperto."""
    checks = _item_checks(source, fact, profile, wanted)
    usable = [check for check in checks if check["relevant"] and not check["wrong"]]
    if usable:
        best = max(usable, key=lambda c: (c["atto_voce"] == "confermato", len(c["covered"]), round(c["score"], 2),
                                          c["focus_score"], -c["posizione_voce"]))
        result = _lexical_result(profile, best, "statistica" if profile["figures"] else "testuale")
        blocked = "" if best["atto_voce"] == "confermato" else (
            f"numero presente ma atto non confermato: non si può stabilire che sia {voci.label(wanted)} dello stesso atto")
        result["elementi_trovati"] = [*result["elementi_trovati"], f"passaggio su {voci.label(wanted)}", *lines]
        result = _apply_coverage(source, fact, profile, frame, result, False, wanted=wanted, item_block=blocked,
                                 whole_sentence=bool(blocked))
        result.pop("contenuto_documentato", None)
        return result
    result, linked = _usual_choice(source, fact, profile, frame, lines)
    if not result["accettato"]:
        state, others = voci.status(source.text, wanted)
        if state in ("diverso", "assente"):
            result["motivo"] = f"{voci.explain(state, others, wanted)}; {result['motivo']}"
        return _apply_coverage(source, fact, profile, frame, result, linked, wanted=wanted)
    blocked, elsewhere = _item_block(source, fact, wanted, result)
    result = _apply_coverage(source, fact, profile, frame, result, linked, wanted=wanted, item_block=blocked,
                             whole_sentence=bool(blocked))
    if elsewhere and not result.pop("contenuto_documentato", False):
        # Il brano parla di un altro numero o atto e non documenta nulla di indipendente: l'abbinamento è errato.
        result.update(
            accettato=False, categoria="incompatibile", copertura="", parte_coperta="",
            parte_non_coperta=" | ".join(_clauses(profile["core"])), elementi_incompatibili=[blocked],
            motivo=f"{blocked}; nel documento nessun passaggio su {voci.label(wanted)} dello stesso atto riporta il fatto",
        )
    result.pop("contenuto_documentato", None)
    return result


def _usual_choice(source: Document, fact: dict[str, Any], profile: dict[str, Any], frame: dict[str, Any],
                  lines: list[str]) -> tuple[dict[str, Any], bool]:
    """Il percorso della versione 8: collegamento soggetto-azione-oggetto, altrimenti parole."""
    if frame["percorso"]:
        result = _assess_linked(source, fact, profile, frame, lines)
        if result is not None:
            return result, True
    result = _assess_lexical(source, fact, profile)
    # Ambiguità e primato restano scritti anche quando decide il confronto sulle parole.
    result["elementi_trovati"] = [*result["elementi_trovati"], *lines]
    extra = []
    if frame["ambiguo"]:
        extra.append("riferimento o soggetto ambiguo: più antecedenti plausibili, nessuno scelto")
    if extra:
        result["elementi_mancanti"] = [*result["elementi_mancanti"], *extra]
    return result, False


def _assess_lexical(source: Document, fact: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    """Pertinenza sulle parole, le cifre e il contesto della frase."""
    kind = "statistica" if profile["figures"] else "testuale"
    if not profile["terms"] and not profile["context"]:
        return _result(motivo="la frase e il contesto disponibile non hanno parole che identifichino il fatto",
                       tipo_verifica=kind)
    candidates = _rank_segments(source, profile)
    if not candidates:
        return _result(motivo="nessuna frase del documento contiene parole o cifre del fatto cercato",
                       tipo_verifica=kind)
    options = [_check_window(source, profile, fact, index) for index in candidates]
    # Prima i brani pertinenti e compatibili; a parità, l'ordine di rilevanza delle frasi.
    best = max(
        enumerate(options),
        key=lambda item: (
            item[1]["relevant"] and not item[1]["wrong"], item[1]["relevant"], item[1]["focus_score"],
            round(item[1]["score"], 1), item[1]["values_found"], -item[0],
        ),
    )[1]
    return _lexical_result(profile, best, kind)


def _lexical_result(profile: dict[str, Any], best: dict[str, Any], kind: str) -> dict[str, Any]:
    discordant = [note for note in best["notes"] if note.startswith("valore non coincidente")]
    comparison = "; ".join(discordant) or ("valore coincidente" if best["values_found"] and profile["figures"] else "")
    values = {key: best[key] for key in ("brano", "frase_pertinente", "pagine", "inizio", "fine", "riferimento")}
    values.update(
        tipo_verifica=kind, elementi_trovati=best["found"], elementi_mancanti=best["missing"],
        elementi_incompatibili=best["wrong"], confronto=comparison, punteggio=round(best["score"], 4),
        parte_coperta=" | ".join(best["covered"]), parte_non_coperta=" | ".join(best["uncovered"]),
    )
    detail = (
        f"nel brano {best['hit']} di {len(profile['terms'])} parole della frase principale (ne servono {best['need']})"
        if profile["terms"] else "la frase principale non ha parole che identifichino il fatto"
    ) + (f"; parole del contesto necessario: {best['context_hit']} (ne servono {min(2, len(profile['context']))})"
         if best["context_required"] else "")
    if not best["relevant"]:
        reason = best["shortfall"] or (
            "stessa cifra, ma l'argomento non è riconoscibile: " if best["values_found"] else "parla d'altro: "
        )
        return _result(**{**values, "categoria": "non_pertinente", "motivo": reason + detail})
    if best["wrong"]:
        return _result(**{**values, "categoria": "incompatibile", "motivo": "; ".join(best["wrong"])})
    complete = not best["missing"] and not best["uncovered"]
    parts = ""
    if best["uncovered"]:
        parts = "; parti del claim non coperte: " + " | ".join(best["uncovered"])[:300]
    values.update(
        accettato=True, categoria="raccolto", copertura="completa" if complete else "parziale",
        motivo=f"{detail}" + (f"; {comparison}" if comparison else "")
               + ("; non dimostrato: " + "; ".join(best["missing"]) if best["missing"] else "") + parts,
    )
    return _result(**values)


# --- Eventi di un atto: trasmissione, presentazione, approvazione, conversione --------------------

EVENTS = {
    "entrata in vigore": r"\bentrat[oaie] in vigore\b|\bentra in vigore\b|\bentrata in vigore\b",
    "pubblicazione": r"\bpubblicat[oaie] (?:in|sulla|nella) gazzetta",
    "conversione": r"\bconvertit[oaie]\b|\blegge di conversione\b|\brecante la conversione\b",
    "trasmissione": r"\btrasmess[oaie]\b|\btrasmissione\b|\btrasmette\b",
    "approvazione": r"\bapprovat[oaie]\b|\bapprovazione\b|\bapprova\b",
    "presentazione": r"\bpresentat[oaie]\b|\bpresentazione\b",
}
CLAIMABLE_EVENTS = ("trasmissione", "presentazione", "approvazione", "conversione")
OFFICIAL_TITLE_START = (
    r"conversione|disposizioni|delega|misure|norme|modific|istituzione|ratifica|interventi|riforma|revisione|"
    r"proroga|introduzione|dichiarazione|bilancio|rendiconto"
)
QUOTED_TITLE = re.compile(rf"[\u00ab\u201c\"]\s*(?:{OFFICIAL_TITLE_START})[^\u00bb\u201d]{{10,}}?[\u00bb\u201d\"](?=\s*(?:\(|[.,;:]|$|\s[a-z]))", re.I)
LOOSE_TITLE = re.compile(
    r"\b(?:di )?conversione(?: in legge)?(?:,? con modificazioni,?)? del decreto-legge[^.;()\u00ab\u00bb]*|"
    r"\brecante (?!la conversione)[^.;()\u00ab\u00bb]*", re.I
)


def strip_official_titles(text: str) -> str:
    """Il testo senza i titoli ufficiali degli atti: ripeterli non vuol dire ripetere chi parla."""
    return re.sub(r"\s+", " ", LOOSE_TITLE.sub(" ", QUOTED_TITLE.sub(" ", text or ""))).strip()


IDENTIFIERS = (
    ("decreto", re.compile(
        r"(?:\bdecreto[- ]legge|\bd\.\s?l\.|\bdl\b)\s+(?:(?:del )?\d{1,2}\S?\s+[a-z]+\s+\d{4},?\s*)?"
        # "n. 41 del 2031" è un numero di decreto; "il decreto-legge 3 aprile 2031" no.
        r"(?:n\.\s*)?(\d{1,4})\b(?!\S?\s+(?:gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|"
        r"ottobre|novembre|dicembre)\b)")),
    ("legge", re.compile(
        r"(?<![-a-z])(?<!decreto )\blegge\s+(?:\d{1,2}\S?\s+[a-z]+\s+\d{4},?\s*)?n\.\s*(\d{1,4})\b")),
    ("senato", re.compile(r"(?:\ba\.\s?s\.|\bs\.|\batto senato)\s?(?:n\.\s*)?(\d{3,4})\b(?!\s*/)")),
    ("camera", re.compile(r"(?:\ba\.\s?c\.|\bc\.|\batto camera)\s?(?:n\.\s*)?(\d{3,4})\b")),
    ("ddl", re.compile(r"\bdisegn[oi] di legge(?:\s+n\.|\s*:)\s*(\d{3,4})\b")),
)


def act_identifiers(folded: str) -> list[tuple[int, str, str]]:
    """(posizione, tipo, numero) degli estremi di atti citati in un testo già normalizzato con fold()."""
    found = [(match.start(1), kind, match.group(1)) for kind, pattern in IDENTIFIERS for match in pattern.finditer(folded)]
    return sorted(set(found))


def claim_event(core: str) -> dict[str, str] | None:
    """L'evento di un atto dichiarato dalla frase principale, o None. I titoli degli atti non contano."""
    text = fold(strip_official_titles(core))
    text = re.sub(r"\bgia approvat\w+ dall\w*\s*\w+(?: dei deputati)?", " ", text)  # inciso sullo stato dell'atto
    if not re.search(r"disegno di legge|decreto|\blegge\b|provvedimento|\b[sc]\.\s?\d", fold(core)):
        return None
    found = []
    for kind in CLAIMABLE_EVENTS:
        match = re.search(EVENTS[kind], text)
        if match and not re.search(r"\bnon (?:\w+ ){0,2}$", text[: match.start()]):
            found.append((match.start(), kind, match))
    if not found:
        return None
    _, kind, match = min(found, key=lambda item: item[0])
    if re.search(r"\b(?:emendament|ordin[ei] del giorno|mozion|interrogazion)", text[max(0, match.start() - 80) : match.end() + 40]):
        return None  # si presentano o si approvano anche emendamenti: non è un evento dell'atto
    return {"tipo": kind, **_actors(text, match.start(), match.end(), kind)}


CHAMBER = r"(camera|senato|governo)"


def _actors(text: str, start: int, end: int, kind: str) -> dict[str, str]:
    """Chi trasmette e a chi, oppure chi approva, nelle parole intorno all'evento (stessa frase)."""
    low, high = max(0, start - 110), min(len(text), end + 90)
    before = re.split(r"(?<=[.;!?]) |\n(?=.*\n)", text[low:start])[-1]
    after = re.split(r"(?<=[.;!?]) |\n", text[end:high])[0]
    others = "|".join(EVENTS.values())
    previous = list(re.finditer(others, before))
    if previous:
        before_actor = before[previous[-1].end() :]
    else:
        before_actor = before
    following = re.search(others, after)
    after = after[: following.start()] if following else after
    actors = {"provenienza": "", "destinazione": "", "organo": ""}
    if kind == "trasmissione":
        around = before_actor[-60:] + " " + text[start:end] + " " + after
        source = re.search(rf"\bdal(?:la|l')?\s*{CHAMBER}\b", around)
        target = re.search(rf"\b(?:al|alla|all')\s*{CHAMBER}\b", around)
        actors["provenienza"] = source.group(1) if source else ""
        actors["destinazione"] = target.group(1) if target else ""
    elif kind == "approvazione":
        direct = re.match(rf"(?:\s+(?:definitivamente|in via definitiva|in prima lettura))?\s+dall?(?:a|')?\s*{CHAMBER}", after)
        subject = re.search(rf"\b{CHAMBER}\b[^.;:]{{0,70}}?\b(?:ha|l'ha)\s*$", before)
        table = re.search(r"\b([sc])\.\s?\d{3,4}\b[^:;]{0,60}:\s*$", before)
        if direct:
            actors["organo"] = direct.group(1)
        elif subject:
            actors["organo"] = subject.group(1)
        elif table:
            actors["organo"] = "senato" if table.group(1) == "s" else "camera"
    return actors


def _same_act(claimed: dict[str, list[str]], kind: str, number: str) -> bool | None:
    """True: è l'atto del claim. False: è un altro atto dello stesso tipo. None: non confrontabile."""
    if number in claimed.get(kind, []):
        return True
    bills = [value for key in ("senato", "camera", "ddl") for value in claimed.get(key, [])]
    if (kind == "ddl" and number in bills) or (kind in {"senato", "camera"} and number in claimed.get("ddl", [])):
        return True
    # Lo stesso disegno di legge ha numeri diversi nei due rami: C. e S. non si escludono a vicenda.
    return False if claimed.get(kind) else None


# "articolo 1, comma 2, del decreto-legge n. X" cita una norma: X non è l'atto di cui parlano le frasi seguenti.
NORMATIVE_REFERENCE = re.compile(
    r"(?:\barticol\w+|\bart\.|\bcomm[ai]\b)[^;]{0,70}?\bdel(?:la|l')?\s*(?:citato |medesimo |predetto )?"
    r"(?:decreto[- ]legge|legge|d\.\s?l\.)[^;]{0,45}$"
)


def _event_act(source: Document, claimed: dict[str, list[str]], segment: tuple[int, int],
               mentions: list[tuple[int, str, str]], same_as: Any = None) -> tuple[str, tuple[int, str, str] | None]:
    same_as = same_as or (lambda mention: match_mention(source, claimed, mention)[0])
    inside = [m for m in mentions if segment[0] <= m[0] < segment[1]]
    for wanted in (True, False):
        for mention in inside:
            if same_as(mention) is wanted:
                return ("trovato" if wanted else "incompatibile"), mention
    earlier = [m for m in mentions if segment[0] - 2500 <= m[0] < segment[0]
               and not NORMATIVE_REFERENCE.search(source.folded[max(0, m[0] - 140) : m[0]])]
    for mention in reversed(earlier):
        same = same_as(mention)
        if same is not None:
            return ("trovato" if same else "incompatibile"), mention
    return "mancante", None


ACT_LABELS = {"decreto": "decreto-legge n.", "legge": "legge n.", "senato": "S.", "camera": "C.", "ddl": "disegno di legge n."}


def _context_of(source: Document, position: int) -> str:
    low, high = max(0, position - 90), min(len(source.text), position + 130)
    raw_start, raw_end = source.raw_span(low, high)
    pages = source.pages_of(low, high)
    return (f"atto citato nel documento: «{clean(source.raw[raw_start:raw_end])}» "
            f"({'pagina ' + str(pages[0]) + '; ' if pages else ''}caratteri {raw_start}-{raw_end})")


def _assess_event(source: Document, fact: dict[str, Any]) -> dict[str, Any]:
    event, claimed = fact["evento"], fact["identificativi"]
    wanted = event["tipo"]
    mentions = act_identifiers(source.folded)
    named = [m for m in mentions if match_mention(source, claimed, m)[0]]
    options = []
    for match in re.finditer(EVENTS[wanted], source.folded):
        index = source.segment_at(match.start())
        segment = source.segments[index]
        state, mention = _event_act(source, claimed, segment, mentions)
        found, missing, wrong = [], [], []
        if state == "trovato":
            found.append(f"atto: {ACT_LABELS[mention[1]]} {mention[2]}")
        elif state == "incompatibile":
            wrong.append(f"atto: l'evento riguarda {ACT_LABELS[mention[1]]} {mention[2]}")
        else:
            missing.append("atto: non identificato accanto all'evento")
        if re.search(r"\bnon (?:\w+ ){0,2}$", source.folded[max(0, match.start() - 30) : match.start()]):
            wrong.append(f"evento: il testo nega la {wanted}")
        found.append(f"evento: {wanted} («{source.text[match.start():match.end()]}»)")
        seen = _actors(source.folded, match.start(), match.end(), wanted)
        confirmed = 0
        for role in ("provenienza", "destinazione", "organo"):
            if event.get(role) and seen[role]:
                if seen[role] == event[role]:
                    confirmed += 1
                    found.append(f"{role}: {seen[role]}")
                else:
                    wrong.append(f"{role}: {seen[role]} invece di {event[role]}")
        # Una comunicazione "trasmesso dalla Camera" vale anche se il testo dice "trasmesso al Senato", e viceversa.
        for role in ("provenienza", "destinazione", "organo"):
            if seen[role] and not event.get(role):
                found.append(f"{role} indicata nel brano: {seen[role]}")
        needs_actor = any(event.get(role) for role in ("provenienza", "destinazione", "organo"))
        if needs_actor and not confirmed and not wrong:
            wanted_roles = ", ".join(f"{role} {event[role]}" for role in ("provenienza", "destinazione", "organo") if event.get(role))
            missing.append(f"soggetto dell'evento non indicato accanto al verbo ({wanted_roles})")
        rank = 0 if wrong else 3 if state == "trovato" and (confirmed or not needs_actor) else 2 if (state == "trovato" or confirmed) else 1
        inside = any(segment[0] <= m[0] < segment[1] for m in named)
        options.append({"rank": rank, "index": index, "segment": segment, "found": found, "missing": missing,
                        "wrong": wrong, "mention": mention if state == "trovato" else None, "confirmed": confirmed,
                        "inside": inside, "match": match.start()})

    recorded = [name for name, pattern in EVENTS.items() if name != wanted and named and any(
        re.search(pattern, source.folded[max(0, m[0] - 400) : m[0] + 600]) for m in named)]
    if not options or max(option["rank"] for option in options) < 2:
        if not named:
            return _result(tipo_verifica="evento", motivo="il testo non cita l'atto del claim",
                           elementi_mancanti=["atto"])
        values: dict[str, Any] = {}
        if options:
            best = max(options, key=lambda o: (o["rank"], o["inside"], -o["match"]))
            start, end = _window(source, best["index"], 700)
            values = _located(source, start, end, _event_focus(source, best), MAX_PASSAGE)
            if best["wrong"]:
                return _result(**values, tipo_verifica="evento", categoria="incompatibile",
                               motivo="; ".join(best["wrong"]), elementi_trovati=best["found"],
                               elementi_incompatibili=best["wrong"])
        else:
            segment = source.segments[source.segment_at(named[0][0])]
            values = _located(source, *segment, segment, MAX_PASSAGE)
        around = f"; vicino all'atto registra: {', '.join(recorded)}" if recorded else ""
        return _result(**values, tipo_verifica="evento", categoria="non_documenta_evento",
                       motivo=f"cita l'atto, ma non ne documenta la {wanted}{around}",
                       elementi_mancanti=[f"evento: {wanted}"])

    best = max(options, key=lambda o: (o["rank"], o["confirmed"], o["inside"], -(o["segment"][1] - o["segment"][0]), -o["match"]))
    start, end = _window(source, best["index"], 700)
    values = _located(source, start, end, _event_focus(source, best), MAX_PASSAGE)
    context = ""
    if best["mention"] and not start <= best["mention"][0] < end:
        context = _context_of(source, best["mention"][0])
    day = _event_date(source, best)
    found = [*best["found"], *([f"data accanto all'evento: {day}"] if day else [])]
    complete = best["rank"] == 3 and not best["missing"]
    values.update(
        accettato=True, categoria="raccolto", tipo_verifica="evento", copertura="completa" if complete else "parziale",
        contesto_documento=context, elementi_trovati=found, elementi_mancanti=best["missing"],
        punteggio=round(len(found) / max(1, len(found) + len(best["missing"])), 4),
        parte_coperta="; ".join(found), parte_non_coperta="; ".join(best["missing"]),
        motivo=f"il brano registra la {wanted} dell'atto cercato"
               + ("" if complete else "; non dimostrato: " + "; ".join(best["missing"])),
    )
    return _result(**values)


def _event_date(source: Document, option: dict[str, Any]) -> str:
    """La data scritta dopo il verbo, nella stessa frase e prima che si parli di un altro evento."""
    tail = source.folded[option["match"] : option["segment"][1]]
    following = [m.start() for pattern in EVENTS.values() for m in re.finditer(pattern, tail) if m.start() > 12]
    found = re.search(rf"\b\d{{1,2}}\s+(?:{'|'.join(MONTHS)})\s+\d{{4}}", tail[: min(following, default=len(tail))])
    return found.group(0) if found else ""


def _event_focus(source: Document, option: dict[str, Any]) -> tuple[int, int]:
    """La frase dell'evento; se è lunghissima, il tratto intorno al verbo."""
    start, end = option["segment"]
    if end - start > MAX_PASSAGE:
        start = max(start, option["match"] - 300)
        end = min(end, start + MAX_PASSAGE)
    return start, end


# --- Elenchi di persone: a quale voce si riferisce la fonte --------------------------------------

def _match_entry(entry: dict[str, Any], passage: str) -> dict[str, Any]:
    folded = fold(passage)
    tokens = [fold(token) for token in entry["nome"].split()]
    full = bool(re.search(r"\b" + r"\s+".join(map(re.escape, tokens)) + r"\b", folded)
                or re.search(r"\b" + r"\s+".join(map(re.escape, tokens[::-1])) + r"\b", folded))
    surname = not full and bool(re.search(rf"\b{re.escape(tokens[-1])}\b", folded))
    present = quantities(passage)
    figures = [f["text"] for f in quantities(entry["attributi"])
               if any(same_unit(f["unit"], o["unit"]) and math.isclose(f["value"], o["value"]) for o in present)]
    places = [word for word in entry["luoghi"] if re.search(rf"\b{re.escape(fold(word))}\b", folded)]
    score = 8 * full + 3 * surname + 2 * bool(figures) + 2 * bool(places) + 0.1 * len(places)
    qualifies = full or (surname and bool(figures)) or bool(figures and places)
    return {"full": full, "surname": surname, "figures": figures, "places": places, "score": score, "qualifies": qualifies}


def entry_support(entry: dict[str, Any], passage: str) -> dict[str, Any]:
    """Che cosa un brano documenta di una voce: nome, cifre degli attributi (l'età) e luoghi."""
    match = _match_entry(entry, passage)
    return {"nome": match["full"], "cifre": match["figures"], "luoghi": match["places"]}


AGE = re.compile(r"(?<![\d.,])(\d{2})(?:\s*enne\b|\s+anni\b(?!\s+(?:fa|di|dopo|prima)\b))")
DURATION_BEFORE = re.compile(r"\b(?:da|per|dopo|fra|tra|oltre|in|ultimi|circa)\s+$")


def _ages(text: str) -> list[str]:
    folded = fold(text)
    return [m.group(1) for m in AGE.finditer(folded) if not DURATION_BEFORE.search(folded[: m.start()])]


def age_conflict(entry: dict[str, Any], passage: str) -> str:
    """L'età che accompagna il nome quando non è quella della voce ('' se non c'è contrasto).

    Contano le frasi con il nome per intero; se l'età della voce compare nel brano, non c'è contrasto.
    """
    expected = _ages(entry["attributi"])
    if not expected or expected[0] in _ages(passage):
        return ""
    name = fold(entry["nome"])
    for sentence in re.split(r"(?<=[.!?])\s+", passage):
        if name in fold(sentence) and _ages(sentence):
            return _ages(sentence)[0]
    return ""


def _assess_list(source: Document, fact: dict[str, Any], preamble: str, entries: list[dict[str, Any]]) -> dict[str, Any]:
    topic = content_terms(preamble + " " + " ".join(fact.get("contesto") or []))
    marks = {"=" + fold(token) for entry in entries for token in [entry["nome"].split()[-1], *entry["luoghi"]]}
    best = None
    for index, words in enumerate(source.words):
        if not words & marks:
            continue
        start, end = _window(source, index, MAX_PASSAGE)
        focus = source.segments[index]
        located = _located(source, start, end, focus, MAX_PASSAGE)
        matches = [_match_entry(entry, located["brano"]) for entry in entries]
        number = max(range(len(entries)), key=lambda i: (matches[i]["qualifies"], matches[i]["score"]))
        keys = word_keys(located["brano"])
        topic_hit = [word for key, word in topic.items() if key in keys]
        sentence = _match_entry(entries[number], located["frase_pertinente"])
        # Una sola parola sull'evento ("lavoro") compare ovunque; nome ed età insieme identificano già la voce.
        named_with_age = bool(matches[number]["full"] and matches[number]["figures"])
        about = named_with_age or len(topic_hit) >= min(2, len(topic))
        rank = (matches[number]["qualifies"] and about, matches[number]["score"], sentence["score"], len(topic_hit), -index)
        if best is None or rank > best[0]:
            best = (rank, located, matches, number, topic_hit)
    total = len(entries)
    if best is None:
        return _result(tipo_verifica="elenco", motivo=f"nessun cognome o luogo delle {total} voci dell'elenco compare nel testo")
    rank, located, matches, number, topic_hit = best
    if not rank[0]:
        return _result(**located, tipo_verifica="elenco", motivo=(
            "nessuna voce dell'elenco è riconoscibile: servono il nome, oppure insieme età e luogo, e parole sull'evento"))
    named = [i for i, m in enumerate(matches) if m["full"]]
    namesakes = {i: age_conflict(entries[i], located["brano"]) for i in named}
    namesakes = {i: age for i, age in namesakes.items() if age}
    chosen = [i for i in named if i not in namesakes]
    if named and not chosen:
        # Il brano parla di qualcuno con quel nome ma di un'altra età: non si ripiega su altre voci.
        conflicts = [f"voce {i + 1} ({entries[i]['nome']}): il nome compare con l'età di {age} anni, diversa da quella "
                     "della voce: possibile omonimo" for i, age in namesakes.items()]
        return _result(**located, tipo_verifica="elenco", categoria="incompatibile",
                       elementi_incompatibili=conflicts, motivo="; ".join(conflicts))
    chosen = chosen or [
        i for i, m in enumerate(matches) if m["qualifies"] and m["score"] == matches[number]["score"]]
    found, missing, covered, open_parts = [], [], [], []
    if topic_hit:
        found.append("evento: nel brano compaiono «" + ", ".join(topic_hit[:8]) + "»")
    else:
        missing.append("evento: le parole del claim sull'accaduto non compaiono nel brano: da verificare in lettura")
    for i in chosen:
        entry, match = entries[i], matches[i]
        label = f"voce {i + 1} di {total} dell'elenco ({entry['nome']})"
        found.append(f"{label}: «{entry['testo']}»")
        parts = ["evento"] if topic_hit else []
        if match["figures"]:
            found.append("età o cifra: " + ", ".join(match["figures"]))
            parts.append("età o cifra " + ", ".join(match["figures"]))
        if match["places"]:
            found.append("luogo: " + ", ".join(match["places"]))
            parts.append("luogo " + ", ".join(match["places"]))
        if match["full"]:
            found.append(f"nome: {entry['nome']}")
            parts.append("nome")
        else:
            elsewhere = _match_entry(entry, source.text)["full"]
            note = (f"identità non accertata: il nome «{entry['nome']}» non compare nel brano"
                    + (" (compare altrove nel documento: da verificare)" if elsewhere else " né nel resto del documento"))
            missing.append(note)
            open_parts.append(note)
        if match["full"] and quantities(entry["attributi"]) and not match["figures"]:
            note = f"età di {entry['nome']} non confermata nel brano: potrebbe essere un omonimo"
            missing.append(note)
            open_parts.append(note)
        unseen = [word for word in entry["luoghi"] if word not in match["places"]]
        if unseen:
            missing.append("luogo non indicato: " + ", ".join(unseen))
        covered.append(f"{label}: {', '.join(parts)}")
    if len(chosen) > 1 and not any(matches[i]["full"] for i in chosen):
        missing.append("più voci dell'elenco sono compatibili: il brano non permette di scegliere")
    others = total - len(chosen)
    if others:
        missing.append(f"altre {others} voci dell'elenco non documentate da questo brano")
        open_parts.append(f"altre {others} voci")
    values = dict(located)
    values.update(
        accettato=True, categoria="raccolto", tipo_verifica="elenco", copertura="parziale" if missing else "completa",
        voci=[i + 1 for i in chosen],
        elementi_trovati=found, elementi_mancanti=missing, parte_coperta=" | ".join(covered),
        parte_non_coperta=" | ".join(open_parts), punteggio=round(len(chosen) / total, 4),
        motivo="; ".join(covered) + ("; da accertare: " + "; ".join(open_parts) if open_parts else ""),
    )
    return _result(**values)


def potentially_decisive(fact: dict[str, Any], entry: dict[str, Any], official: bool) -> bool:
    """Un URL non letto poteva decidere la verifica? Titolo, snippet e indirizzo servono solo a orientarsi:
    non provano nulla sul contenuto.
    """
    if not official:
        return False
    url = str(entry.get("url") or "")
    title = fold(str(entry.get("titolo") or ""))
    hint = f"{title} {fold(str(entry.get('snippet') or ''))} {fold(urllib.parse.unquote(url))}"
    legislature = re.search(r"[?&]leg=(\d+)", url.lower())
    if legislature and fact.get("legislatura") and int(legislature.group(1)) not in {0, fact["legislatura"]}:
        return False
    numbers = [str(act) for act in fact.get("atti") or []]
    numbers += [number for values in (fact.get("identificativi") or {}).values() for number in values]
    if fact.get("decreto"):
        numbers.append(fact["decreto"])
    cites_act = any(re.search(rf"(?:ddl|disegno di legge|decreto[- ]legge|\bdl\b|\bs\.|\bc\.|a\.s\.|atto)[^;]{{0,60}}?\b{number}\b|\({number}\)", hint)
                    for number in numbers)
    decision = fact.get("decisione")
    if decision:
        if not is_parliament_domain(url):
            return False
        sitting = fact.get("seduta") or ""
        declared = set(re.findall(r"seduta n\.\s*0*(\d+)", title))
        if decision in SESSION_BOUND and sitting and declared and sitting not in declared:
            return False
        date = fold(fact.get("data_seduta") or "")
        same_sitting = bool(sitting and (sitting in declared or (date and date in hint)))
        kind, items = _object_spec(fact.get("oggetto", ""))
        cites_object = any(re.search(rf"{re.escape(kind)}[^.;]{{0,60}}{_item_pattern(item)}", hint) for item in items)
        return same_sitting or (decision != "verbale" and (cites_act or cites_object)) or not title
    if cites_act:
        return True
    terms = content_terms(strip_official_titles(str(fact.get("nucleo") or "")))
    # Parole comuni a qualunque pagina parlamentare non bastano a rendere una fonte decisiva.
    generic = ACT_WORDS | {stem(word) for word in "senato camera deputati repubblica parlamento commissione disegni "
                           "seguente comunico trasmesso presentato approvato aula seduta".split()}
    return len((set(terms) - generic) & word_keys(f"{title} {entry.get('snippet') or ''}")) >= 3


def assess(document: dict[str, Any], fact: dict[str, Any]) -> dict[str, Any]:
    """Sceglie il brano migliore di un documento leggibile e dice se riguarda il fatto cercato."""
    source = parsed(document)
    if fact.get("decisione"):
        return _assess_decision(source, fact)
    if fact.get("evento"):
        return _assess_event(source, fact)
    preamble, entries = person_list(str(fact.get("nucleo") or ""))
    if entries:
        return _assess_list(source, fact, preamble, entries)
    return _assess_statement(source, fact)


def is_parliament_domain(url: str) -> bool:
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    return any(host == domain or host.endswith("." + domain) for domain in PARLIAMENT_DOMAINS)


def is_speech_record(document: dict[str, Any]) -> bool:
    """Resoconto di un'assemblea o di una Commissione: documenta che cosa è stato detto."""
    url = str(document.get("url") or "").lower()
    head = fold(str(document.get("text") or "")[:6000])
    if re.search(r"resoconto (?:stenografico|sommario|integrale)", head + " " + fold(str(document.get("title") or ""))):
        return True
    return is_parliament_domain(url) and bool(re.search(r"resaula|sommcomm|stenografic|resocont", url))
