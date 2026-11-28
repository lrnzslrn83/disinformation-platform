"""Oggetto, organo ed esito delle decisioni parlamentari. Usato da estrattore, query e selettore.

Sono regole sul testo, valide per qualsiasi seduta. Quando il testo non permette di stabilire qualcosa,
il campo resta vuoto: non si deduce un esito da una proposta o da un'intenzione.
"""
from __future__ import annotations

import re
from typing import Any, Sequence

# "ai sensi dell'articolo 93, comma 5, del Regolamento": è il riferimento procedurale, non l'oggetto votato.
PROCEDURAL_REFERENCE = re.compile(
    r"\b(?:art(?:icol[oi]|t?\.))\s*\d+(?:-\w+)?(?!\d)"
    r"(?:\s*(?:,|\be\b)\s*(?:comm[ai]\s+[\w-]+(?:\s*(?:e|,)\s*\d+(?:-\w+)?)*|letter[ae]\s+\w\)|\d+(?:-\w+)?(?!\d)))*"
    r"\s*,?\s*(?:del\s+Regolamento|della\s+Costituzione)",
    re.I,
)


def mask_procedural_references(text: str) -> str:
    """Il testo con i riferimenti al Regolamento e alla Costituzione coperti; le posizioni non cambiano."""
    return PROCEDURAL_REFERENCE.sub(lambda match: " " * len(match.group(0)), text)


# --- Oggetto ---------------------------------------------------------------------------------------

ITEM = r"(?:G\d+(?:\.\d+)*|\d+(?:\.\d+)*)"
OBJECT_PATTERNS = (
    # Prima gli oggetti più specifici. I numeri sono presi interi: (?!\d) impedisce di accorciarli.
    rf"\b(?:sub)?emendament[oi]\s+(?:da\s+)?{ITEM}(?!\d)"
    rf"(?:(?:\s*,\s*|\s+e\s+|\s+a\s+|,?\s+(?:sostanzialmente )?identic[oi] all[’'](?:emendamento )?){ITEM}(?!\d))*",
    rf"\bordin[ei] del giorno\s+{ITEM}(?!\d)(?:(?:\s*,\s*|\s+e\s+){ITEM}(?!\d))*",
    r"\bquestion[ei] (?:pregiudizial[ei]|sospensiv[ae])",
    r"\bdisegno di legge(?:,? nel suo complesso|,? composto del solo articolo \d+(?!\d))?",
    r"\barticol[oi]\s+\d+(?:-\w+)?(?!\d)",
    r"\bmozion[ei](?:\s+n\.\s*\d+(?!\d))?",
    r"\bprocesso verbale",
)


def decision_object(core: str, quote: str = "") -> str:
    """Che cosa è stato deciso: prima nella frase principale, poi nel resto della citazione."""
    for text in (core or "", quote or ""):
        masked = mask_procedural_references(text)
        for pattern in OBJECT_PATTERNS:
            match = re.search(pattern, masked, re.I)
            if not match:
                continue
            target = text[match.start() : match.end()].rstrip(" .,")
            if target.lower().startswith("question"):
                # Più pregiudiziali votate insieme: le sigle stanno nella stessa frase della votazione.
                sentence = re.split(r"\[\.\.\.\]", text[match.end() :])[0]
                labels = list(dict.fromkeys(re.findall(r"\((Q[PS]\d+)\)", sentence)))
                if labels:
                    target += f" ({', '.join(labels)})"
                return target
            for twin in re.findall(
                rf"identic[oi] all[’'](?:emendamento )?({ITEM})", text[match.end() :], re.I
            ):
                if twin not in target:
                    target += f" identico a {twin}"
            return target
    return ""


# --- Organo, dichiarazioni, pareri -------------------------------------------------------------------

VOTING_INTENTION = re.compile(
    r"\b(?:voter(?:à|ò|emo|anno)|ci asterremo|si asterrà|mi asterrò|"
    r"(?:esprimer(?:à|ò|emo|anno)|annuncio|preannuncio|dichiaro|dichiariamo)\b[^.;]{0,90}?\bvoto\b|"
    r"il (?:nostro|mio) voto (?:sarà|è) (?:favorevole|contrario|di astensione))",
    re.I,
)
OPINION = re.compile(r"\bha(?:nno)? espresso (?:il (?:proprio )?)?parere (?P<polarita>non ostativo|contrario|favorevole)", re.I)
ORGAN = re.compile(
    r"\b(?:Conferenza unificata(?:\s+Stato\s*[-–]\s*Regioni(?:\s*[-–]\s*[Aa]utonomie locali)?)?|"
    r"Conferenza(?:\s+permanente)?[^,;.]{0,60}?Stato\s*[-–]\s*Regioni|Conferenza\s+Stato\s*[-–]\s*Regioni|"
    r"Conferenza delle Regioni(?: e delle Province autonome)?|Consiglio di Stato|Corte dei conti|"
    r"Garante(?:\s+per)?[^,;.]{0,60}?(?=\s+ha)|Consiglio superiore[^,;.]{0,40}?(?=\s+ha)|CNEL|"
    r"Autorità[^,;.]{0,60}?(?=\s+ha)|Comitato per la legislazione|Commissione europea|"
    r"(?:\d+\s*[aª°]\s+)?Commission[ei](?:\s+permanent[ei])?(?:\s+bilancio)?)",
    re.I,
)


def opinion(text: str) -> dict[str, str] | None:
    """Parere riferito: organo che lo ha espresso, orientamento e oggetto, se il testo li dice."""
    match = OPINION.search(text or "")
    if not match:
        return None
    before = text[max(0, match.start() - 160) : match.start()]
    organs = list(ORGAN.finditer(before + " ha"))
    organ = organs[-1].group(0).strip() if organs else ""
    about = re.match(r"\s*(?:al|allo|alla|all[’']|agli|alle|sul|sullo|sulla|sull[’']|sugli|sulle|su)\s*([^,;.]{3,170})",
                     text[match.end() :])
    committee = bool(re.search(r"commission", organ, re.I)) and "europea" not in organ.lower()
    return {
        "organo": organ, "polarita": match.group("polarita").lower(),
        "oggetto": about.group(0).strip() if about else "",
        "tipo": "commissione_parlamentare" if committee else "organo_esterno" if organ else "non_identificato",
    }


def external_opinion(text: str) -> dict[str, str] | None:
    found = opinion(text)
    return found if found and found["tipo"] == "organo_esterno" else None


# Oggetti parlamentari che una frase non della Presidenza deve nominare perché sia il racconto di una decisione.
IDENTIFIABLE_OBJECT = re.compile(
    rf"\b(?:(?:sub)?emendament[oi]\s+{ITEM}|ordin[ei] del giorno|disegn[oi] di legge|decreto-legge|"
    r"decreto legislativo|question[ei] (?:pregiudizial|sospensiv)\w*|mozion[ei]|risoluzion[ei]|processo verbale|"
    r"provvedimento|legge delega|legge n\.)",
    re.I,
)


def not_a_decision(core: str, speaker: str) -> str:
    """Perché una frase con parole di esito non registra una decisione ('' se può registrarla).

    Chi parla da solo non basta: un senatore può riferire una decisione avvenuta, e resta una decisione se
    la frase ne nomina l'oggetto.
    """
    if VOTING_INTENTION.search(core or ""):
        return "dichiarazione di voto: annuncia un'intenzione, non l'esito di una votazione"
    found = opinion(core)
    if found and found["tipo"] == "organo_esterno":
        return f"parere di un organismo non parlamentare ({found['organo']}) riferito in un intervento"
    if speaker and speaker != "PRESIDENTE" and not IDENTIFIABLE_OBJECT.search(mask_procedural_references(core or "")):
        return "intervento che richiama una decisione senza identificarne l'oggetto parlamentare"
    return ""


# --- Esiti -----------------------------------------------------------------------------------------

def agenda_flags(text: str) -> dict[str, bool]:
    """Che cosa dice un testo su un ordine del giorno. Una proposta o un auspicio non sono un accoglimento."""
    lowered = (text or "").lower()
    accepted = bool(re.search(r"(?<!venga )(?<!vengano )(?<!sia )(?<!siano )(?<!se )\baccolt[oaie]\b", lowered))
    return {
        "accolto": accepted,
        "raccomandazione": accepted and bool(re.search(r"accolt[oaie]\s+(?:\w+\s+){0,3}?come raccomandazione", lowered)),
        "dal_governo": accepted and bool(re.search(r"accolt[oaie] dal governo", lowered)),
        "non_posto": bool(re.search(r"\bnon (?:(?:verrà|verranno|sarà|saranno|viene|è|sono) )?(?:post|mess)[oaie] ai voti", lowered)),
    }


def describe_agenda(flags: dict[str, bool]) -> str:
    parts = []
    if flags.get("accolto"):
        parts.append("accolto" + (" dal Governo" if flags.get("dal_governo") else "")
                     + (" come raccomandazione" if flags.get("raccomandazione") else ""))
    if flags.get("non_posto"):
        parts.append("non posto ai voti")
    return ", ".join(parts)


def decision_outcome(kind: str, core: str) -> str:
    """L'esito come lo dichiara la frase principale; '' se la frase non lo dichiara."""
    lowered = (core or "").lower()
    if kind == "voto_in_aula":
        if re.search(r"\bnon (?:è approvat|approva|sono approvat)|\brespint|\bbocciat", lowered):
            return "non approvato"
        return "approvato" if re.search(r"approva", lowered) else ""
    if kind == "parere_commissione":
        found = opinion(core)
        return f"parere {found['polarita']}" if found else ""
    if kind == "ammissibilita":
        found = re.search(r"\b(improcedibil|improponibil|inammissibil|preclus)\w*", lowered)
        return found.group(0) if found else ""
    described = describe_agenda(agenda_flags(core))
    if described:
        return described
    referred = re.search(r"già (approvat\w+|modificat\w+|respint\w+) dall\w*\s*(camera dei deputati|camera|senato)", lowered)
    if referred:
        return f"già {referred.group(1)} dalla Camera" if "camera" in referred.group(2) else f"già {referred.group(1)} dal Senato"
    found = re.search(r"\b(approvat\w+|respint\w+|ritirat\w+|assorbit\w+|preclus\w+|decadut\w+)\b", lowered)
    return found.group(1) if found else ""


def linked_agenda_passages(sentences: Sequence[Any], core_index: int, item: str) -> list[dict[str, Any]]:
    """Proposta di accoglimento e parere conforme che il testo attribuisce allo stesso ordine del giorno o
    emendamento, in passaggi distinti da quello dell'esito. Non cambiano l'esito del claim.

    `sentences` sono le frasi del resoconto (text, speaker, pages, section, index).
    """
    core = sentences[core_index]
    number = re.compile(rf"(?<![\w.]){re.escape(item)}(?!\w|\.\d)", re.I)
    for position in range(core_index - 1, -1, -1):
        sentence = sentences[position]
        if sentence.section != core.section:
            break
        if sentence.speaker == "PRESIDENTE" or not number.search(sentence.text):
            continue
        proposal = re.search(r"propongo l[’']accoglimento|esprimo parere favorevole|il parere è favorevole",
                             sentence.text, re.I)
        # "parere contrario su tutti, ad eccezione di X, di cui propongo...": X deve stare dopo l'eccezione.
        if not proposal:
            continue
        excluded = re.search(r"ad eccezione|tranne|salvo", sentence.text, re.I)
        contrary = re.search(r"\bcontrari[oa]\b", sentence.text, re.I)
        if contrary and not (excluded and excluded.start() < number.search(sentence.text).start() < proposal.start()):
            continue
        linked = [{"ruolo": "proposta", "oratore": sentence.speaker, "pagine": sentence.pages, "testo": sentence.text}]
        for reply in sentences[position + 1 : position + 4]:
            if reply.section != core.section:
                break
            if reply.speaker != sentence.speaker and re.search(
                r"parere conforme (?:a quello )?(?:del|della) relat", reply.text, re.I
            ) and not re.search(r"eccezione|tranne|salvo", reply.text, re.I):
                linked.append({"ruolo": "parere conforme", "oratore": reply.speaker, "pagine": reply.pages,
                               "testo": reply.text})
                break
        return linked
    return []
