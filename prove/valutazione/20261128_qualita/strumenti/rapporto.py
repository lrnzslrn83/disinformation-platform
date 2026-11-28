"""Compone giudizi.csv e rapporto.md dai registri della prova; i giudizi sono scritti qui, a mano."""
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
csv.field_size_limit(10**8)
V = Path("prove/valutazione/20261128_qualita")
CASES = [
    ("PDF-evento", "2026-11-11_seduta_475_verifica", "clm_cfa7da3aa92e497f00d3",
     "Questo Governo ha eliminato il bollo auto (fino a 80 kW) ed è il primo nella storia della Repubblica a farlo."),
    ("SRT-evento", "20261127_113310", "clm_8021d25efd7884c3c14d",
     "Il tentativo di Dubček in Cecoslovacchia (1968) provocò una sanguinosa restaurazione del dominio sovietico."),
    ("PDF-numero", "2026-11-11_seduta_475_verifica", "clm_810eb39c3c1e0f4cfd7e",
     "Bolletta sociale di Alleanza Verdi e Sinistra: 8,2 miliardi + 1 miliardo, pacchetto di circa 15."),
    ("SRT-numero", "20261127_113310", "clm_cf31d6d8d99eb807c532",
     "In Italia, fra anni Cinquanta e Sessanta, milioni di persone lasciarono le campagne; il ceto contadino scompare."),
    ("PDF-decisione", "2026-11-11_seduta_475_verifica", "clm_f1318727213f1e89e2ed",
     "Il Senato non ha approvato gli emendamenti identici 2.9 e 2.10 al DDL S.2045 (seduta 475, 11/11/2026)."),
]
OFF, REPEATS, PART, ALL, BLOCKED = ("fuori_tema", "ripete_la_dichiarazione", "documenta_in_parte", "documenta_tutto",
                                    "inaccessibile")
# (casella, frammento dell'URL) -> (giudizio, motivo, passaggio utile trovato leggendo il documento intero)
JUDGEMENTS = {
    ("PDF-evento", "editorialedomani"): (PART,
        "Documenta l'abolizione decisa dal Consiglio dei ministri (fino a 80 kW, annunciata come strutturale, ma per ora "
        "prevista per il 2027). Sul «primo» dice solo che Berlusconi la promise nel 2008 senza realizzarla: non esclude "
        "altri precedenti. Articolo di stampa, non l'atto.",
        "«Il suo governo ha abolito il bollo auto per le vetture di piccola e media potenza fino a 80 kilowattora» (sic); "
        "«Per ora, infatti, il taglio è previsto per il 2027»."),
    ("SRT-evento", "coinmarketcap.com/it/currencies/nexo"): (OFF, "Quotazione di una criptovaluta; nessun termine storico del claim.", ""),
    ("SRT-evento", "horecanews"): (OFF, "Software per ristoratori; nessun termine storico del claim.", ""),
    ("SRT-evento", "marsh.com"): (OFF, "Pagina commerciale di una società di consulenza; nessun termine storico del claim.", ""),
    ("PDF-numero", "asvis.it"): (OFF,
        "Piano sociale per il clima del GOVERNO (9,346 miliardi): altro soggetto e altro strumento. Alleanza Verdi e "
        "Sinistra e la bolletta sociale non compaiono («Alleanza» è nel nome di ASviS). Falso positivo.", ""),
    ("PDF-numero", "mase.gov.it/portale/-/"): (OFF,
        "Stesso piano del Governo (9,3 miliardi); AVS non compare. Falso positivo.", ""),
    ("PDF-numero", "mase.gov.it/portale/web/guest"): (OFF,
        "Stesso testo del documento precedente con un altro URL: falso positivo e doppione fra le evidenze.", ""),
    ("PDF-numero", "coinmarketcap.com/it/currencies/stage"): (OFF, "Quotazione di una criptovaluta.", ""),
    ("SRT-numero", "diesse.org"): (PART,
        "Studio divulgativo (2008) che cita Galeotti, Ginsborg e Istat: stima l'esodo e il calo degli attivi agricoli. "
        "Documenta «milioni» e il forte ridimensionamento, non la scomparsa del ceto. Fonte secondaria da risalire.",
        "«La popolazione attiva in agricoltura in Italia passa da 8.2 milioni […] nel 1951 a 5,6 milioni nel 1961 […] a "
        "3,7 milioni (19,3%) nel 1970»; «cifra indicativa dell'esodo totale variante tra 6,75 e 7,2 milioni di individui "
        "tra il 1951 e 1970»."),
    ("SRT-numero", "corriere.it"): (OFF, "Articolo del 2015 sui nuovi contadini; «anni Sessanta» riguarda le comunità hippy.", ""),
    ("SRT-numero", "governo.it/en/node/31579"): (OFF, "Messaggio del 2026 alla Croce Rossa.", ""),
    ("SRT-numero", "www.governo.it/it/articolo/assemblea"): (OFF, "Stesso messaggio alla Croce Rossa, altro URL.", ""),
    ("SRT-numero", "//governo.it/it/articolo/assemblea"): (OFF, "Stesso messaggio alla Croce Rossa, terzo URL.", ""),
    ("PDF-decisione", "avvisopubblico"): (OFF, "Elenco di progetti di legge: né il DDL 2045 né gli emendamenti 2.9/2.10.", ""),
    ("PDF-decisione", "camera.it/leg19/126"): (OFF, "Scheda di un altro progetto di legge della Camera.", ""),
}


def judgement(label, url):
    found = [value for (case, fragment), value in JUDGEMENTS.items() if case == label and fragment in url]
    assert len(found) == 1, (label, url, len(found))
    return found[0]


def cell(text, limit=0):
    text = " ".join(str(text or "").split()).replace("|", "\\|")
    return text if not limit or len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + " …"


ledger = json.loads((V / "chiamate_tavily.json").read_text(encoding="utf-8"))
assert len(ledger) == 10
rows, sections, states, verdicts = [], [], Counter(), Counter()
for label, folder, claim_id, fact in CASES:
    d = V / "copie" / folder
    read = lambda name: [r for r in csv.DictReader(open(d / f"{name}.csv", encoding="utf-8-sig", newline="")) if r["claim_id"] == claim_id]
    claim, evidence = read("fact_checking_senato")[0], read("evidenze_senato")
    lines = [f"## {label} — `{claim_id}`", "", f"**Citazione:** «{claim['citazione']}»", "", f"**Fatto da controllare:** {fact}", ""]
    for number, attempt in enumerate(read("tentativi_senato"), start=1):
        entries = json.loads(attempt["risultati"] or "[]")
        lines += [f"### Ricerca {number} ({attempt['strategia']}) — esito del flusso: `{attempt['outcome']}`", "",
                  f"**Query:** `{attempt['query']}`", ""]
        if not entries:
            lines += ["Nessun URL restituito: la chiamata è stata consumata senza documenti.", ""]
            continue
        lines += ["| Documento | Letto? | Passaggio esaminato dal flusso | Decisione del selettore | Mio giudizio |",
                  "|---|---|---|---|---|"]
        for e in entries:
            url, state = e["url"], e["stato"]
            states[state] += 1
            passage, extra = "", ""
            if state in ("scartato", "raccolto"):
                verdict, why, extra = judgement(label, url)
                if state == "raccolto":
                    row = next(r for r in evidence if r["url"] == url)
                    passage = row["brano_pertinente"]
                    decision = f"{row['relazione']}, copertura {row['copertura']}"
                else:
                    passage = e.get("brano_esaminato", "")
                    decision = f"scartato: {cell(e.get('motivo'), 170)}"
                mine = f"**{verdict}** — {why}" + (f" Passaggio utile nel documento: {extra}" if extra else "")
                verdicts[state, verdict] += 1
                opened = "sì"
            elif state == "errore_recupero":
                verdict = BLOCKED
                reason = str(e.get("motivo", ""))
                why = ("verifica anti-bot di senato.it (HTTP 202), non aggirata" if "waf-action=challenge" in reason else
                       "HTTP 404" if "HTTP 404" in reason else "solo menu e piè di pagina (video)")
                decision, mine, opened = "non recuperato", f"**{verdict}** — {why}.", "no"
                verdicts[state, verdict] += 1
            else:
                verdict, why, decision, mine, opened = "non_valutato", "oltre MAX_DOCUMENTS_PER_ATTEMPT=3", "non aperto (limite di 3)", "non valutato", "no"
            lines.append(f"| {cell(e.get('titolo'), 80)}<br><{url}> | {opened} | {cell(passage, 260) or '—'} | {cell(decision)} | {cell(mine)} |")
            rows.append({"natura": "valutazione_della_prova_non_revisione_umana", "casella": label, "claim_id": claim_id,
                         "strategia": attempt["strategia"], "query": attempt["query"], "url": url, "stato_flusso": state,
                         "giudizio": verdict, "motivo": why, "passaggio_utile": extra})
        lines.append("")
    local = claim.get("riscontro_pdf_locale")
    if local:
        local = json.loads(local)
        why = ("Registra l'esito sull'oggetto esatto. È la stessa fonte da cui è estratto il claim: prova la decisione, "
               "non è un riscontro indipendente.")
        lines += ["### Riscontro sul PDF locale (senza ricerca)", "", "| Documento | Passaggio | Decisione del flusso | Mio giudizio |",
                  "|---|---|---|---|",
                  f"| {local['file']}, pagina {local['pagine']} | {cell(local['brano'])} | copertura {local['copertura']} | "
                  f"**{ALL}** — {why} |", ""]
        rows.append({"natura": "valutazione_della_prova_non_revisione_umana", "casella": label, "claim_id": claim_id,
                     "strategia": "pdf_locale", "query": "", "url": local["file"], "stato_flusso": "riscontro_pdf_locale",
                     "giudizio": ALL, "motivo": why, "passaggio_utile": local["brano"]})
    lines += [f"**Stato nel flusso dopo la prova:** esito proposto `{claim['esito_proposto']}`, ricerca "
              f"`{claim['stato_ricerca']}`, revisione `{claim['stato_revisione']}`, esito umano vuoto: "
              f"{'sì' if not claim['esito_umano'] else 'no'}.", ""]
    sections.append("\n".join(lines))

with (V / "giudizi.csv").open("w", encoding="utf-8-sig", newline="") as handle:
    writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)

HEAD = """# Qualità del fact-checking del Senato: prova su 5 claim (28/11/2026)

I giudizi sono la **valutazione di questa prova**, fatta da Claude leggendo i testi salvati: non sono revisioni umane e
non sono scritti nei CSV della pipeline. Criterio: [criterio.md](criterio.md). Campione e requisiti delle fonti,
scritti prima della ricerca: [campione.md](campione.md). 10 richieste Tavily su 10 ([registro](chiamate_tavily.json)),
LLM spenti, flusso eseguito su copie. Ogni claim ha avuto due ricerche: nessuno è stato chiuso dal flusso e ogni
claim ha ancora strategie non provate. Nessuno aveva risultati salvati da riusare.

## Numeri

- URL restituiti: {total}. Letti: {read_n}. Non recuperati: {failed}. Non aperti per il limite di 3: {unopened}.
- Accettati dal flusso: {accepted}, tutti fuori tema (due sono lo stesso testo).
- Scartati: {rejected}. Di questi, documentano in parte il fatto: {false_rejects}. Gli altri sono fuori tema.
- Nessun documento letto ripete soltanto la dichiarazione.
- Cinque ricerche con domini «ufficiali» (la seconda di ogni claim): nessun documento utile (due senza risultati, una
  con la stessa pagina sulla Croce Rossa tre volte, una con il piano del Governo al posto di AVS, una tutta bloccata).

## Dove si perde l'informazione

| Claim | Primo punto in cui si perde ciò che serve | Che cosa contribuisce |
|---|---|---|
| PDF-evento | **Scelta del passaggio:** l'articolo utile è letto e scartato | Estrazione: «l'ha fatto» non risolto; «bollo» sta solo nel contesto, e le parole si contano sulla sola frase principale |
| SRT-evento | **Trascrizione**, attraverso la query: tre pagine estranee, poi zero | La query copia «Dukecek», «Acecoslovacchia», «domino soggetico». La sonda mostra che il selettore accetterebbe una pagina corretta |
| PDF-numero | **Query:** arrivano solo pagine sul piano del Governo | Soggetto solo nel contesto; dominio «gov.it» inadatto a una proposta di partito. Poi il selettore accetta 3 pagine senza AVS |
| SRT-numero | **Scelta del passaggio:** il PDF con le cifre è letto e scartato | Estrazione: il contesto salvato comincia a metà frase e perde «negli anni cinquanta che l'Italia cambia volto», assente quindi dalla query; domini governativi per un dato storico. Anche la sola sezione giusta viene scartata |
| PDF-decisione | **Accesso:** quattro pagine di senato.it bloccate | Estrazione e query corrette. Il PDF locale copre tutta la decisione, senza indipendenza |

**Nel campione il punto più frequente è la decisione del selettore:** decide male in 3 claim su 5 (due falsi scarti e,
su un terzo claim, tre falsi positivi). Trascrizione, query e accesso sono ciascuno il primo punto di perdita di un
claim. Con 5 claim sono indicazioni su dove guardare, non frequenze della pipeline.

**A monte (campionamento):** per arrivare a 5 claim ne ho letti 25 e scartati 20: 14 opinioni o intenzioni, 6 non del
tipo della casella. Fra gli esempi, «60.000 morti ogni anno» è classificato come fatto generico e una frase con «Euro 5»
come dato quantitativo. Questo misura il rumore nei bacini, non il richiamo dell'estrazione.

**Trascrizione, nei due claim SRT scelti** (confronto con un secondo modello, non con l'ascolto): in Dubček sono errati
il nome e «sovietico»; nell'esodo l'errore («la delle») non cambia il fatto, e il secondo modello sbaglia di più
(«israeliani» per «gli italiani»).

## Sonde sul selettore (offline, non sono risultati della prova)

Dettaglio in [diagnosi_selettore.txt](diagnosi_selettore.txt). Con il selettore invariato: la sola sezione sull'esodo
è scartata (2 parole su 10, ne servono 4; «Italia» non trovata nel brano valutato), anche correggendo «dalle
campagne»; un testo **inventato** su Dubček è accettato anche con il claim trascritto male; con il nome corretto il
selettore lo spezza in «Dub» al carattere «č» e lo dichiara non dimostrato.

## Quale correzione merita di essere fatta

**Proposta: far contare il soggetto o l'oggetto del fatto, ricavato dal contesto, sia per accettare sia per scartare.**
Oggi la pertinenza si misura sulle parole della frase principale. Nel bollo l'oggetto non c'è e il documento giusto
cade; in AVS il soggetto non è richiesto e documenti su un altro soggetto passano. È una sola causa con effetti
opposti, su 2 claim.

**Come misurarla senza nuove chiamate:** sui {read_n} documenti salvati, l'articolo sul bollo deve diventare candidato,
i 3 sul piano del Governo devono essere scartati e gli altri fuori tema restare scartati; poi vanno ripetuti i test e il
riesame delle evidenze salvate della 475. Sono esempi usati per trovare il problema: serve poi un campione nuovo.

**Che cosa non risolverebbe:** il falso scarto sull'esodo (parole diverse per lo stesso fatto: «emigranti»,
«spopolamento» invece di «fuggono»), la trascrizione dei nomi e il blocco di senato.it. La strategia con domini
ufficiali merita una seconda misura: qui è costata metà del budget senza documenti utili.

## Limiti

Cinque claim, un solo campione e due ricerche ciascuno. Un solo valutatore, che non ha ascoltato l'audio. Dei {unopened}
URL non aperti non si sa nulla. Le pagine bloccate non sono state aggirate né sostituite con gli estratti del provider.
Il testo dei documenti è quello estratto dal flusso, in [documenti_letti/](documenti_letti/).
"""
fill = {"total": sum(states.values()), "read_n": states["scartato"] + states["raccolto"], "failed": states["errore_recupero"],
        "unopened": states["oltre_limite"], "accepted": states["raccolto"], "rejected": states["scartato"],
        "false_rejects": verdicts["scartato", PART] + verdicts["scartato", ALL]}
assert verdicts["raccolto", OFF] == states["raccolto"] == 3 and fill["false_rejects"] == 2
assert verdicts["scartato", OFF] == states["scartato"] - 2
(V / "rapporto.md").write_text(HEAD.format(**fill) + "\n" + "\n".join(sections), encoding="utf-8")
print(fill)
print(dict(verdicts))
