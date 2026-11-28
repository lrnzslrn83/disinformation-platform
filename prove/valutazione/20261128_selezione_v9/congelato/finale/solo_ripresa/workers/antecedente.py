"""A che cosa rimanda «lo ha fatto» / «farlo»: azione e oggetto, quando si ricostruiscono in un solo modo.

Si guardano solo le frasi precedenti DELLO STESSO INTERVENTO (fact["contesto_intervento"]) e la frase principale prima
della ripresa. Con due azioni possibili non se ne sceglie nessuna. Se l'intervento non è garantito (SRT senza
diarizzazione) il campo è vuoto e qui non si ricostruisce nulla.
"""
from __future__ import annotations

import re
from typing import Any

from workers import copertura, fatto_cercato
from workers.fatto_cercato import fold

DETERMINED = (r"(?:(?:il|lo|la|i|gli|le|un|uno|una|questo|questa|questi|queste|quel|quella|quei|quelle|tutt[oaie])\s+|"
              r"[lL][’']\s?|un[’'])")
# Oggetto diretto con articolo, oppure la locuzione «(la parola) fine a …».
OBJECT = rf"(?=\s+(?:{DETERMINED}|(?:(?:la\s+)?parola\s+)?fine\s+a))"
INFINITIVE = re.compile(rf"\b(?P<verbo>[a-zà-ÿ]{{3,}}(?:are|ere|ire|rre)){OBJECT}", re.I)
COMPOUND = re.compile(
    r"\b(?:ha|hanno|aveva|avevano|abbiamo|ho)\s+(?:(?:\w+mente|già|poi|mai|anche|infine)\s+)*"
    rf"(?P<verbo>(?!avuto\b|fatto\b)[a-zà-ÿ]{{3,}}(?:[aiu]t[oaie]|ss[oaie]|st[oaie]|tt[oaie]|nt[oaie]|rs[oaie]|"
    rf"[aiou]s[oaie]|lt[oaie]|rt[oaie])){OBJECT}", re.I,
)
# «ha chiuso il ponte e raddoppiato il pedaggio»: la seconda azione non ripete l'ausiliare.
COORDINATED = re.compile(
    r"(?:\b(?:e|ed)\b|,)\s+(?:(?:poi|anche|ha|hanno)\s+)?"
    rf"(?P<verbo>[a-zà-ÿ]{{3,}}(?:are|ere|ire|[aiu]to|sso|sto|tto|nto|rso|[aiou]so|lto|rto)){OBJECT}", re.I,
)
PROPER_NAME = re.compile(r"(?<=[\w,’'] )[A-ZÀ-Ü][a-zà-ÿ]+")
NOT_ACTIONS = {"fare", "essere", "avere", "dire", "parlare", "ricordare", "vedere", "sapere", "volere", "potere",
               "dovere", "ringraziare", "intervenire", "sottolineare", "aggiungere", "precisare", "ribadire", "detto"}
ENDING = r"(?:a|ano|e|ono|o|i|are|ere|ire|at[oaie]|ut[oaie]|it[oaie]|isce|iscono|iamo|ato|erà|irà|erebbe)"


def _pattern(verb: str, rest: str) -> str:
    if re.match(r"(?:mett|mess|post|porr|pon)", verb) and re.match(r"\s*(?:(?:la\s+)?parola\s+)?fine\b", rest, re.I):
        return copertura.END_VERB
    family = fatto_cercato.family_of(verb)
    if family:
        return rf"(?:{fatto_cercato.ACTION_FAMILIES[family]})\b"
    root = re.sub(r"(?:are|ere|ire|rre|[aiu]t[oaie])$", "", verb)
    return rf"\b{re.escape(root)}{ENDING}\b" if root != verb and len(root) >= 4 else ""


def _candidates(sentence: str) -> list[dict[str, str]]:
    found = []
    direct = [match for pattern in (INFINITIVE, COMPOUND) for match in pattern.finditer(sentence)]
    if direct:  # la coordinazione conta solo accanto a un'azione già riconosciuta
        direct += list(COORDINATED.finditer(sentence))
    for match in direct:
        verb = match.group("verbo").lower()
        if verb in NOT_ACTIONS:
            continue
        rest = re.split(r"[.;?!]", sentence[match.end("verbo") :])[0].strip()
        found.append({"verbo": verb, "oggetto": rest, "frase": sentence.strip(),
                      "espressione": sentence[match.start("verbo") : match.end("verbo")] + " " + rest})
    return found


def reconstruct(fact: dict[str, Any]) -> dict[str, Any] | None:
    """None se la frase non ha una ripresa o non si può guardare lo stesso intervento.

    Con {"ambiguo": [...]} le azioni possibili sono più d'una; con {"ambiguo": []} non se ne riconosce nessuna.
    """
    core = str(fact.get("nucleo") or "")
    pro = fatto_cercato.PRO_VERB.search(core)
    context = [str(sentence) for sentence in fact.get("contesto_intervento") or []]
    if not pro or not context:
        return None
    options: dict[tuple[str, str], dict[str, str]] = {}
    for sentence in [*context, core[: pro.start()]]:
        for item in _candidates(sentence):
            words = copertura._measure_words(item["oggetto"], "")
            words = [word for word in words if word != "fine"]
            if words:
                options.setdefault((item["verbo"][:4], words[0]), item)
    if len(options) != 1:
        return {"ambiguo": [item["espressione"] for item in options.values()]}
    ((_, head), item), = options.items()
    pattern = _pattern(item["verbo"], item["oggetto"])
    if not pattern:
        return {"ambiguo": []}
    words = [word for word in copertura._measure_words(item["oggetto"], "") if word != "fine"]
    # I nomi dell'oggetto distinguono il fatto da uno simile («decreti Tizio» non sono «decreti Caio»).
    names = list(dict.fromkeys(fold(name) for name in PROPER_NAME.findall(item["oggetto"])))
    return {**item, "nomi": names, "pro_inizio": pro.start(), "pro_fine": pro.end(), "pattern": pattern, "testa": head,
            "parole": words, "servono": max(min(2, len(words)), (len(words) + 1) // 2),
            "proposta": pro.group(0).lower().startswith("farlo")
            or bool(copertura.PROPOSAL_VERB.search(core[: pro.start()]))}


def shows(sentence: str, reference: dict[str, Any]) -> str:
    """'collegato' se la frase mostra quell'azione su quell'oggetto; 'non_compiuto' se solo promessa o negata; ''."""
    words = set(re.findall(r"[a-z]+", fold(sentence)))
    if any(name not in words for name in reference["nomi"]):
        return ""
    if len(fatto_cercato.hits(reference["parole"], sentence)) < reference["servono"]:
        return ""
    result = ""
    for match in re.finditer(reference["pattern"], sentence, re.I):
        # L'oggetto principale segue il verbo da vicino; al passivo può precederlo.
        following = " ".join(re.findall(r"[\wà-ÿ’']+", sentence[match.end() :])[:5])
        passive = re.search(r"\b(?:è|sono|stat[oaie]|viene|vengono|venne|fu|furono|sarà)\b[^.;:]{0,30}$",
                            sentence[: match.start()], re.I)
        near = fatto_cercato.hits([reference["testa"]], following) or (
            passive and fatto_cercato.hits([reference["testa"]], sentence[: match.start()]))
        if not near:
            continue
        if copertura._asserted(sentence, match.start(), match.group(0), reference["proposta"]):
            return "collegato"
        result = "non_compiuto"
    return result
