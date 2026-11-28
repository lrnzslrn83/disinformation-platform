"""Che cosa deve documentare una fonte per un'affermazione, e se un brano lo collega davvero.

Regole sul testo, valide per qualsiasi seduta o registrazione. Quando un collegamento non è chiaro non viene scelto:
l'ambiguità resta scritta e il confronto torna a quello sulle parole della frase.

Il "quadro" di un'affermazione contiene, quando il testo li permette:
- il riferimento risolto: «l'ha fatto» -> l'unico antecedente «eliminare il bollo auto»;
- il soggetto: chi, secondo il claim, compie o propone l'azione (non chi pronuncia la frase);
- una quantità di persone senza cifra: «sono migliaia i lavoratori che lasciano le fabbriche».
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Iterable

# Famiglie di azioni: verbo e nome della stessa cosa. Servono a riconoscere "ha abolito" e "l'abolizione".
ACTION_FAMILIES = {
    "abolire": r"abol\w+|elimin\w+|cancell\w+|soppri\w+|soppress\w+|abrog\w+|tolt[oaie]|toglie\w*|togliere|azzer\w+",
    "introdurre": r"introd\w+|istitu(?:ire|isc\w+|it[oaie]|zione)",
    "approvare": r"approv\w+|varat[oaie]|varare|vara|varano|adott\w+|adozion\w+",
    "proporre": r"propon\w+|proporr?\w+|propost[oaie]|presenta|presentano|presentat[oaie]|presentare|deposita\w+",
    "aumentare": r"aument\w+|increment\w+|rincar\w+|cresce|crescono|cresciut[oaie]|crescita",
    "ridurre": r"riduc\w+|ridott[oaie]|ridurre|riduzion[ei]|diminu\w+|abbass\w+|tagliat[oaie]|tagliare|tagliano|taglio|tagli",
    "lasciare": r"abbandon\w+|lasciano|lasciare|lasciarono|lasciat[oaie]|fugg\w+|fuga|esod[oi]|emigr\w+|spopolament\w+",
    "stanziare": r"stanzi\w+|finanzi(?:a|ano|are|at[oaie])|destina(?:no|re|t[oaie])?",
    "chiudere": r"chiud\w+|chius\w+",
    "aprire": r"apre|aprono|aprire|apert[oaie]|apertur[ae]|inaugur\w+",
}
FAMILY_PATTERNS = {name: re.compile(rf"\b(?:{pattern})\b") for name, pattern in ACTION_FAMILIES.items()}
# Verbi con cui un testo dice chi compie o propone qualcosa. I verbi di semplice resoconto (dire, criticare) no.
DOING = re.compile(
    r"\b(?:" + "|".join(ACTION_FAMILIES[name] for name in
                        ("abolire", "introdurre", "approvare", "proporre", "stanziare", "chiudere", "aprire"))
    + r"|annunci\w+|predispo\w+|esamin\w+|lanci(?:a|ano|at[oaie]|are)|promuov\w+|promoss[oaie]|chiede|chiedono|"
      r"chiest[oaie]|vuole|vogliono|vorrebbe\w*|punta|puntano|firma(?:no|t[oaie])?|decide|decidono|deciso)\b"
)
PARTICIPLE = re.compile(r"(?:at|it|ut|ss|st|tt|olt|ott|is)[oaie]$")
AUXILIARY = re.compile(r"\b(?:ha|hanno|aveva|avevano|avrebbe|avrebbero|abbiamo|ho)\b", re.I)
PROPOSING = re.compile(rf"\b(?:{ACTION_FAMILIES['proporre']}|annunci\w+|chiede|chiedono|vuole|vogliono|vorrebbe\w*)\b")
# Un'azione solo promessa, ipotizzata, richiesta o negata non è un'azione compiuta.
UNREALIZED_BEFORE = re.compile(
    r"\b(?:promi(?:se|sero)|promett\w+|promess[oaie]|propon\w+|propost[oaie]|ipotizz\w+|chied\w+|chiest[oaie]|"
    r"vorrebbe\w*|vuole|vogliono|intende\w*|punta\w* (?:a|ad)|impegna\w* (?:a|ad)|rinvi\w+|per (?:evitare|chiedere)|"
    r"non (?:ha |hanno |è |sono |verr[aà] |sar[aà] )?(?:mai )?(?:stat[oaie] )?)\b[^.;:]{0,60}$"
)
UNREALIZED_AFTER = re.compile(r"^[^.;:]{0,40}?\b(?:senza (?:mai )?realizzar\w+|mai (?:realizzat|attuat)\w+|non (?:è stat|fu) )")

GOVERNMENT = r"\b(?:governo|esecutivo|consiglio dei ministri|palazzo chigi)\b"
CAP = r"[A-ZÀ-Ü][\wà-ÿ’'\-]*"
NAME = rf"{CAP}(?:(?:\s+(?:e|di|del|della|dei|delle|per)\s+|\s+d[’']|\s+)(?:{CAP}|\d+\s+{CAP}))*"
INSTITUTION = (
    r"(?:[Gg]overno|[Ee]secutivo|[Cc]onsiglio dei [Mm]inistri|[Pp]alazzo Chigi|"
    rf"[Mm]inistero(?:\s+(?:del(?:la|lo|l[’'])?|per)\s*{CAP}(?:\s+e\s+(?:del(?:la|lo|l[’'])?\s*)?{CAP}(?:\s+{CAP})?)?)?|"
    rf"[Rr]egione\s+(?:{NAME})|[Cc]omune di\s+(?:{NAME})|[Cc]ommissione [Ee]uropea|[Pp]arlamento)"
)
INSTITUTION_ENTITY = re.compile(rf"(?<![\w])(?:{INSTITUTION})")
NAME_ENTITY = re.compile(rf"(?<![\w’']){NAME}")
# Parole con la maiuscola che a inizio frase non sono un nome.
LEADING = set(
    """il la lo i gli le l un una uno sono per questo questa quello quella quindi però ma e in con nel nella alla al
    già non anche poi siamo è si dal dalla da di secondo infatti inoltre dopo ora oggi ieri intanto così se che ecco
    mentre quando come noi voi loro anzi dunque invece solo tutti tutte ogni quale quali chi qui lì mai sul sulla
    tra fra a ad""".split()
)
GAP = re.compile(
    r"^[\s,]*(?:(?:di\s+)?(?:lunedì|martedì|mercoledì|giovedì|venerdì|sabato|domenica)?\s*(?:\d{1,2}[°º]?\s+\w+\s*)?)?"
    r"(?:(?:ha|hanno|aveva|avevano|avrebbe|avrebbero|lo|la|li|le|ne|si|non|poi|già|anche|oggi|ieri|invece|ora|"
    r"inoltre|\w+mente)\s+){0,4}$", re.I,
)
# Fra participio e autore stanno solo locuzioni note: parole qualsiasi legherebbero «approvato il piano criticato da X».
ADVERBIAL = (r"(?:ieri|oggi|già|poi|infine|definitivamente|ufficialmente|in (?:prima|seconda|terza) lettura|"
             r"in via definitiva|in via preliminare|all[’']unanimità|a (?:larga )?maggioranza|nei giorni scorsi|"
             r"la scorsa settimana)")
PASSIVE_AGENT = re.compile(rf"^(?:\s+{ADVERBIAL}){{0,3}}\s+(?:dal(?:la|lo|l[’'])?\s*|dai\s+|dagli\s+|dalle\s+|da\s+)"
                           rf"((?:{INSTITUTION}|{NAME}))")
NOMINAL_AGENT = re.compile(
    rf"\b(?:[Pp]roposta|[Pp]iano|[Pp]rogetto|[Ii]niziativa|[Mm]isura|[Pp]rogramma)\b(?:\s+[a-zà-ÿ]+){{0,4}}?"
    rf"\s+(?:del(?:la|l[’'])?\s*|di\s+)((?:{INSTITUTION}|{NAME}))"
)
PRO_VERB = re.compile(
    r"\b(?:(?:l[’']\s?|lo\s+)(?:ha|hanno|abbiamo|ho|avete|aveva|avevano)\s+(?:(?:\w+mente|già|poi|mai|anche)\s+)?fatto"
    r"|farlo)\b", re.I,
)
INFINITIVE_PHRASE = re.compile(
    r"\b(?:di|a|ad|vuole|voleva|volevano|vogliono|doveva|dovevano|poteva|potevano|vorrebbe)\s+"
    r"(?P<verbo>[a-zà-ÿ]{3,}(?:are|ere|ire|rre))\s+"
    r"(?P<oggetto>(?:(?:il|lo|la|i|gli|le|un|una|uno|questo|questa|quel|quella|tutt[oaie])\s+|l[’']\s?)"
    r"[^.,;:?!()]{3,60})", re.I,
)
PRIMACY = re.compile(
    r"\bper la prima volta\b[^.;]{0,60}|\b(?:il|la|è il|è la)\s+(?:primo|prima|unic[oa])\b[^.;]{0,80}|"
    r"\b(?:primo|prima|unic[oa])\b[^.;]{0,60}\bnella storia\b[^.;]{0,40}|\bmai (?:prima|nessun\w*)\b[^.;]{0,60}", re.I,
)
PEOPLE = (r"(?:italian[ie]|persone|individui|cittadin[ie]|lavorator[ie]|lavoratrici|famiglie|abitanti|student[ie]|"
          r"giovani|donne|uomini|stranier[ie]|immigrat[ie]|emigrat[ie]|pensionat[ie]|bambin[ie]|elettor[ie]|turisti)")
MAGNITUDE = re.compile(rf"\b(?P<scala>migliaia|milioni)\b(?:\s+(?:di|gli|le|i))?\s+(?P<chi>{PEOPLE})\b", re.I)
SCALE_FLOOR = {"migliaia": 1e3, "milioni": 1e6}
PEOPLE_FIGURE = re.compile(
    rf"(?:(?P<numero>\d+(?:[.,]\d+)*)\s*(?P<scala>mila|milion[ei])|(?P<parola>migliaia|milioni|centinaia di migliaia))"
    rf"\s+(?:di\s+)?{PEOPLE}\b|(?P<intero>\d{{1,3}}(?:\.\d{{3}})+)\s+{PEOPLE}\b", re.I,
)
LIMIT_DETAIL = re.compile(
    r"\b(?:fino a|non oltre|sotto (?:i|le)|inferior[ei] (?:a|agli|ai|alle)|superior[ei] (?:a|agli|ai|alle)|al massimo)\s+"
    r"\d[\d.,]*(?:\s*(?:%|per cento|[A-Za-zà-ÿ]+))?", re.I,
)
START_DETAIL = re.compile(
    r"\b(?:a partire (?:dal|da)|a decorrere (?:dal|da)|dal(?:l[’'])?|per il|entro (?:il|l[’'])|in vigore (?:dal|il))\s*"
    r"(?:\d{1,2}[°º]?\s+[a-z]+\s+)?(?:19|20)\d\d\b", re.I,
)


def fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.replace("’", "'"))
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


def family_of(word: str) -> str:
    lowered = word.lower()
    return next((name for name, pattern in FAMILY_PATTERNS.items() if pattern.fullmatch(lowered)), "")


def object_words(text: str) -> list[str]:
    """Le parole che identificano un oggetto: senza articoli, preposizioni, azioni e riempitivi."""
    skip = LEADING | set("delle degli dei dello dell nelle negli nei nello nell sulle sugli sui sullo alle agli allo "
                         "dalle dagli dai dallo sua suo suoi sue loro nostro nostra tutto tutta tutti tutte essere stato stata nuovo nuova "
                         "proprio propria buona buono idea cosa parte circa complessivo complessiva poi più meno".split())
    words = []
    for word in re.findall(r"[a-zà-ÿ]{3,}", text.lower()):
        plain = fold(word)
        if word not in skip and not family_of(word) and plain not in words:
            words.append(plain)
    return words


def _stem(word: str) -> str:
    return word[:-1] if len(word) >= 4 and word[-1] in "aeiou" else word


def hits(words: Iterable[str], text: str) -> list[str]:
    present = {_stem(w) for w in re.findall(r"[a-z]+", fold(text))}
    return [word for word in words if _stem(word) in present]


# Da soli indicano una categoria, non qualcuno: «diversi Gruppi», «la Camera» in un inciso, «il partito».
COLLECTIVE = set(
    """gruppo gruppi camera camere senato parlamento assemblea commissione commissioni aula collega colleghi presidente
    ministro ministri partito partiti movimento regione regioni comune comuni stato paese italia europa repubblica
    maggioranza opposizione associazione associazioni ente enti comitato comitati sindacati imprese""".split()
)
INDEFINITE = re.compile(r"\b(?:diversi|diverse|alcuni|alcune|molti|molte|vari|varie|numerosi|numerose|tanti|tante|certi|"
                        r"certe|altri|altre|qualche)\s+$", re.I)
OBJECT_START = re.compile(
    r"^\s*(?:(?:il|lo|la|i|gli|le|un|uno|una|questo|questa|questi|queste|quel|quella|nuovi|nuove|oltre|circa|quasi)\b|"
    r"[lL][’']|un[’']|\d)", re.I,
)
PASSIVE_AUXILIARY = re.compile(r"\b(?:è|sono|stat[oaie]|viene|vengono|venne|fu|furono|sarà|saranno)\s+(?:\w+\s+){0,2}$", re.I)


def identifiable(name: str, before: str) -> bool:
    """Il soggetto indica qualcuno di preciso? Il Governo sì; un nome collettivo da solo o «diversi X» no."""
    words = [fold(word) for word in name.split()]
    if is_government(name):
        return True
    indefinite = INDEFINITE.search(before) or INDEFINITE.match(name.split()[0] + " ")  # anche a inizio frase
    return not indefinite and not (len(words) == 1 and words[0] in COLLECTIVE)


def _trim_name(name: str) -> str:
    parts = name.split()
    while parts and fold(re.sub(r"^[Ll][’']", "", parts[0])) in {fold(w) for w in LEADING}:
        parts = parts[1:]
    return re.sub(r"^[Ll][’']", "", " ".join(parts)).strip(" '’")


def _entities(text: str) -> list[tuple[int, int, str]]:
    # Prima le istituzioni: «Il Consiglio dei ministri» non deve fermarsi a «Il Consiglio».
    found = [(m.start(), m.end(), m.group(0)) for m in INSTITUTION_ENTITY.finditer(text)]
    for match in NAME_ENTITY.finditer(text):
        name = _trim_name(match.group(0))
        start = match.end() - len(name)
        if len(name) > 2 and not any(start < right and match.end() > left for left, right, _ in found):
            found.append((start, match.end(), name))
    return sorted(found)


def agent_mentions(sentence: str) -> list[dict[str, Any]]:
    """Chi, in questa frase, compie o propone qualcosa: costruzioni attive, passive e «il piano del Governo»."""
    found: list[dict[str, Any]] = []
    lowered = fold(sentence) if len(fold(sentence)) == len(sentence) else sentence.lower()
    entities = _entities(sentence)
    for verb in DOING.finditer(lowered):
        before = [e for e in entities if e[1] <= verb.start()]
        if before:
            start, end, name = before[-1]
            gap = sentence[end : verb.start()]
            # «Piano per il Clima, predisposto dal Ministero»: un participio senza ausiliare non è un verbo attivo.
            bare_participle = PARTICIPLE.search(verb.group(0)) and not AUXILIARY.search(gap)
            if len(gap) <= 60 and GAP.match(gap) and not bare_participle:
                found.append({"nome": name, "verbo": sentence[verb.start() : verb.end()], "modo": "attivo",
                              "inizio": start, "fine_verbo": verb.end()})
        passive = PASSIVE_AGENT.match(sentence[verb.end() :])
        if passive:
            found.append({"nome": _trim_name(passive.group(1)), "verbo": sentence[verb.start() : verb.end()],
                          "modo": "passivo", "inizio": verb.start(), "fine_verbo": verb.end()})
    for nominal in NOMINAL_AGENT.finditer(sentence):
        found.append({"nome": _trim_name(nominal.group(1)), "verbo": "", "modo": "nominale",
                      "inizio": nominal.start(), "fine_verbo": nominal.end()})
    return [item for item in found if len(item["nome"]) > 2]


def is_government(name: str) -> bool:
    return bool(re.fullmatch(r"(?:il |lo )?(?:governo|esecutivo|consiglio dei ministri|palazzo chigi)", fold(name)))


def aliases(name: str, text: str) -> set[str]:
    """Il nome e le sole sigle o forme estese che il TESTO permette di identificare."""
    forms = {name}
    folded_name = fold(name)
    for long_form, short in re.findall(rf"({NAME})\s*\(\s*([A-ZÀ-Ü][A-Za-z]{{1,9}})\s*\)", text):
        if folded_name == fold(short):
            forms.add(_trim_name(long_form))
        elif folded_name in fold(long_form):
            forms.add(short)
    for short, long_form in re.findall(rf"\b([A-Z]{{2,10}})\b\s*\(\s*({NAME})\s*\)", text):
        if folded_name == fold(short):
            forms.add(_trim_name(long_form))
        elif folded_name in fold(long_form):
            forms.add(short)
    initials = "".join(word[0] for word in name.split() if word[:1].isupper())
    # Le sole iniziali valgono se il documento contiene sia la sigla sia il nome per esteso.
    if len(initials) >= 3 and re.search(rf"\b{initials}\b", text) and folded_name in fold(text):
        forms.add(initials)
    return forms


def names_in(forms: Iterable[str], text: str) -> str:
    """La forma del soggetto presente nel testo ('' se nessuna). Le sigle si confrontano come parole maiuscole."""
    for form in sorted(forms, key=len, reverse=True):
        if form.isupper() and len(form) <= 10:
            if re.search(rf"\b{re.escape(form)}\b", text):
                return form
        elif re.search(rf"\b{re.escape(fold(form))}\b", fold(text)):
            return form
    return ""


def same_agent(wanted: dict[str, Any], found: str, forms: Iterable[str]) -> bool:
    if wanted["governo"]:
        return is_government(found)
    return bool(names_in(forms, found))


# --- Il quadro del claim ---------------------------------------------------------------------------

def _antecedents(core: str, context: list[str], before: int) -> list[dict[str, str]]:
    """Le azioni (verbo e oggetto) che un «l'ha fatto» può richiamare: prima della ripresa, nella frase o prima."""
    found: dict[tuple[str, str], dict[str, str]] = {}
    for sentence in [*context, core[:before]]:
        for match in INFINITIVE_PHRASE.finditer(sentence):
            verb = match.group("verbo").lower()
            if verb in {"fare", "essere", "avere", "dire"}:
                continue
            target = match.group("oggetto").strip()
            words = object_words(target)
            if words:
                found[(family_of(verb) or verb, _stem(words[0]))] = {
                    "azione": verb, "oggetto": target, "frase": sentence.strip()}
    return list(found.values())


def build_frame(fact: dict[str, Any]) -> dict[str, Any]:
    core = str(fact.get("nucleo") or "").strip()
    context = [str(sentence) for sentence in fact.get("contesto") or []]
    frame: dict[str, Any] = {
        "riferimento": None, "ambiguo": [], "soggetto": None, "azione": "", "oggetto": [], "oggetto_testo": "",
        "grandezza": None, "primato": "", "compiuta": False, "percorso": "",
    }
    primacy = PRIMACY.search(core)
    if primacy:  # fino alla fine della parola
        end = re.compile(r"\w*").match(core, primacy.end()).end()
        frame["primato"] = core[primacy.start() : end].strip(" ,")

    pro = PRO_VERB.search(core)
    if pro:
        options = _antecedents(core, context, pro.start())
        if len(options) == 1:
            option = options[0]
            words = object_words(option["oggetto"])
            if family_of(option["azione"]) and words:
                frame.update(
                    riferimento={"espressione": pro.group(0), **option}, azione=family_of(option["azione"]),
                    oggetto=words, oggetto_testo=option["oggetto"], percorso="riferimento",
                    compiuta=not pro.group(0).lower().startswith("farlo"))
        elif len(options) > 1:
            frame["ambiguo"] = [f"{o['azione']} {o['oggetto']}" for o in options]

    # Il soggetto: prima nella frase stessa; se la frase non ne ha (ellittica, senza verbo), nel contesto.
    first_person = bool(re.search(r"\b(?:noi|abbiamo|proponiamo|vogliamo|chiediamo|ho|nostr[oaie])\b", core, re.I))
    # Ciò che sta fra parentesi, o un participio che qualifica un nome («il testo approvato da X»), non è l'azione
    # che il claim afferma.
    plain_core = re.sub(r"\([^()]*\)", " ", core)
    mentions = [
        m for m in agent_mentions(plain_core)
        if m["modo"] == "attivo" and identifiable(m["nome"], plain_core[: m["inizio"]])
        or m["modo"] == "passivo" and PASSIVE_AUXILIARY.search(plain_core[: m["inizio"]])
        and identifiable(plain_core[m["inizio"] :].split(" da", 1)[-1].strip() or m["nome"], "")
    ]
    government_in_core = re.search(
        r"\b(?:quest[oa]|il nostro|il primo|l'unico|è il primo)\s+(?:\w+\s+)?(?:governo|esecutivo)\b", fold(core))
    chosen = None
    if mentions:
        names = {fold(m["nome"]) for m in mentions}
        if len(names) == 1:
            m = mentions[0]
            if m["modo"] == "attivo":
                tail = re.split(r"[.;:]|,\s", plain_core[m["fine_verbo"] :])[0]
                tail = tail if OBJECT_START.match(tail) else ""  # l'oggetto segue il verbo, non una subordinata
            else:
                tail = plain_core[: m["inizio"]]
            chosen = {"nome": m["nome"], "verbo": m["verbo"], "origine": "frase principale", "frase": core, "oggetto": tail}
    elif government_in_core:
        chosen = {"nome": "Governo", "verbo": "", "origine": "frase principale", "frase": core, "oggetto": ""}
    elif not first_person and not re.search(
            r"\b(?:è|sono|era|erano|ha|hanno|sarà|saranno|fu|furono|viene|vengono|va|vanno|c'è)\b", core, re.I
    ) and not DOING.search(fold(core)):
        candidates: dict[str, dict[str, Any]] = {}
        for sentence in context:
            for m in agent_mentions(sentence):
                tail = re.split(r"[.;:?!]|,\s", sentence[m["fine_verbo"] :])[0]
                if m["modo"] == "attivo" and OBJECT_START.match(tail) and identifiable(m["nome"], sentence[: m["inizio"]]):
                    candidates[fold(m["nome"])] = {
                        "nome": m["nome"], "verbo": m["verbo"], "origine": "contesto", "frase": sentence.strip(),
                        "oggetto": tail}
        if len(candidates) == 1:
            chosen = next(iter(candidates.values()))
        elif len(candidates) > 1:
            frame["ambiguo"] += [f"soggetto: {c['nome']}" for c in candidates.values()]
    if chosen and not identifiable(chosen["nome"], ""):
        chosen = None
    if chosen:
        chosen["governo"] = is_government(chosen["nome"])
        frame["soggetto"] = chosen
        if not frame["riferimento"]:
            words = object_words(chosen["oggetto"])
            if chosen["origine"] == "contesto":  # la frase ellittica nomina a sua volta parti dell'oggetto
                words += [w for w in object_words(re.split(r",\s", core)[0]) if w not in words
                          and not re.fullmatch(r"(?:miliard\w*|milion\w*|mila|euro|cento)", w)]
            words = [w for w in words if not names_in({chosen["nome"]}, w)]
            verb_family = family_of(chosen["verbo"]) if chosen["verbo"] else ""
            if words and chosen["verbo"]:
                frame.update(azione=verb_family, oggetto=words, oggetto_testo=chosen["oggetto"].strip(),
                             percorso="soggetto", compiuta=not PROPOSING.search(fold(chosen["verbo"])))

    if not frame["percorso"]:
        main = re.split(r"[.;:]|,\s", core)[0]
        magnitude = MAGNITUDE.search(main)
        if magnitude and not re.search(r"\d", main):
            action = next(((family_of(w), w) for w in re.findall(r"[a-zà-ÿ]+", main[magnitude.end():].lower())
                           if family_of(w)), None)
            if action:
                words = [w for w in object_words(main[magnitude.end():]) if w != fold(action[1])]
                if words:
                    frame.update(grandezza={"scala": magnitude.group("scala").lower(), "chi": magnitude.group("chi"),
                                            "testo": magnitude.group(0)},
                                 azione=action[0], oggetto=words, oggetto_testo=" ".join(words), percorso="grandezza")
    return frame


def describe(frame: dict[str, Any], speaker: str = "") -> list[str]:
    """Righe leggibili: finiscono fra gli elementi dell'evidenza, per chi revisiona."""
    lines = []
    if frame["riferimento"]:
        ref = frame["riferimento"]
        lines.append(f"riferimento «{ref['espressione']}» = {ref['azione']} {ref['oggetto']} (dalla frase: «{ref['frase'][:160]}»)")
    if frame["soggetto"]:
        who = frame["soggetto"]
        spoken = f"; chi pronuncia la frase è {speaker}" if speaker and fold(speaker) not in fold(who["nome"]) else ""
        lines.append(f"soggetto secondo il claim: {who['nome']} (dalla {'frase principale' if who['origine'] == 'frase principale' else 'frase di contesto'}){spoken}")
    if frame["grandezza"]:
        lines.append(f"quantità di persone senza cifra: {frame['grandezza']['testo']}")
    if frame["ambiguo"]:
        lines.append("ambiguità conservata: " + " | ".join(frame["ambiguo"]))
    return lines


# --- Collegamento fra brano e fatto ----------------------------------------------------------------

def _realized(sentence: str, action: re.Match) -> bool:
    text = fold(sentence)
    return not (UNREALIZED_BEFORE.search(text[: action.start()]) or UNREALIZED_AFTER.search(text[action.end():]))


def details(passage: str) -> list[str]:
    found = []
    limits = list(dict.fromkeys(m.group(0) for m in LIMIT_DETAIL.finditer(passage)))
    starts = list(dict.fromkeys(m.group(0) for m in START_DETAIL.finditer(passage)))
    if limits:
        found.append("limite indicato nel brano: " + "; ".join(limits[:3]))
    if starts:
        found.append("decorrenza o termine indicati nel brano: " + "; ".join(starts[:3]))
    return found


def link(sentences: list[str], frame: dict[str, Any], whole_text: str) -> list[dict[str, Any]]:
    """Per ogni frase che tocca il fatto dice se lo collega: collegato, incompatibile, non_compiuto o debole.

    Restituisce voci {indice, stato, prima, dopo, motivo, note}; l'intervallo [prima, dopo] contiene il collegamento.
    """
    found: list[dict[str, Any]] = []
    wanted = frame["oggetto"]
    subject = frame["soggetto"]
    forms = aliases(subject["nome"], whole_text) if subject and not subject["governo"] else set()
    family = FAMILY_PATTERNS.get(frame["azione"])
    need = (len(wanted) * 2 + 2) // 3 if frame["percorso"] == "riferimento" else min(2, len(wanted))

    def around(index: int, reach: int) -> str:
        return " ".join(sentences[max(0, index - reach) : index + reach + 1])

    for index, sentence in enumerate(sentences):
        plain = fold(sentence)
        item = {"indice": index, "prima": index, "dopo": index, "motivo": "", "note": []}
        if frame["percorso"] == "grandezza":
            action = family.search(plain) if family else None
            figure = None
            floor = SCALE_FLOOR[frame["grandezza"]["scala"]]
            for match in PEOPLE_FIGURE.finditer(sentence):
                if match.group("numero"):
                    value = float(match.group("numero").replace(".", "").replace(",", "."))
                    value *= 1e3 if match.group("scala").lower() == "mila" else 1e6
                elif match.group("intero"):
                    value = float(match.group("intero").replace(".", ""))
                else:
                    value = 1e6 if match.group("parola").lower() == "milioni" else 1e3
                if value >= floor:
                    figure = match.group(0)
                    break
            if not action or not figure:
                continue
            near = [i for i in range(max(0, index - 2), min(len(sentences), index + 3)) if hits(wanted, sentences[i])]
            if not near:
                continue
            closest = min(near, key=lambda i: abs(i - index))
            item.update(stato="collegato", prima=min(closest, index), dopo=max(closest, index),
                        note=[f"persone e azione nella stessa frase: «{figure}», {action.group(0)}",
                              "oggetto vicino: " + ", ".join(hits(wanted, around(index, 2)))])
            found.append(item)
            continue

        matched = hits(wanted, sentence)
        if len(matched) < need:
            continue
        agents = agent_mentions(sentence)
        if frame["percorso"] == "riferimento":
            actions = list(family.finditer(plain))
            if not actions:
                continue
            if frame["compiuta"] and not any(_realized(sentence, action) for action in actions):
                item.update(stato="non_compiuto", motivo="il brano riporta l'azione come promessa, proposta, richiesta o negata")
                found.append(item)
                continue
            item["note"] = [f"azione e oggetto nella stessa frase: {actions[0].group(0)}; " + ", ".join(matched)]
            if subject and subject["governo"]:
                before = around(index, 1)
                if re.search(GOVERNMENT, fold(before)):
                    item["note"].append("soggetto: il governo è nominato nella frase o in quella vicina")
                    item["stato"] = "collegato"
                else:
                    others = [a["nome"] for a in agents if not is_government(a["nome"])]
                    if others:
                        item.update(stato="incompatibile",
                                    motivo=f"attribuzione: il brano attribuisce l'azione a «{others[0]}», non al Governo")
                    else:
                        item.update(stato="debole", note=item["note"] + ["soggetto: il brano non dice chi compie l'azione"])
            else:
                item["stato"] = "collegato"
            found.append(item)
            continue

        # percorso "soggetto"
        own = [a for a in agents if same_agent(subject, a["nome"], forms)]
        others = list(dict.fromkeys(a["nome"] for a in agents if not same_agent(subject, a["nome"], forms)))
        label = ", ".join(matched)
        nominal = not subject["governo"] and any(
            re.search(rf"\b{re.escape(_stem(word))}\w*(?:\s+\w+){{0,2}}?\s+(?:di|del|della|dell')\s*{re.escape(fold(form))}\b", plain)
            for word in matched for form in forms)
        if own or nominal:
            item.update(stato="collegato", note=[f"soggetto e oggetto collegati: {own[0]['nome'] if own else subject['nome']}; {label}"])
        elif others:
            item.update(stato="incompatibile", motivo=(
                f"attribuzione: il brano attribuisce l'oggetto ({label}) a «{others[0]}», non a «{subject['nome']}»"))
        else:
            nearby = around(index, 1)
            present = (re.search(GOVERNMENT, fold(nearby)) if subject["governo"] else names_in(forms, nearby))
            neighbours = [a["nome"] for i in (index - 1, index + 1) if 0 <= i < len(sentences)
                          for a in agent_mentions(sentences[i]) if not same_agent(subject, a["nome"], forms)]
            if present and not neighbours:
                item.update(stato="collegato", prima=max(0, index - 1), dopo=min(len(sentences) - 1, index + 1),
                            note=[f"soggetto nella frase vicina, senza altre attribuzioni; {label}"])
            elif neighbours and not present:
                item.update(stato="incompatibile", motivo=(
                    f"attribuzione: il passaggio sull'oggetto ({label}) parla di «{neighbours[0]}», non di «{subject['nome']}»"))
            else:
                item.update(stato="debole", note=[f"oggetto senza un soggetto identificabile: {label}"])
        found.append(item)
    return found
