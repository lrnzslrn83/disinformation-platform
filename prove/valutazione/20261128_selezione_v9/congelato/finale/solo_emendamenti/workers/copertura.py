"""Quale parte di un'affermazione è documentata dal brano scelto e quale resta da verificare.

Una parte è documentata solo se una frase del brano la mostra, e quella frase viene riportata. In caso di dubbio resta
aperta. Questo modulo non sceglie il brano e non decide se accettare la fonte.

- Contenuto: servono le parole in comune, i nomi propri della parte e, se la parte contiene un'azione di una delle
  famiglie note, quell'azione. Anche così non si stabilisce chi agisce. Se la parte cita numero o data di un atto, il brano deve riportarli: il
  titolo o un altro punto del documento non valgono.
- Anche il numero di un emendamento, articolo o comma deve stare nel brano, e vale per la parte che lo richiama con
  «su cui», «che» e simili.
- Riferimento («lo ha fatto», «farlo»): ciò a cui rimanda va mostrato dal brano; le parole attorno non lo provano.
- Attribuzione: se il claim dice che qualcuno ha compiuto o proposto qualcosa, resta aperta finché una frase del brano
  non fa di quel soggetto l'autore di quell'azione. Nominarlo, anche nella frase vicina, non basta. Se il testo del
  claim non permette di identificare il soggetto, nessun brano può chiuderla.
"""
from __future__ import annotations

import re
from typing import Any, Callable

from workers import fatto_cercato, voci
from workers.fatto_cercato import fold

MONTH_NAMES = r"(?:gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)"
# Tempi composti con «avere»: la forma dice che qualcuno ha fatto qualcosa, qualunque sia il verbo.
COMPOUND = re.compile(
    r"\b(?:ha|hanno|abbiamo|ho|avete|aveva|avevano|avrebbe|avrebbero)\s+(?:(?:\w+mente|già|poi|mai|anche|non|più)\s+)*"
    r"(?P<verbo>(?!avuto\b)[a-zà-ÿ]{2,}(?:at[oaie]|ut[oaie]|it[oaie]|ss[oaie]|st[oaie]|tt[oaie]|nt[oaie]|rs[oaie]|[aiou]s[oaie]|"
    r"es[oaie]|lt[oaie]|rt[oaie]))\b", re.I,
)
# Presente alla terza persona di chi propone o decide.
PRESENT = re.compile(
    r"\b(?P<verbo>propone|propongono|promette|promettono|annuncia|annunciano|vuole|vogliono|chiede|chiedono|approva|"
    r"approvano|stanzia|stanziano|introduce|introducono|abolisce|aboliscono|presenta|presentano)\b", re.I,
)
PROPOSAL_VERB = re.compile(r"\b(?:propon\w+|propost\w+|promett\w+|promes\w+|promis\w+|annunci\w+|vuole|vogliono|"
                           r"vorrebbe\w*|chied\w+|chiest\w+)", re.I)
# «È stato questo Governo a mettere fine a...»: attribuzione esplicita.
CLEFT = re.compile(
    r"\b(?:è|sono|era|fu)\s+stat[oaie]\s+(?:(?:proprio|anche|solo)\s+)?"
    r"(?P<chi>(?:(?:il|lo|la|i|gli|le|questo|questa|quel|quella)\s+|l[’'])[\wà-ÿ’' ]{2,60}?)\s+ad?\s+"
    r"(?P<verbo>[a-zà-ÿ]+(?:are|ere|ire|rre))\b(?P<resto>[^.;?!]*)", re.I,
)
FIRST_PERSON = re.compile(r"^(?:abbiamo|ho)\b", re.I)
END_VERB = r"(?:mett\w+|mess[oaie]|pos[ts]\w*|porr?e|pone|pongono)\s+(?:(?:la\s+)?parola\s+)?fine"
# Fra soggetto e verbo: solo ausiliari, pronomi e avverbi. «non» e «avrebbe» non attestano l'azione.
BETWEEN = (r"(?:\s+(?:ha|hanno|aveva|avevano|è|ci|vi|si|lo|la|li|le|ne|poi|già|anche|oggi|ieri|invece|ora|inoltre|"
           r"infine|\w+mente)){0,4}\s+")
# Dopo il nome può seguire solo il resto del nome: «il Governo Meloni», «il Governo Conte 2».
QUALIFIER = r"(?P<seguito>(?:\s+(?-i:[A-ZÀ-Ü][\wà-ÿ’'\-]*|\d+))" + "{0,3})"
# «il ministro del Governo ha...», «contro il Governo ha...»: il soggetto della frase è un altro.
GOVERNED = re.compile(r"\b(?:di|del|dello|della|dei|degli|delle|dell'|al|allo|alla|ai|agli|alle|all'|a|contro|per|"
                      r"con|sul|sulla|su|da|dal|dalla)\s*(?:(?:il|lo|la|questo|questa|l')\s*)?$", re.I)
# La parte «su cui …» parla di ciò che nomina la parte precedente.
RELATIVE = re.compile(r"^(?:(?:su|per|a|in|di|con|da)\s+(?:cui|il quale|la quale|i quali|le quali)|che|il cui|la cui)\b", re.I)
ITEM = re.compile(r"\b(?P<tipo>emendament[oi]|articol[oi]|art\.|comm[ai]|ordin[ei] del giorno)\s+(?:n\.\s*)?"
                  r"(?P<numero>g?\d+(?:[.\-]\d+)*)", re.I)
NEXT_ITEM = re.compile(r"\s*(?:,|\be\b|\bed\b)\s*(g?\d+(?:\.\d+)+)", re.I)  # «gli emendamenti 1.2, 1.3 e 1.4»
GENERIC = set("legge leggi decreto decreti disegno provvedimento norma norme testo riforma misura cosiddetta "
              "cosiddetto numero articolo comma".split())


def _short(text: str, limit: int = 420) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + " …"


def _clean_actor(name: str) -> str:
    return re.sub(r"^(?:(?:il|lo|la|i|gli|le|questo|questa|quel|quella)\s+|l[’'])", "", name.strip(), flags=re.I)


def _verb_pattern(verb: str, tail: str) -> str:
    """Le forme che in una fonte contano come la stessa azione del claim ('' se non si possono riconoscere)."""
    verb = verb.lower()
    if re.match(r"(?:mett|mess|post|porr|pon)", verb) and re.match(r"\s*(?:(?:la\s+)?parola\s+)?fine\b", tail.lower()):
        return END_VERB
    family = fatto_cercato.family_of(verb)
    if family:
        return rf"(?:{fatto_cercato.ACTION_FAMILIES[family]})\b"
    return rf"{re.escape(verb[:-1])}\w*" if len(verb) >= 6 and verb != "fatto" else ""


def _measure_words(text: str, actor: str) -> list[str]:
    own = set(re.findall(r"[a-z]+", fold(actor)))
    return [word for word in fatto_cercato.object_words(text)
            if word not in own and word not in GENERIC and not re.fullmatch(MONTH_NAMES, word)]


# --- Che cosa il claim attribuisce, e a chi ----------------------------------------------------------

def claimed_action(core: str, context: list[str], frame: dict[str, Any],
                   reference: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """None se il claim non dice che qualcuno ha compiuto o proposto qualcosa."""
    plain = re.sub(r"\([^()]*\)", " ", core)
    pro = fatto_cercato.PRO_VERB.search(plain)
    cleft = None if fatto_cercato.PRO_VERB.search(plain) else CLEFT.search(plain)
    compound = COMPOUND.search(plain)
    present = PRESENT.search(plain)
    subject = frame.get("soggetto")
    mentions = [m for m in fatto_cercato.agent_mentions(plain)
                if fatto_cercato.identifiable(m["nome"], plain[: m["inizio"]])
                and (m["modo"] == "attivo" or m["modo"] == "passivo"
                     and fatto_cercato.PASSIVE_AUXILIARY.search(plain[: m["inizio"]]))]
    if not (pro or cleft or compound or present or subject or mentions):
        return None
    action: dict[str, Any] = {"attore": "", "deittico": False, "verbo": "", "pattern": "", "antecedente": "",
                              "espressione": pro.group(0) if pro else "", "parole": [], "perche_ignoto": ""}
    measure = "" if pro else plain  # ripresa senza antecedente riconosciuto: nessuna frase la può documentare

    if pro:
        referred = frame.get("riferimento")
        sentence = referred["frase"] if referred else (context[-1] if context else "")
        action["antecedente"] = sentence
        earlier = CLEFT.search(sentence)
        if referred:
            action.update(verbo=referred["azione"], pattern=_verb_pattern(referred["azione"], ""))
            measure = referred["oggetto"]
        elif earlier:
            action.update(verbo=earlier.group("verbo"),
                          pattern=_verb_pattern(earlier.group("verbo"), earlier.group("resto")))
            measure = earlier.group("resto")
        cleft = cleft or earlier
    if cleft:
        action["attore"] = _clean_actor(cleft.group("chi"))
        action["deittico"] = bool(re.match(r"\s*(?:questo|questa)\b", cleft.group("chi"), re.I))
        if not action["verbo"]:
            action.update(verbo=cleft.group("verbo"),
                          pattern=_verb_pattern(cleft.group("verbo"), cleft.group("resto")))
            measure = cleft.group("resto")
    if not pro and not cleft:
        found = compound or present
        verb = (subject or {}).get("verbo") or (mentions[0]["verbo"] if mentions else "") or (
            found.group("verbo") if found else "")
        tail = plain[plain.find(verb) + len(verb) :] if verb and verb in plain else ""
        action.update(verbo=verb, pattern=_verb_pattern(verb, tail) if verb else "")

    if pro and reference is not None:
        if reference.get("pattern"):
            action.update(verbo=reference["verbo"], pattern=reference["pattern"], antecedente=reference["frase"])
            measure = reference["oggetto"]
            earlier = CLEFT.search(reference["frase"])
            if earlier:
                action["attore"] = _clean_actor(earlier.group("chi"))
                action["deittico"] = bool(re.match(r"\s*(?:questo|questa)\b", earlier.group("chi"), re.I))
        else:  # più azioni possibili, o nessuna riconoscibile: nessuna frase può documentare la ripresa
            action.update(verbo="", pattern="")
            measure = ""
    action["ripresa"] = reference if reference and reference.get("pattern") else None

    if not action["attore"]:
        if compound and FIRST_PERSON.match(compound.group(0)):
            action["perche_ignoto"] = "chi parla, in prima persona"
        elif subject:
            action["attore"] = subject["nome"]
            action["deittico"] = subject["nome"] == "Governo" and bool(re.search(r"\bquest[oa]\s", plain, re.I))
        else:
            sources = [action["antecedente"]] if pro else [plain]
            names = list(dict.fromkeys(
                m["nome"] for sentence in sources if sentence for m in fatto_cercato.agent_mentions(sentence)
                if fatto_cercato.identifiable(m["nome"], sentence[: m["inizio"]])))
            if len(names) == 1:
                action["attore"] = names[0]
    if fatto_cercato.is_government(action["attore"]):
        action["attore"] = "Governo"
    if not action["attore"] and not action["perche_ignoto"]:
        action["perche_ignoto"] = "il controllo non riesce a identificare il soggetto nel testo del claim"
    action["proposta"] = bool(PROPOSAL_VERB.search(action["verbo"] or "") or PROPOSAL_VERB.search(plain)
                              or (pro and pro.group(0).lower().startswith("farlo")))
    action["parole"] = _measure_words(measure, action["attore"])
    if action["ripresa"]:
        action["parole"] = action["ripresa"]["parole"]
    # Di ciò che «lo» richiama deve comparire almeno la metà; altrove bastano due parole.
    action["servono"] = max(2, (len(action["parole"]) + 1) // 2) if pro else 2
    return action


# --- Che cosa dice una frase del brano ---------------------------------------------------------------

def _identifiers(text: str) -> tuple[list[str], list[tuple[str, str]]]:
    folded = fold(text)
    numbers = re.findall(r"\b(?:n\.|numero)\s*(\d+)", folded)
    numbers += [n for n, _ in re.findall(r"\b(\d+)/((?:19|20)\d\d)\b", folded)]
    dates = re.findall(rf"\b(\d{{1,2}})[°º]?\s+({MONTH_NAMES})\b", folded)
    return list(dict.fromkeys(numbers)), list(dict.fromkeys(dates))


def _has_number(number: str, text: str) -> bool:
    return bool(re.search(rf"\bn\.?\s*{number}\b|\b{number}/(?:19|20)\d\d\b|"
                          rf"\b(?:legge|decreto[- ]legge|decreto)\s+{number}\b", fold(text)))


def _has_date(date: tuple[str, str], text: str) -> bool:
    return bool(re.search(rf"\b{date[0]}[°º]?\s+{date[1]}\b", fold(text)))


def _absent_items(text: str, passage: str) -> list[str]:
    """Emendamenti, articoli e simili citati dalla parte il cui numero il brano non riporta."""
    cited: list[tuple[str, str]] = []
    for match in ITEM.finditer(text):
        cited.append((match.group("tipo"), match.group("numero")))
        end = match.end()
        while following := NEXT_ITEM.match(text, end):
            cited.append((match.group("tipo"), following.group(1)))
            end = following.end()
    return list(dict.fromkeys(
        f"{kind} {number}" for kind, number in cited
        if not re.search(rf"(?<![\d.]){re.escape(number)}(?!\d|\.\d)", passage, re.I)))


def _about(sentence: str, action: dict[str, Any], numbers: list[str]) -> bool:
    if action.get("ripresa"):  # azione e oggetto principale devono stare insieme
        from workers import antecedente  # importato qui: antecedente usa questo modulo
        return bool(antecedente.shows(sentence, action["ripresa"]))
    words = action["parole"]
    if any(_has_number(number, sentence) for number in numbers):
        return True
    return bool(words) and len(fatto_cercato.hits(words, sentence)) >= min(action["servono"], len(words))


def _actor_forms(actor: str, whole_text: str) -> list[str]:
    if actor == "Governo":
        return [r"(?:governo|esecutivo|consiglio dei ministri|palazzo chigi)"]
    return [re.escape(form) for form in sorted(fatto_cercato.aliases(actor, whole_text), key=len, reverse=True)]


def _asserted(sentence: str, start: int, word: str, proposal: bool) -> bool:
    """La frase dà l'azione per avvenuta? Negata o al condizionale no; promessa o proposta vale solo per una proposta."""
    before = fold(sentence[:start])
    if re.search(r"\bnon\b[^.;:,]{0,40}$|\bavrebbe(?:ro)?\b[^.;:,]{0,40}$", before):
        return False
    if proposal:
        return True
    found = re.search(re.escape(fold(word)), fold(sentence))
    return not PROPOSAL_VERB.search(before[-70:]) and (found is None or fatto_cercato._realized(sentence, found))


def _shows(sentence: str, action: dict[str, Any]) -> bool:
    return any(_asserted(sentence, match.start(), match.group(0), action["proposta"])
               for match in re.finditer(action["pattern"], sentence, re.I))


def _attributes(sentence: str, action: dict[str, Any], whole_text: str) -> tuple[str, str]:
    """(come, nome come scritto) se la frase fa del soggetto l'autore dell'azione del claim; altrimenti ('', '')."""
    verb = action["pattern"]
    if not verb:
        return "", ""
    for form in _actor_forms(action["attore"], whole_text):
        who = rf"(?<![\w])(?P<chi>{form}){QUALIFIER}"
        shapes = (
            ("soggetto del verbo", rf"{who}{BETWEEN}(?P<atto>{verb})"),
            ("agente del passivo", rf"(?P<atto>\b{verb})(?:\s+{fatto_cercato.ADVERBIAL}){{0,3}}\s+"
                                   rf"(?:da|dal|dalla|dai|dagli|dalle|dall['’])\s*(?:(?:questo|questa)\s+)?{who}"),
            ("costruzione «è stato … a»", rf"\bstat[oaie]\s+(?:(?:proprio|anche|solo)\s+)?"
                                          rf"(?:(?:il|lo|la|questo|questa)\s+|l['’])?{who}\s+ad?\s+(?P<atto>{verb})"),
        )
        for how, shape in shapes:
            for match in re.finditer(shape, sentence, re.I):
                if how == "soggetto del verbo" and GOVERNED.search(sentence[: match.start("chi")]):
                    continue
                if not _asserted(sentence, match.start("atto"), match.group("atto"), action["proposta"]):
                    continue
                return how, (match.group("chi") + (match.group("seguito") or "")).strip()
    # Le forme già riconosciute dal collegamento (sigle, «il piano del …» per una proposta).
    forms = set() if action["attore"] == "Governo" else fatto_cercato.aliases(action["attore"], whole_text)
    wanted = {"governo": action["attore"] == "Governo", "nome": action["attore"]}
    for mention in fatto_cercato.agent_mentions(sentence):
        if mention["modo"] == "nominale" and action["proposta"] and fatto_cercato.same_agent(wanted, mention["nome"], forms):
            return "proposta di", mention["nome"]
    return "", ""


def _other_author(sentences: list[str], action: dict[str, Any], whole_text: str, numbers: list[str]) -> str:
    """Un soggetto diverso a cui il brano attribuisce la stessa azione ('' se non se ne riconosce uno)."""
    for sentence in sentences:
        if not _about(sentence, action, numbers):
            continue
        for _, _, name in fatto_cercato._entities(sentence):
            if fatto_cercato.is_government(name):
                name = "Governo"
            if fold(name) == fold(action["attore"]) or len(name) < 3:
                continue
            how, written = _attributes(sentence, {**action, "attore": name}, whole_text)
            if how:
                return written
    return ""


def _best_sentence(sentences: list[str], terms: Callable[[str], int]) -> str:
    return max(sentences, key=terms, default="")


# --- La valutazione ----------------------------------------------------------------------------------

def assess(
    core: str, context: list[str], frame: dict[str, Any], passage: str, sentences: list[str], whole_text: str,
    clauses: list[str], says: Callable[[str], bool], overlap: Callable[[str, str], int], content_size: Callable[[str], int],
    absent_names: Callable[[str], list[str]], reference: dict[str, Any] | None = None,
    wanted: list[str] | None = None, item_block: str = "", whole_sentence: bool = False,
) -> list[dict[str, Any]]:
    """Le parti del claim, ciascuna con stato, frase del brano che la documenta o motivo per cui resta aperta.

    clauses è vuoto quando il contenuto è già stato stabilito dal collegamento soggetto-azione-oggetto.
    """
    action = claimed_action(core, context, frame, reference)
    parts: list[dict[str, Any]] = []
    numbers = _identifiers(core)[0]

    def add(kind: str, part: str, sentence: str = "", reason: str = "") -> None:
        parts.append({"tipo": kind, "parte": part, "documentata": bool(sentence), "frase": _short(sentence),
                      "motivo": reason})

    # Chi: la frase del brano che lo attesta, se c'è.
    who_sentence, who_how, who_written = "", "", ""
    if action and action["attore"]:
        for sentence in sentences:
            how, written = _attributes(sentence, action, whole_text)
            if how and _about(sentence, action, numbers):
                who_sentence, who_how, who_written = sentence, how, written
                break

    pro = fatto_cercato.PRO_VERB.search(core)
    previous = ""
    for clause in clauses:
        referred = previous if RELATIVE.match(clause) else ""
        previous = referred + " " + clause
        text, opens_reference = clause, False
        found = fatto_cercato.PRO_VERB.search(clause)
        if found:
            text, opens_reference = clause[found.end() :].strip(" ,"), True
            if content_size(text) < 2:
                continue
        label = text
        # Una parte che parla di un emendamento, o che lo richiama, segue la sorte di quel numero.
        cited_items = [number for number in voci.claimed(referred + " " + text) if number in (wanted or [])]
        if not cited_items and whole_sentence and item_block:
            # Il numero vale per tutta la frase del claim che lo cita, anche per la parte che non lo ripete.
            for sentence in re.split(r"(?<=[.!?;])\s+", core):
                if text.strip(" .;:,") in sentence and any(n in (wanted or []) for n in voci.claimed(sentence)):
                    cited_items = voci.claimed(sentence)
                    break
        if cited_items and item_block:
            add("estremi", text, reason=item_block)
            continue
        if cited_items:
            state, others = voci.status(passage, cited_items)
            if state not in ("presente", "misto"):
                add("estremi", text, reason=voci.explain(state, others, cited_items)
                    + (", a cui questa parte si riferisce" if referred else ""))
                continue
        if not says(text):
            add("contenuto", label, reason="il brano non riporta abbastanza di questa parte")
            continue
        absent_items = _absent_items(referred + " " + text, passage)
        if absent_items:
            add("estremi", text, reason="il brano ha parole simili ma non riporta " + ", ".join(absent_items)
                + (", a cui questa parte si riferisce" if referred else ""))
            continue
        unnamed = absent_names(text)
        if unnamed:
            add("contenuto", label, reason="il brano non nomina " + ", ".join(unnamed))
            continue
        # Solo per i verbi di cui si conoscono le forme: da «ha espresso» non si ricava «esprime».
        acts = bool(action and action["verbo"] and action["pattern"] and not opens_reference
                    and (action["pattern"] == END_VERB or fatto_cercato.family_of(action["verbo"]))
                    and re.search(rf"(?<![\w]){re.escape(action['verbo'])}(?![\w])", text, re.I))
        if acts and not any(_shows(sentence, action) for sentence in sentences):
            add("contenuto", label, reason=f"il brano non riporta l'azione «{action['verbo']}»")
            continue
        wanted_numbers, wanted_dates = _identifiers(text)
        quote = _best_sentence(sentences, lambda s: overlap(text, s) + 5 * sum(_has_number(n, s) for n in wanted_numbers))
        absent_numbers = [f"n. {n}" for n in wanted_numbers if not _has_number(n, passage)]
        absent_dates = [f"{day} {month}" for day, month in wanted_dates if not _has_date((day, month), passage)]
        strong_missing = bool(absent_numbers) if wanted_numbers else bool(wanted_dates and absent_dates)
        if strong_missing:
            elsewhere = [f"n. {n}" for n in wanted_numbers if _has_number(n, whole_text) and not _has_number(n, passage)]
            add("estremi", label, reason="il brano ha parole simili ma non riporta "
                + ", ".join(absent_numbers + absent_dates)
                + (f" ({', '.join(elsewhere)} compare altrove nel documento, non nel brano)" if elsewhere else ""))
            continue
        note = "identifica ciò che la frase nomina, non chi agisce né l'effetto" if opens_reference else ""
        if not note and acts and not who_sentence:
            note = "solo il contenuto: non stabilisce chi agisce"
        add("contenuto", label, quote, note)
        if absent_numbers or absent_dates:
            add("estremi", ", ".join(absent_numbers + absent_dates), reason="non riportati nel brano")

    if pro and action and clauses:
        # Che cosa richiama «lo ha fatto»: serve la stessa azione sullo stesso oggetto, in una frase del brano.
        label = (f"ciò a cui rimanda «{pro.group(0)}»"
                 + (f": nella frase precedente «{_short(action['antecedente'], 220)}»" if action["antecedente"] else ""))
        shown = ""
        if action["pattern"]:
            shown = next((s for s in sentences if _about(s, action, []) and _shows(s, action)), "")
        if shown:
            add("riferimento", label, shown)
        else:
            present = fatto_cercato.hits(action["parole"], passage)
            add("riferimento", label, reason="nessuna frase del brano mostra quell'azione su quell'oggetto"
                + (f" (parole in comune, che non bastano: {', '.join(present)})" if present else ""))

    if action:
        what = "proposto" if action["proposta"] else "compiuto"
        if who_sentence:
            add("attribuzione", f"{action['attore']} ha {what} l'azione", who_sentence,
                f"{who_how}: «{who_written}»")
            if action["deittico"]:
                add("attribuzione", f"identità: il claim dice «questo {action['attore']}», il brano «{who_written}»",
                    reason="controllare con la data che sia lo stesso")
        elif action["attore"]:
            named = any(re.search(rf"(?<![\w]){form}(?![\w])", passage, re.I)
                        for form in _actor_forms(action["attore"], whole_text))
            other = _other_author(sentences, action, whole_text, numbers)
            add("attribuzione", f"che sia stato «{action['attore']}» ad aver {what} l'azione",
                reason=(f"il brano attribuisce l'azione a «{other}»: da controllare" if other
                        else "il brano nomina il soggetto ma nessuna frase gli attribuisce questa azione" if named
                        else "il brano non dice chi l'abbia fatto"))
        else:
            add("attribuzione", f"chi ha {what} l'azione", reason=action["perche_ignoto"])
    if frame.get("primato"):
        add("primato", f"«{frame['primato']}»", reason="questo controllo non dimostra un primato")
    return parts


def as_text(part: dict[str, Any]) -> str:
    prefix = {"contenuto": "", "estremi": "estremi: ", "riferimento": "riferimento: ",
              "attribuzione": "attribuzione: ", "primato": "primato: "}[part["tipo"]]
    return prefix + part["parte"] + (f" [{part['motivo']}]" if part["motivo"] else "")


def justification(part: dict[str, Any]) -> str:
    return f"documentato — {part['tipo']}: {_short(part['parte'], 160)} ← «{part['frase']}»"
