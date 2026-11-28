"""Numeri di emendamenti e ordini del giorno: quali cita il claim, quali un testo, e a quale si riferisce una frase.

Solo testo. Contano i numeri puntati («1.4», «1.0.10») e gli ordini del giorno («G1.100») preceduti nella stessa frase
dalla parola che dice che cosa sono: un «3.4 miliardi» non è un emendamento.
"""
from __future__ import annotations

import re
from typing import Any, Iterable

NUMBER = re.compile(r"(?<![\w.,])(?P<numero>g\d+(?:\.\d+)*|\d+(?:\.\d+)+)(?!\w|\.\d|,\d)", re.I)
KEYWORD = re.compile(r"emendament|\bem\.|ordin[ei]\s+del\s+giorno|\bodg\b", re.I)
UNIT = re.compile(r"^\s*(?:%|per ?cento\b|punti\b|mil[ai]\b|milion[ei]\b|miliard[oi]\b|mld\b|mln\b|euro\b|€)", re.I)
SENTENCE_END = re.compile(r"(?<!\bem)(?<!\bn)(?<!\bart)[.!?][»”\"')\]]*\s+(?=[«“\"'(\[]*[A-ZÀ-Ü])|\n", re.I)
# Fra due numeri dello stesso elenco: «3.2, 3.4 e 3.7», «3.2 (testo 2) e 3.4».
SAME_GROUP = re.compile(r"^\s*(?:\(testo \d+\)\s*)?(?:,|\be\b|\bed\b|/)?\s*(?:l['’]\s*)?$", re.I)
RANGE_BETWEEN = re.compile(r"^\s*(?:a|al|fino al?)\s+(?:l['’]\s*)?$|^\s*(?:all|fino all)['’]\s*$", re.I)
RANGE_BEFORE = re.compile(r"(?:\bda|\bdall['’]|\bdal)\s*$", re.I)
# Dove una frase con due gruppi di numeri si può dividere senza mescolarne i predicati.
SPLIT = re.compile(r";|,?\s+(?=(?:mentre|invece|ma|però)\b)|,?\s+e\s+(?=(?:sull|sugli|per l['’]|quanto all))", re.I)


def mentions(text: str) -> list[dict[str, Any]]:
    """Le menzioni nel testo, in ordine: {numero, inizio, fine}."""
    ends = [match.end() for match in SENTENCE_END.finditer(text)]
    found: list[dict[str, Any]] = []
    position = 0
    for match in NUMBER.finditer(text):
        number = match.group("numero").lower()
        while position < len(ends) and ends[position] <= match.start():
            position += 1
        begin = max(ends[position - 1] if position else 0, match.start() - 220)
        if UNIT.match(text[match.end() :]):
            continue
        if number.startswith("g") or KEYWORD.search(text[begin : match.start()]):
            found.append({"numero": number, "inizio": match.start(), "fine": match.end()})
    return found


def claimed(core: str) -> list[str]:
    return list(dict.fromkeys(item["numero"] for item in mentions(core)))


def label(numbers: Iterable[str]) -> str:
    shown = [n.upper() if n.startswith("g") else n for n in numbers]
    kind = "ordine del giorno" if all(n.startswith("G") for n in shown) else "emendamento"
    return f"{kind} {', '.join(shown)}"


def _key(number: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", number))


def _in_range(text: str, found: list[dict[str, Any]], number: str) -> bool:
    for first, last in zip(found, found[1:]):
        if RANGE_BEFORE.search(text[max(0, first["inizio"] - 12) : first["inizio"]]) \
                and RANGE_BETWEEN.match(text[first["fine"] : last["inizio"]]) \
                and _key(first["numero"]) <= _key(number) <= _key(last["numero"]):
            return True
    return False


def status(text: str, wanted: list[str]) -> tuple[str, list[str]]:
    """presente | misto | intervallo | diverso | assente, e i numeri diversi da quelli cercati."""
    found = mentions(text)
    numbers = list(dict.fromkeys(item["numero"] for item in found))
    others = [number for number in numbers if number not in wanted]
    if any(number in wanted for number in numbers):
        return ("misto" if others else "presente"), others
    if any(_in_range(text, found, number) for number in wanted):
        return "intervallo", others
    return ("diverso" if others else "assente"), others


def explain(state: str, others: list[str], wanted: list[str]) -> str:
    if state == "diverso":
        return f"numero diverso: il brano riguarda {label(others[:4])}, non {label(wanted)}"
    if state == "misto":
        return (f"numero diverso nello stesso brano: cita anche {label(others[:4])} e il fatto non è legato a "
                f"{label(wanted)}")
    if state == "intervallo":
        return f"numero non scritto: {label(wanted)} cade in un intervallo citato dal brano, da controllare"
    return f"numero assente: il brano non riporta {label(wanted)}"


def own_part(sentence: str, wanted: list[str]) -> tuple[int, int, bool] | None:
    """(inizio, fine, sola) della parte di frase che parla dei numeri cercati.

    sola=True se la frase cita un solo gruppo di numeri: il discorso può continuare nelle frasi seguenti.
    None se la frase mette insieme numeri diversi senza un punto in cui dividerli.
    """
    found = mentions(sentence)
    if not any(item["numero"] in wanted for item in found):
        return None
    groups: list[list[dict[str, Any]]] = []
    for item in found:
        if groups and SAME_GROUP.match(sentence[groups[-1][-1]["fine"] : item["inizio"]]):
            groups[-1].append(item)
        else:
            groups.append([item])
    if len(groups) == 1:
        return 0, len(sentence), True
    cuts = [0, *(match.start() for match in SPLIT.finditer(sentence)), len(sentence)]
    for low, high in zip(cuts, cuts[1:]):
        inside = [group for group in groups if low <= group[0]["inizio"] < high]
        if any(item["numero"] in wanted for group in inside for item in group):
            return (low, high, False) if len(inside) == 1 else None
    return None
