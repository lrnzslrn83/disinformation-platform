"""Valutazione dell'agente, scritta prima di eseguire i selettori. Non è una revisione umana.
utile: nessuno | parziale | completo. brano: frammenti che il passaggio giusto deve contenere (almeno uno)."""
import json
from pathlib import Path
EVAL = Path(__file__).resolve().parent.parent
store = json.loads((EVAL / "documenti.json").read_text(encoding="utf-8"))
CRYPTO = "Pagina su una criptovaluta: nessun legame con il claim."
J = {
 "A1.1": ("nessuno", [], "Resoconto del Senato del 2016 sull'editoria: equo compenso dei giornalisti, XVII legislatura. Altro disegno di legge; nulla sul testo S. 2045 né sul passaggio alla Camera."),
 "A1.3": ("nessuno", [], CRYPTO), "A1.4": ("nessuno", [], CRYPTO), "A1.5": ("nessuno", [], CRYPTO),
 "A2.2": ("parziale", ["dopo la liberalizzazione delle tariffe nel 2006", "legge 21 aprile 2023, n. 49 sull’equo compenso in vigore"], "Descrive la L. 49/2023 (compenso conforme ai parametri) e ricorda la liberalizzazione delle tariffe del 2006. Copre esistenza e contenuto della legge. Non nomina Governo né Bersani, e non dice che la legge ha posto fine agli effetti."),
 "A2.4": ("parziale", ["sono abrogati", "Art. 12 Abrogazioni"], "Testo della L. 49/2023. L'art. 12 abroga la lettera a) dell'art. 2 del DL 223/2006. Copre approvazione della legge e abrogazione; non nomina Bersani, tariffe abolite o Governo."),
 "A2.5": ("parziale", ["aveva abrogato le tariffe obbligatorie", "reviviscenza delle tariffe"], "Circolare del Consiglio nazionale ingegneri: l'art. 12 abroga la norma del DL 223/2006 che aveva abrogato le tariffe obbligatorie, con reviviscenza (oggi parametri). È il documento più utile. Non attribuisce la legge al Governo; la collega al lavoro della categoria."),
 "B1.2": ("nessuno", [], "Video sul ritiro NATO dall'Afghanistan: nulla su Gaza o sull'appello."),
 "B1.3": ("nessuno", [], "Scheda generica sul Ministero della Difesa: nulla sull'appello."),
 "B1.4": ("nessuno", [], CRYPTO), "B1.5": ("nessuno", [], CRYPTO),
 "B2.1": ("nessuno", [], CRYPTO), "B2.2": ("nessuno", [], "Guida a una piattaforma di criptovalute."), "B2.3": ("nessuno", [], CRYPTO), "B2.4": ("nessuno", [], CRYPTO),
 "C1.2": ("nessuno", [], "Corteo per la remigrazione e contro-corteo a Roma, 13 giugno 2026: altra città e altra data. Riporta «oltre 10mila» per il corteo e «diverse centinaia» per il contro-corteo. Non documenta Parma, il sindaco né 22.000."),
 "C1.5": ("nessuno", [], "Resoconto del Senato del 26/11/2026 sulla fiducia per l'Ilva: nulla su Parma o sulla remigrazione."),
 "C2.1": ("nessuno", [], "Scheda di un centro estetico."), "C2.3": ("nessuno", [], CRYPTO),
}
readable = {k for k, r in store.items() if "documento" in r}
assert set(J) == readable, set(J) ^ readable
flat = lambda t: " ".join(t.split()).lower()
for key, (_, marks, _note) in J.items():
    for mark in marks:
        assert flat(mark) in flat(store[key]["documento"]["text"]), (key, mark)
(EVAL / "giudizi_agente.json").write_text(json.dumps({k: {"utile": u, "brano_giusto": m, "annotazione": n} for k, (u, m, n) in J.items()}, ensure_ascii=False, indent=1), encoding="utf-8")
print("giudizi registrati:", len(J))
