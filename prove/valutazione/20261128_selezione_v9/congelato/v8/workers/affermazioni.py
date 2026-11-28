"""Affermazioni: proposizione verificabile, riferimenti, query compatte ed elenchi di persone.

Usato da estrattore, costruzione delle query e selettore. Sono regole sul testo valide per qualsiasi seduta:
lavorano su parole del passaggio originale e, quando non possono stabilire qualcosa, lo segnalano.
"""
from __future__ import annotations

import math
import re
from typing import Any, Iterable, Sequence

from workers import decisioni_parlamentari as decisioni

MONTH = r"(?:gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)"
NUMBER_WORD = (
    r"(?:un|uno|una|due|tre|quattro|cinque|sei|sette|otto|nove|dieci|undici|dodici|tredici|quattordici|quindici|"
    r"sedici|diciassette|diciotto|diciannove|venti\w*|trenta\w*|quaranta\w*|cinquanta\w*|sessanta\w*|"
    r"settanta\w*|ottanta\w*|novanta\w*|cento\w*|duecento\w*|mille|\w+mila)"
)
UNIT = (
    r"(?:ann[oi]|mes[ei]|giorn[oi]|ore|person[ae]|scienziat[oi]|mort[oi]|vittim[ae]|famigli[ae]|lavorator[ie]|"
    r"student[ie]|euro|milion[ei]|miliard[oi]|per cento|chilometri|metri|ettari|posti|casi|volte|%)"
)
# Cifra con unità, anche composta: "14 anni e 9 mesi", "quattordici anni e nove mesi".
QUANTITY = re.compile(
    rf"(?:(?:oltre|circa|quasi|più di|meno di)\s+)?(?:\b{NUMBER_WORD}\b|\d+(?:[.,]\d+)?)\s*(?:di\s+)?{UNIT}(?:\b|(?<=%))"
    rf"(?:\s+(?:di\s+)?euro\b)?(?:\s+e\s+(?:\b{NUMBER_WORD}\b|\d+(?:[.,]\d+)?)\s+{UNIT}\b)?|\d+(?:[.,]\d+)?\s*%",
    re.I,
)
DATE = re.compile(rf"\b(?:\d{{1,2}}[°º]?\s+(?:al\s+\d{{1,2}}\s+)?{MONTH}(?:\s+(?:19|20)\d\d)?|(?:19|20)\d\d)\b", re.I)
FULL_DATE = re.compile(rf"\b\d{{1,2}}[°º]?\s+{MONTH}\s+(?:19|20)\d\d\b", re.I)
LEGAL = re.compile(
    r"\b(?:articolo\s+\d+(?:-\w+)?\s+della\s+Costituzione|(?:decreto-legge|legge|decreto legislativo)\b[^.;]{0,40}?"
    r"\bn\.\s*\d+|disegno di legge n\.\s*\d+)|\(\s*[SC]\.\s*\d+(?:-[A-Z])?\s*\)",
    re.I,
)
COURT = re.compile(r"\bCorte (?:di [Cc]assazione|[Cc]ostituzionale|dei [Cc]onti|[Dd]'[Aa]ssise|[Dd]'[Aa]ppello)\b|"
                   r"\bConsiglio di Stato\b|\bConferenza (?:unificata|Stato[- ]Regioni)\b")
# Nomi che compaiono in quasi ogni intervento: da soli non indicano un fatto controllabile.
GENERIC_NAMES = set(
    """presidente governo senato camera parlamento assemblea repubblica paese nazione stato italia regioni regione
    commissione consiglio ministro ministri ministero costituzione regolamento gruppo gruppi aula onorevoli signora
    signor colleghi colleghe senatore senatrice relatore relatrice sottosegretario europa unione forze ordine
    partito democratico movimento stelle fratelli forza lega alleanza verdi sinistra azione viva misto""".split()
)
# "Il senatore Rossi ha detto": richiami ai colleghi, non fatti su persone esterne all'Aula.
COLLEAGUE = re.compile(r"\b(?:senator[ei]|senatric[ei]|onorevol[ei]|president[ei]|ministr[oi]|vice ?ministro|"
                       r"sottosegretari[oa]|relat(?:ore|rice)|colleg[ah]i?|capogruppo)\s+(?:\w+\s+)?$", re.I)
PERSON = re.compile(r"\b[A-ZÀ-Ü][a-zà-ÿ’']+(?:\s+(?:de|di|della|del|da)\s+)?\s+[A-ZÀ-Ü][a-zà-ÿ’']+(?:\s+[A-ZÀ-Ü][a-zà-ÿ’']+)?")
PAST_EVENT = re.compile(
    r"\b(?:ha|hanno|abbiamo|avete|è|sono|siamo)\s+(?:(?:già|poi|anche|mai|non|più|stat[oaie])\s+){0,3}\w+(?:at|ut|it)[oaie]\b|"
    r"\b(?:ha|hanno) avuto\b|\b(?:fu|furono|stat[oaie])\s+\w+(?:at|ut|it)[oaie]\b|\b(?:condannat|accolt|approvat|respint)[oaie]\b|"
    r"\bha(?:nno)? (?:perso|chiesto|rivolto|preso|detto|reso|mess[oa]|deciso|scritto)\b",
    re.I,
)
# "sottolineo che X": X è la proposizione, il verbo di apertura no.
EMBEDDING = re.compile(
    r"\b(?:ho memoria che|(?:vi |lo )?(?:ricordo|ricordiamo|sottolineo|sottolineiamo) che|"
    r"(?:vorrei|voglio|desidero|vogliamo|è bene) (?:anche )?(?:ricordare|sottolineare)(?:,[^,]{0,40},)? che)\s+",
    re.I,
)
APPEAL = re.compile(
    r"^(?:(?:e|ma|poi|quindi|dunque)\s+)?(?:(?:noi\s+)?chied(?:o|iamo)|invit(?:o|iamo)|auspic(?:o|hiamo)|bisogna|occorre|"
    r"dobbiamo|dovremmo|non lasciamo|si (?:esamini|intervenga|faccia)|serve|è (?:necessario|urgente))\b",
    re.I,
)
NEVER_RESCUE = re.compile(
    r"\b(?:domando di parlare|ne ha facoltà|ha facoltà di|iscritt[oaie] a parlare|metto ai voti|ind[iì]co|"
    r"dispongo la votazione|passiamo (?:alla|all'|ora)|la seduta è|si dia lettura|congratulazioni|ha chiesto di (?:intervenire|parlare))\b|"
    r"^(?:ringrazi|grazie|saluto|do il benvenuto|a nome dell)",
    re.I,
)


def _names(text: str) -> list[tuple[int, str]]:
    """Persone nominate per nome e cognome, escluse le istituzioni generiche e i colleghi richiamati per carica."""
    found = []
    for match in PERSON.finditer(text):
        words = [w for w in re.findall(r"[^\W\d_]+", match.group(0).lower()) if len(w) > 2]
        if len(words) < 2 or any(w in GENERIC_NAMES for w in words):
            continue
        if COLLEAGUE.search(text[max(0, match.start() - 40) : match.start()]):
            continue
        found.append((match.start(), match.group(0)))
    return found


def proper_words(text: str) -> list[str]:
    """Parole con la maiuscola interne alla frase che non sono istituzioni generiche (luoghi, enti, programmi)."""
    return [
        m.group(0) for m in re.finditer(r"(?<=[a-zà-ÿ,;:’'] )[A-ZÀ-Ü][\wà-ÿ’']+", text or "")
        if m.group(0).split("’")[-1].lower() not in GENERIC_NAMES and len(m.group(0)) > 2
    ]


def anchors(text: str) -> dict[str, list[str]]:
    """Gli elementi che rendono un fatto controllabile."""
    return {
        "date": [m.group(0) for m in DATE.finditer(text)],
        "quantita": [m.group(0) for m in QUANTITY.finditer(text)],
        "norme": [m.group(0) for m in LEGAL.finditer(text)],
        "persone": [name for _, name in _names(text)],
        "enti": [m.group(0) for m in COURT.finditer(text)],
        "nomi_propri": proper_words(text),
    }


def rescue(sentence: str) -> str:
    """Perché una frase che si apre come appello, richiesta o commento contiene comunque un fatto ('' se no)."""
    text = sentence.strip()
    if len(text.split()) < 8 or text.rstrip("»”\" ").endswith("?") or NEVER_RESCUE.search(text):
        return ""
    embedded = EMBEDDING.search(text)
    if embedded:
        inner = anchors(text[embedded.end() :])
        rest = text[embedded.end() :]
        happened = PAST_EVENT.search(rest)
        # "abbiamo votato un ordine del giorno": un atto parlamentare compiuto si controlla anche senza nomi propri.
        if inner["norme"] or inner["date"] or inner["quantita"] or inner["persone"] or (
            happened and (inner["nomi_propri"] or decisioni.IDENTIFIABLE_OBJECT.search(rest))
        ):
            return "proposizione introdotta da «" + embedded.group(0).strip() + "»"
    found = anchors(text)
    if FULL_DATE.search(text):
        return "richiama una data completa"
    if found["persone"] or found["enti"]:
        return "riferisce un fatto su una persona o un organo nominato"
    return ""


def carries_own_fact(sentence: str) -> bool:
    """Una frase così non può sparire come semplice contesto di quella che la segue."""
    if NEVER_RESCUE.search(sentence.strip()):
        return False
    found = anchors(sentence)
    identified = found["persone"] or found["norme"] or found["nomi_propri"]
    return bool(identified and (found["quantita"] or FULL_DATE.search(sentence) or PAST_EVENT.search(sentence)))


# --- Proposizione verificabile ---------------------------------------------------------------------

INTENTION_START = re.compile(
    r",\s+(?=(?:(?:e|anche|quindi|per questo)\s+)?(?:noi\b|il nostro\b|il (?:gruppo|partito|movimento)\b|"
    r"(?:il |la |i )?[A-ZÀ-Ü][\w’']+)[^,]{0,90}?\b(?:voter(?:à|ò|emo|anno)|esprimer(?:à|ò|emo|anno)|"
    r"annunci\w+|dichiar\w+ [^,]{0,30}voto))"
)


def modality_of(text: str, whole: str) -> list[str]:
    """Tempi, negazioni e condizioni che la verifica non deve perdere."""
    flags = []
    if re.search(r"\b(?:non|mai|nessun\w*|né|senza)\b", text, re.I):
        flags.append("negazione")
    if re.search(r"\b(?:se|qualora|purché|a condizione)\b|\b\w+(?:rebbe|rebbero)\b", text, re.I):
        flags.append("condizione o ipotesi")
    if re.search(r"\b(?!però\b|perciò\b|già\b)\w{3,}(?:rà|ranno|remo)\b|\bnuova scadenza\b|\bentro il\b", text, re.I):
        flags.append("futuro o scadenza: non è un fatto già avvenuto")
    if APPEAL.match(whole.strip()):
        flags.append("richiesta o appello: l'evento richiesto non risulta avvenuto")
    if decisioni.VOTING_INTENTION.search(whole):
        flags.append("dichiarazione di voto nella stessa frase")
    return flags


def proposition(core: str) -> dict[str, Any]:
    """La parte verificabile della frase principale, con le sue parole, e ciò che resta fuori.

    Si taglia solo quando il confine è chiaro; negli altri casi la proposizione è l'intera frase.
    """
    text = core.strip()
    excluded: list[dict[str, str]] = []

    embedded = EMBEDDING.search(text)
    if embedded and rescue(text).startswith("proposizione") and not any(anchors(text[: embedded.end()]).values()):
        excluded.append({"tipo": "introduzione", "testo": text[: embedded.end()].strip()})
        text = text[embedded.end() :]

    if decisioni.VOTING_INTENTION.search(text):
        split = None
        for split in INTENTION_START.finditer(text):
            pass
        if split:
            head, tail = text[: split.start()], text[split.end() :]
            excluded.append({"tipo": "dichiarazione di voto (intenzione, non esito)", "testo": tail.strip()})
            clauses = [c for c in re.split(r";\s+|,\s+(?=perché\b)", head) if c.strip()]
            factual = [c for c in clauses if PAST_EVENT.search(c)]
            if factual:
                excluded += [{"tipo": "motivazione non fattuale", "testo": c.strip()} for c in clauses if c not in factual]
                text = ", ".join(re.sub(r"^(?:per queste ragioni, )?perché\s+", "", c.strip(), flags=re.I) for c in factual)
            else:
                text = head

    # "... l'umanità: due persone hanno perso la vita ed è una tragedia, ma ...": il fatto sta tra i due commenti.
    colon = re.split(r":\s+", text)
    if len(colon) == 2 and not anchors(colon[0])["quantita"] and not DATE.search(colon[0]) and not LEGAL.search(colon[0]):
        second = colon[1]
        cut = re.search(r",?\s+(?:ed|e) è una \w+|,\s+ma (?=non possiamo|non si può|dobbiamo|bisogna)", second)
        candidate = second[: cut.start()] if cut else ""
        if candidate and QUANTITY.search(candidate) and PAST_EVENT.search(candidate):
            excluded += [{"tipo": "commento", "testo": colon[0].strip()},
                         {"tipo": "commento", "testo": second[cut.start() :].strip(" ,")}]
            text = candidate

    return {"testo": text.strip(" ,;:"), "escluse": excluded, "modalita": modality_of(text, core)}


# --- Riferimenti risolti dal passaggio -------------------------------------------------------------

NOT_AN_ANTECEDENT = set(
    "aula momento anno mese paese modo caso senso punto sede stesso senatore governo parlamento periodo volta "
    "ragione ragioni motivo motivi tema cosa cose occasione giorno giorni legislatura nostro vostro tipo".split()
)
DEMONSTRATIVE_NOUN = re.compile(
    r"\b(?:quest[oaie]\s+|quest[’']|quell[oaie]\s+|quell[’']|quel\s+)"
    r"(?P<nome>[a-zà-ÿ]{4,}(?:\s+(?:di|del|della|dei|degli|delle)\s+[a-zà-ÿ]{4,})?)", re.I
)
PERSON_INTRODUCED = re.compile(
    r"\b(?:parlare (?:ancora )?di|parlo di|il caso di|la vicenda di|la storia di)\s+"
    r"(?P<nome>[A-ZÀ-Ü][\wà-ÿ’']+\s+[A-ZÀ-Ü][\wà-ÿ’']+)"
)


def resolve_references(core: str, previous: Sequence[tuple[str, list[int]]]) -> list[dict[str, Any]]:
    """Antecedenti ricavabili dalle frasi precedenti dello stesso intervento, con la frase che li dimostra.

    `previous`: (testo, pagine), dalla più lontana alla più vicina.
    """
    resolved: list[dict[str, Any]] = []
    for match in DEMONSTRATIVE_NOUN.finditer(core):
        noun = match.group("nome").lower()
        words = noun.split()
        if words[0] in NOT_AN_ANTECEDENT:
            continue
        # "quella proposta di rinvio": prima l'intero sintagma, poi il solo nome che il dimostrativo indica.
        options = list(dict.fromkeys([noun, words[0]]))
        for head in options:
            found = None
            for sentence, pages in reversed(previous):
                for hit in re.finditer(rf"\b{re.escape(head)}\b", sentence, re.I):
                    before = sentence[max(0, hit.start() - 12) : hit.start()]
                    after = re.split(r"(?<=\w)[.;:!?]|\s+\(Applausi", sentence[hit.start() :])[0]
                    # Deve dire qualcosa in più del solo nome, e non essere a sua volta "quell'ordine".
                    if re.search(r"(?:quest|quell|quel)\w*['’ ]\s*$", before, re.I) or len(after.split()) <= len(head.split()) + 1:
                        continue
                    found = {"riferimento": match.group(0), "testo": cut_words(after, 130), "frase": sentence,
                             "pagine": list(pages)}
                    break
                if found:
                    break
            if found:
                resolved.append(found)
                break
    if not _names(core) and not LEGAL.search(core):
        for sentence, pages in reversed(previous):
            introduced = PERSON_INTRODUCED.search(sentence)
            if introduced:
                if introduced.group("nome").split()[-1].lower() not in core.lower():
                    resolved.append({"riferimento": "soggetto dell'intervento", "testo": introduced.group("nome"),
                                     "frase": sentence, "pagine": list(pages)})
                break
    return resolved


# --- Query compatte: si toglie il superfluo, non ciò che identifica ----------------------------------

DANGLING = set(
    "il lo la i gli le un uno una di a da in con su per tra fra e ed o ma che chi cui del dello della dei degli delle "
    "al allo alla ai agli alle dal dallo dalla dai dagli dalle nel nello nella nei negli nelle sul sullo sulla sui "
    "sugli sulle dell dall nell sull all più meno non è sono soltanto solo anche".split()
)


def cut_words(text: str, limit: int) -> str:
    """Taglio su confine di parola che non finisce su una parola in attesa del seguito."""
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= limit:
        return text
    words = text[: limit + 1].rsplit(" ", 1)[0].split()
    while len(words) > 1 and re.split(r"[’']", words[-1].lower().strip(",;:–-("))[-1] in DANGLING | {""}:
        words.pop()
    return " ".join(words).rstrip(" ,;:-–—(")


def official_title_compact(text: str) -> str:
    """«Conversione in legge[...] del decreto-legge X, recante misure urgenti per Y» -> "conversione decreto-legge X: Y".
    Restano estremi e argomento; cadono le formule uguali per tutti i decreti.
    """
    return re.sub(
        r"[«“\"]?\bconversione in legge(?:,? con modificazioni,?)? del (decreto-legge [^,]{4,40},? n\.\s*\d+),?\s*"
        r"recante\s+(?:disposizioni|misure)(?:\s+urgenti)?(?:\s+(?:in materia di|per la|per il|per le|per l['’]|per|"
        r"concernenti))?\s*",
        r"conversione \1: ", text, flags=re.I,
    )


def compact_statement(text: str) -> str:
    """Toglie vocativi, formule di apertura e didascalie, senza toccare ciò che descrive il fatto."""
    text = official_title_compact(text)
    for pattern, replacement in (
        (r"\((?:Applausi|Commenti|Brusio|Proteste)[^)]*\)", " "),
        (r"\b(?:signora?|signor) presidente\b[,.:]?", " "),
        (r"\b(?:(?:care|cari) )?(?:onorevoli )?(?:colleghe e (?:cari )?colleghi|colleghi e colleghe|colleghi|"
         r"senatrici|senatori)(?=\s*[,.:])[,.:]?", " "),
        (r"\bcare colleghe e cari colleghi\b[,.:]?", " "),
        (r"^\s*comunico(?: altresì)?(?:,)? che,?\s*", ""),
        (r"\bil seguente disegno di legge:?", "il disegno di legge:"),
        (r"^\s*(?:desidero|vorrei|voglio) portare all['’]attenzione dell['’]Assemblea\s+", ""),
        (r"^\s*(?:torno in quest['’]Aula per parlare di|ho chiesto la parola perché)\s+", ""),
        (r"\buna vera e propria\b", "una"),
        (r"[«»“”\"]", " "),
    ):
        text = re.sub(pattern, replacement, text, flags=re.I)
    text = re.sub(r"\s+([,;:.)])", r"\1", re.sub(r"\s+", " ", text))
    return re.sub(r"^(?:[,;:.\s]|e\s+(?=in data))+|[,;:.\s]+$", "", text)


# "programma Scuole aperte", "struttura di missione Casa Italia": il nome proprio dopo il sostantivo che lo introduce,
# anche quando comincia con una parola che altrove è generica.
NAMED_ENTITY = re.compile(
    r"\b(?i:struttura di missione|unità di missione|programma|piano|progetto|operazione|fondo|iniziativa|"
    r"osservatorio|piattaforma)\s+[«“\"]?(?P<nome>[A-ZÀ-Ü][\wà-ÿ’'-]+(?:\s+(?!(?:che|per|con|del|della|dei|delle|"
    r"di|da|in|su|tra|fra|non|sia|sarà|era|è|ha|hanno)\b)[\wà-ÿ’'-]+)?)"
)


def identifying_spans(text: str) -> list[str]:
    found = anchors(text)
    return list(dict.fromkeys(
        found["norme"] + found["quantita"] + found["date"] + found["persone"] + found["enti"] + found["nomi_propri"]
        + [m.group("nome") for m in NAMED_ENTITY.finditer(text)]
    ))


LONG_SEGMENT_BREAK = re.compile(
    r"\s+(?=(?:di quanto|in merito|circa|affinché|in modo che|perché|con riguardo|e che|dato che|poiché|mentre|su cui|"
    r"ad? [a-zà-ÿ]{3,}(?:are|ere|ire))\b)"
)


def _weight(part: str) -> int:
    """Quanto un segmento serve a identificare il fatto."""
    found = anchors(" " + part)
    return 4 * bool(found["norme"]) + 3 * bool(found["quantita"]) + 3 * bool(found["persone"]) + \
        2 * bool(DATE.search(part)) + 2 * bool(found["enti"]) + min(len(proper_words("a " + part)), 3)


def _beginning_and_details(text: str, parts: list[str], limit: int, budget: int) -> str:
    """L'inizio contiguo della frase (di norma soggetto e azione) e, in `budget` caratteri, i segmenti successivi
    che identificano il fatto e che il solo inizio lascerebbe fuori.
    """
    offsets, position = [], 0
    for part in parts:
        position = text.index(part, position)
        offsets.append(position)
        position += len(part)
    reach = len(cut_words(text, max(limit - budget, 1)))
    later = [i for i, part in enumerate(parts) if offsets[i] + len(part) > reach and _weight(part)]
    tail: list[int] = []
    used = 0
    for index in sorted(later, key=lambda i: (-_weight(parts[i]), i)):
        if used + len(parts[index]) + 1 <= budget:
            tail.append(index)
            used += len(parts[index]) + 1
    tail.sort()
    head = cut_words(text, limit - used)
    if tail and len(head) > offsets[tail[0]]:
        head = text[: offsets[tail[0]]].rstrip()
    return " ".join([head, *(parts[i] for i in tail)])


def _segments(parts: list[str], limit: int, by_density: bool) -> str:
    """Ripiego: segmenti interi in ordine di peso (o di peso per carattere), poi rimessi in ordine."""
    weights = []
    for position, part in enumerate(parts):
        weight = _weight(part) + (3 if position == 0 else 0)
        weights.append((weight / max(len(part), 40) if by_density else weight, position))
    kept: set[int] = set()
    used = 0
    for _, position in sorted(weights, key=lambda item: (-item[0], item[1])):
        if used + len(parts[position]) + 1 <= limit:
            kept.add(position)
            used += len(parts[position]) + 1
    return " ".join(parts[i] for i in sorted(kept))


def compress(text: str, limit: int) -> tuple[str, list[str]]:
    """Testo entro il limite senza riscriverlo; restituisce anche gli elementi identificativi rimasti fuori.

    Si parte dall'inizio contiguo della frase, aggiungendo i segmenti finali con identificativi, quantità, date
    e nomi. La scelta di segmenti sparsi vale solo se perde meno elementi, perché può lasciare fuori il predicato.
    """
    text = compact_statement(text)
    if len(text) <= limit:
        return text, []
    plain = [p for p in re.split(r"(?<=[,;:])\s+|\s+(?=[–—] )|\s+(?=\([SC]\.)", text) if p.strip()]
    # Un tratto lunghissimo senza punteggiatura si può dividere prima di un connettivo, per non perderlo tutto.
    fine = [piece for part in plain
            for piece in (LONG_SEGMENT_BREAK.split(part) if len(part) > 100 else [part]) if piece.strip()]
    spans = identifying_spans(" " + text)
    attempts = [_beginning_and_details(text, parts, limit, limit * share // 100)
                for share in (0, 25, 45, 60) for parts in (plain, fine)]
    attempts += [_segments(plain, limit, False), _segments(fine, limit, False), _segments(fine, limit, True)]
    best: tuple[str, list[str]] | None = None
    # A parità di elementi persi vale il primo tentativo, quello con l'inizio contiguo più lungo.
    for attempt in attempts:
        words = (attempt or cut_words(text, limit)).rstrip(" ,;:–—").split()
        while len(words) > 1 and words[-1].lower().strip(",;:") in DANGLING:
            words.pop()
        result = " ".join(words).rstrip(" ,;:–—")
        lost = [span for span in spans if span not in result]
        if len(result) <= limit and (best is None or len(lost) < len(best[1])):
            best = (result, lost)
    return best or (cut_words(text, limit), spans)


# --- Elenchi di persone ----------------------------------------------------------------------------

NAME = r"[A-ZÀ-Ü][\wà-ÿ’'-]+(?:\s+(?:[A-ZÀ-Ü][\wà-ÿ’'-]+|de|di|della|del))+"
ENTRY = re.compile(rf"^\s*(?P<nome>{NAME})\s*,\s*(?P<resto>.+)$", re.S)
SECOND_PERSON = re.compile(rf",?\s+(?:e|ed)\s+(?={NAME}\s*,\s*\d{{1,3}}\s+anni)")
PLACE = re.compile(r",\s*(?=(?:a|ad|in|nel|nella)\s+[A-ZÀ-Ü])")
NOT_PLACES = {"san", "santa", "sant", "santo", "italia"}


def person_list(core: str) -> tuple[str, list[dict[str, Any]]]:
    """(premessa, voci) di un elenco "Nome Cognome, attributi; ..." di almeno tre persone; altrimenti ("", []).

    Due persone nello stesso tratto ("X, 24 anni, e Y, 39 anni, a Z") sono due voci con il luogo in comune.
    """
    parts = [part for part in (core or "").split(";") if part.strip()]
    if len(parts) < 3:
        return "", []
    preamble = ""
    if ":" in parts[0]:
        preamble, parts[0] = parts[0].rsplit(":", 1)
    entries: list[dict[str, Any]] = []
    recognised = 0
    for part in parts:
        pieces = SECOND_PERSON.split(part.strip().rstrip("."))
        matches = [ENTRY.match(piece.strip()) for piece in pieces]
        if not all(matches):
            continue
        recognised += 1
        group = []
        for piece, match in zip(pieces, matches):
            group.append({"testo": piece.strip().rstrip(".,"), "nome": match.group("nome"),
                          "resto": match.group("resto").strip().rstrip(".,"), "luogo_condiviso": ""})
        if len(group) > 1:
            last = PLACE.search(group[-1]["resto"])
            shared = group[-1]["resto"][last.end() :] if last else ""
            if shared and all(not PLACE.search(item["resto"]) for item in group[:-1]):
                for item in group[:-1]:
                    item["luogo_condiviso"] = shared
        entries.extend(group)
    if len(entries) < 3 or recognised < max(3, 0.8 * len(parts)):
        return "", []
    for number, entry in enumerate(entries, start=1):
        attributes = f"{entry['resto']}, {entry['luogo_condiviso']}" if entry["luogo_condiviso"] else entry["resto"]
        entry["numero"] = number
        entry["attributi"] = attributes
        entry["luoghi"] = [
            word for word in re.findall(r"[A-ZÀ-Ü][a-zà-ÿ]+", attributes)
            if word.lower() not in GENERIC_NAMES | NOT_PLACES
        ]
    return preamble.strip(), entries


def entry_query_text(entry: dict[str, Any]) -> str:
    return re.sub(r"\s+", " ", f"{entry['nome']}, {entry['attributi']}").strip()


def list_topic(preamble: str, context_sentences: Iterable[str]) -> str:
    """L'accaduto comune alle voci (con il periodo, se il testo lo dice), senza la cornice."""
    context = " ".join(context_sentences)
    context = re.sub(r"\b(?:gli organi di stampa|i giornali|le agenzie di stampa)\s+(?:hanno\s+)?riport\w+,?\s*", "", context, flags=re.I)
    context = re.sub(r"\bancora notizie (?:di|su)\s+", "", context, flags=re.I)
    context = compact_statement(re.sub(r"^.*?(?=\bnel periodo\b)", "", context, flags=re.I))
    return " ".join(part for part in (preamble.strip(" :"), cut_words(context, 110)) if part)


def names_in_query(entry: dict[str, Any], query: str) -> bool:
    return bool(re.search(rf"(?<!\w){re.escape(entry['nome'])}(?!\w)", query or "", re.I))


def plan_list_queries(
    entries: list[dict[str, Any]], topic: str, executed: Iterable[str], slots: int, limit: int, preferred: int = 3
) -> tuple[list[tuple[list[int], str]], list[int]]:
    """Query per le voci non ancora cercate: ([(numeri delle voci, query)], numeri che non entrano nel limite).

    Le voci già nominate in una ricerca eseguita non si ripetono. Ogni query porta l'accaduto comune.
    """
    executed = list(executed)
    remaining = [e for e in entries if not any(names_in_query(e, q) for q in executed)]
    if not remaining or slots <= 0:
        return [], [e["numero"] for e in remaining]
    per_query = max(preferred, math.ceil(len(remaining) / slots))
    groups: list[tuple[list[int], str]] = []
    index = 0
    while index < len(remaining) and len(groups) < slots:
        chosen: list[dict[str, Any]] = []
        while index < len(remaining) and len(chosen) < per_query:
            candidate = "; ".join(entry_query_text(e) for e in [*chosen, remaining[index]])
            if len(candidate) + len(topic) + 3 > limit and chosen:
                break
            chosen.append(remaining[index])
            index += 1
        text = "; ".join(entry_query_text(e) for e in chosen)
        query = f"{text} — {topic}" if topic else text
        groups.append(([e["numero"] for e in chosen], cut_words(query, limit)))
    # Una voce il cui nome non entra nella query non conta come cercata.
    planned = {n for numbers, query in groups for n in numbers if names_in_query(entries[n - 1], query)}
    return groups, [e["numero"] for e in remaining if e["numero"] not in planned]
