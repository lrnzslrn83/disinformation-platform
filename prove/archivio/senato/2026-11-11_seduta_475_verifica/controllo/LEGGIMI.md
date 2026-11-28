# Controlli della seduta 475

## Rigenerati dal notebook a ogni esecuzione
`controllo_citazioni.csv`, `controllo_tentativi.csv`, `controllo_passaggi.csv`, `controllo_query.csv`
(le query dei claim ancora da cercare) e `controllo_fonti.csv` (ogni URL restituito: stato, motivo, brano; per le
ricerche fatte con le versioni precedenti, che non registravano lo stato, resta vuoto)
(codice condiviso in `workers/controlli_seduta.py`). La coda di lavoro è `../da_riesaminare.csv`.

## Documentazione storica di questa verifica (non va rigenerata)
| File | Contenuto |
| --- | --- |
| `prova_live_20261128_111851/` | prima prova live (10 chiamate Tavily): stato iniziale, registro del kernel, richieste di rete e report delle fonti, tutti **precedenti** al riesame con il selettore 3 |
| `confronto_selezione.md` | brani scelti dal vecchio e dal nuovo selettore sugli stessi documenti in cache |
| `confronto_query.md` | query prima e dopo su esempi scelti, con lettura di Claude |
| `confronto_estrazione.md` / `.py` | confronto prima/dopo dell'estrattore (versione a 533 claim) |
| `campione_fonti.md` / `.csv`, `campione_fonti.py`, `scrivi_tabella.py` | campione di fonti commentato (giudizi di Claude, non revisione umana) |
| `correzioni_pagine.csv`, `pagine_citazioni.py` | le 11 pagine corrette nei vecchi claim |
| `tentativi_ripetuti.csv`, `classifica_tentativi.py` | classificazione delle 593 righe ripetute |
| `origine_passaggi.csv`, `origine_passaggi.py` | provenienza dei 659 passaggi salvati |

Questi script sono stati scritti quando il CSV conteneva solo i vecchi claim: oggi leggerebbero anche i nuovi,
quindi non vanno usati per controllare altre sedute o l'estrazione corrente. In particolare non usare
`pagine_citazioni.py --scrivi`.

In `../` restano, solo come riferimento storico, `processo_fact_check.py` e `claim_estratti_resoconto.csv`.
**L'estrattore in uso è `workers/resoconto_senato.py`** e il notebook non richiama il vecchio script.
Rispetto ai 533 claim: 532 hanno lo stesso ID; è escluso l'annuncio "passiamo alla votazione finale" e due
affermazioni ("dichiara improponibili", "Essendo stato accolto…") sono ora decisioni.
