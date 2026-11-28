"""Claim e brani NUOVI, costruiti, con il giudizio atteso fissato PRIMA di scrivere le due modifiche.

Valutazione dell'agente, non revisione umana. Autore dei casi e del codice è lo stesso: non è una prova cieca.

Attese per ogni caso:
  candidata     True / False: la fonte deve restare candidata?
  documentate   frammenti che devono risultare fra le parti documentate
  aperte        frammenti che NON devono risultare fra le parti documentate
  nel_brano     frammenti che il brano scelto deve contenere (solo se candidata)
  numero        "assente" | "diverso" | "": che cosa deve dire il motivo sul numero di emendamento
  attribuzione  True / False / None (None: non valutata)
  riferimento   True / False / None
  pertinente    True se, secondo il mio giudizio, la fonte è utile al claim (serve per contare recuperi e perdite)
"""


def case(code, group, note, claim, text, candidata, pertinente, documentate=(), aperte=(), nel_brano=(), numero="",
         attribuzione=None, riferimento=None):
    return {"id": code, "gruppo": group, "nota": note, "claim": claim, "testo": text, "attese": {
        "candidata": candidata, "pertinente": pertinente, "documentate": list(documentate), "aperte": list(aperte),
        "nel_brano": list(nel_brano), "numero": numero, "attribuzione": attribuzione, "riferimento": riferimento}}


# --- 1. Emendamenti ------------------------------------------------------------------------------
# Atto del claim: S. 1832 (gestione dei rifiuti portuali), mai usato prima.
HEAD = "Seguito della discussione del disegno di legge: (1832) Disposizioni sui rifiuti raccolti nei porti. "
PORTS = {"nucleo": "Passiamo all'emendamento 3.4, su cui la Commissione bilancio ha formulato un parere contrario per mancanza di coperture.",
         "contesto": [], "atti": ["1832"], "oratore": "VERDI"}
RIGHT = ("Passiamo all'emendamento 3.4, su cui la Commissione bilancio ha formulato un parere contrario per mancanza di "
         "coperture.")
WRONG = ("Passiamo all'emendamento 3.1, su cui la Commissione bilancio ha formulato un parere contrario per mancanza di "
         "coperture.")
FILL = ("Il relatore ha poi illustrato il calendario dei lavori della settimana. La seduta è stata sospesa per venti "
        "minuti. Alla ripresa la Presidenza ha comunicato l'elenco dei senatori in congedo. ")
ABSENT = ("Il testo sui rifiuti raccolti nei porti torna in Aula. La Commissione bilancio ha formulato un parere "
          "contrario per mancanza di coperture su una delle proposte di modifica.")
OTHER_ACT = ("Seguito della discussione del disegno di legge: (907) Norme sugli impianti sportivi. " + RIGHT)

CASES = [
    case("E1", "emendamenti", "solo il numero giusto", PORTS, HEAD + RIGHT, True, True,
         documentate=["emendamento 3.4", "parere contrario"], nel_brano=["3.4"]),
    case("E2", "emendamenti", "solo un numero diverso", PORTS, HEAD + WRONG, False, False,
         aperte=["emendamento 3.4", "parere contrario"], numero="diverso"),
    case("E3", "emendamenti", "entrambi; la frase giusta è lontana e viene dopo quella sbagliata", PORTS,
         HEAD + WRONG + " " + FILL + RIGHT, True, True,
         documentate=["emendamento 3.4", "parere contrario"], nel_brano=["emendamento 3.4"]),
    case("E4", "emendamenti", "entrambi; il fatto è dell'altro numero, il 3.4 è solo annunciato", PORTS,
         HEAD + WRONG + " " + FILL + "Passiamo all'emendamento 3.4, presentato dal senatore Neri. " + FILL, False, False,
         aperte=["parere contrario"]),
    case("E5", "emendamenti", "nella stessa frase due numeri con esiti opposti; il contrario è del 3.1", PORTS,
         HEAD + "La Commissione bilancio ha formulato un parere contrario per mancanza di coperture sull'emendamento 3.1, "
         "mentre sull'emendamento 3.4 il parere è non ostativo.", False, False, aperte=["parere contrario"]),
    case("E6", "emendamenti", "numero assente", PORTS, HEAD + ABSENT, True, True,
         aperte=["emendamento 3.4"], numero="assente"),
    case("E7", "emendamenti", "numero giusto di un altro atto", PORTS, OTHER_ACT, False, False,
         aperte=["emendamento 3.4", "parere contrario"]),
    case("E8", "emendamenti", "prima il 3.4 di un altro atto, poi quello giusto", PORTS,
         OTHER_ACT.replace("mancanza di coperture", "mancanza di coperture finanziarie") + " " + FILL + HEAD + RIGHT,
         True, True, documentate=["emendamento 3.4", "parere contrario"], nel_brano=["1832"]),
    case("E9", "emendamenti", "il parere è nella frase successiva al numero", PORTS,
         HEAD + "Passiamo all'emendamento 3.4. Su di esso la Commissione bilancio ha formulato un parere contrario per "
         "mancanza di coperture.", True, True, documentate=["parere contrario"], nel_brano=["3.4", "parere contrario"]),
    case("E10", "emendamenti", "elenco che comprende il numero", PORTS,
         HEAD + "Sugli emendamenti 3.2, 3.4 e 3.7 la Commissione bilancio ha formulato un parere contrario per mancanza "
         "di coperture.", True, True, documentate=["parere contrario"], nel_brano=["3.4"]),
    case("E11", "emendamenti", "forma abbreviata «em.»", PORTS,
         HEAD + "Sull'em. 3.4 la Commissione bilancio ha formulato un parere contrario per mancanza di coperture.",
         True, True, documentate=["parere contrario"], nel_brano=["3.4"]),
    case("E12", "emendamenti", "intervallo che comprende il numero senza scriverlo", PORTS,
         HEAD + "Sugli emendamenti da 3.1 a 3.6 la Commissione bilancio ha formulato un parere contrario per mancanza di "
         "coperture.", True, True, aperte=["emendamento 3.4"]),
    case("E13", "emendamenti", "3.40 non è 3.4", PORTS,
         HEAD + RIGHT.replace("3.4,", "3.40,"), False, False, aperte=["emendamento 3.4"], numero="diverso"),
    case("E14", "emendamenti", "un importo 3.4 non è l'emendamento", PORTS,
         HEAD + "Per i porti servono 3.4 miliardi. " + WRONG, False, False, aperte=["emendamento 3.4"], numero="diverso"),
]


# --- 2. «Lo ha fatto» ------------------------------------------------------------------------------
def referred(core, context, speaker="BRUNO"):
    return {"nucleo": core, "contesto": context, "atti": [], "oratore": speaker}


RIVER = referred(
    "Lo ha fatto con la delibera n. 58 sulla sicurezza degli argini, senza chiedere un euro ai residenti.",
    ["È stata la Provincia di Verbania a mettere fine agli allagamenti provocati dal torrente San Bernardino nelle "
     "frazioni basse."])
PLAIN_RIVER = "agli allagamenti provocati dal torrente San Bernardino nelle frazioni basse."
BUS = referred(
    "Lo ha fatto in poche settimane, nonostante le proteste di chi preferiva rinviare ogni decisione.",
    ["La giunta regionale del Molise ha ripristinato le corse notturne degli autobus fra Campobasso e Termoli."])
LIBRARY = referred(
    "E vuole farlo prima dell'estate, secondo quanto annunciato ai cittadini nelle scorse assemblee.",
    ["Il Comune di Rovigo intende riaprire la biblioteca del quartiere Commenda."])
TWO = referred(
    "Lo ha fatto con la delibera n. 58, senza chiedere un euro ai residenti.",
    ["La Provincia ha deciso di mettere fine agli allagamenti del torrente.",
     "Ha anche voluto chiudere il vecchio ponte di legno."])
COORDINATED = referred(
    "Lo ha fatto con una sola delibera, senza chiedere un euro ai residenti.",
    ["La Provincia ha chiuso il vecchio ponte di legno e raddoppiato il pedaggio del traghetto."])
SRT_RIVER = referred(RIVER["nucleo"], RIVER["contesto"], speaker="")  # senza diarizzazione: intervento non garantito

CASES += [
    case("R1", "riferimento", "sola frase con attribuzione esplicita", RIVER,
         "È stata la Provincia di Verbania a mettere fine " + PLAIN_RIVER, True, True,
         attribuzione=True, riferimento=True, aperte=["delibera"]),
    case("R2", "riferimento", "stessa azione, altra forma verbale, autore taciuto", RIVER,
         "Con i nuovi argini è stata messa fine " + PLAIN_RIVER, True, True, attribuzione=False, riferimento=True),
    case("R3", "riferimento", "attribuzione esplicita in una pagina con testo estraneo intorno", RIVER,
         FILL + "La Provincia di Verbania ha messo fine " + PLAIN_RIVER + " " + FILL, True, True,
         nel_brano=["ha messo fine"], attribuzione=True, riferimento=True),
    case("R4", "riferimento", "promessa", RIVER,
         "La Provincia di Verbania ha promesso di mettere fine " + PLAIN_RIVER, False, False,
         attribuzione=False, riferimento=False),
    case("R5", "riferimento", "negazione", RIVER,
         "La Provincia di Verbania non ha messo fine " + PLAIN_RIVER, False, False,
         attribuzione=False, riferimento=False),
    case("R6", "riferimento", "stesso verbo, altro fatto", RIVER,
         "La Provincia di Verbania ha messo fine alle polemiche sulle frazioni basse e sul torrente San Bernardino.",
         False, False, attribuzione=False, riferimento=False),
    case("R7", "riferimento", "stesso verbo, oggetto del tutto diverso", RIVER,
         "La Provincia di Verbania ha messo fine al contratto di tesoreria con la banca.", False, False,
         attribuzione=False, riferimento=False),
    case("R8", "riferimento", "altro autore", RIVER,
         "È stato il Genio civile a mettere fine " + PLAIN_RIVER, True, True, attribuzione=False, riferimento=True),
    case("R9", "riferimento", "antecedente al passato con participio, verbo fuori dagli elenchi", BUS,
         "La giunta regionale del Molise ha ripristinato le corse notturne degli autobus fra Campobasso e Termoli.",
         True, True, riferimento=True),
    case("R10", "riferimento", "stesso verbo, altro oggetto, antecedente al participio", BUS,
         "La giunta regionale del Molise ha ripristinato il contributo per le mense scolastiche di Campobasso.",
         False, False, riferimento=False),
    case("R11", "riferimento", "«vuole farlo»: la fonte riporta l'intenzione", LIBRARY,
         "Il Comune di Rovigo intende riaprire la biblioteca del quartiere Commenda entro giugno.", True, True,
         riferimento=True),
    case("R12", "riferimento", "due azioni nel contesto: antecedente ambiguo, nessun recupero", TWO,
         "La Provincia ha deciso di mettere fine agli allagamenti del torrente.", False, True),
    case("R13", "riferimento", "azioni coordinate: antecedente ambiguo, nessun recupero", COORDINATED,
         "La Provincia ha chiuso il vecchio ponte di legno.", False, True),
    case("R14", "riferimento", "SRT: stesso intervento non garantito, nessun recupero", SRT_RIVER,
         "È stata la Provincia di Verbania a mettere fine " + PLAIN_RIVER, False, True),
    case("R15", "riferimento", "parafrasi con altro verbo: attesa utile, può essere persa", RIVER,
         "La Provincia di Verbania ha risolto il problema delle esondazioni del San Bernardino nelle frazioni basse.",
         True, True, attribuzione=False),
]
