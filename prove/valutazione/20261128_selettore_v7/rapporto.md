# Selettore v7 su sei claim nuovi: confronto con la v6 (28/11/2026)

**Esito.** La regola nuova si è attivata in 0 casi su 6. Sui 19 documenti leggibili le due versioni danno risultati
identici in tutti i campi confrontati (categoria, motivo, brano, copertura, parti coperte e scoperte, elementi,
relazione). Nessun miglioramento e nessun peggioramento.

## Come è stata fatta

- Versioni congelate prima della scelta (`congelato/`, `versioni.sha256`); LLM spenti; codice non ritoccato.
- Scelta: [criterio](criterio.md) e [campione](campione.md), fissati prima di query ed esecuzioni. La scelta e i giudizi
  sono dell'agente, che ha scritto anche le regole v7: l'ordine per hash limita la discrezionalità, ma non è una
  valutazione cieca.
- SRT: i claim SRT già elaborati erano tutti comparsi in controlli precedenti. Ho trascritto i minuti 2–23 di
  `senato_1h` (Whisper `base`, mai usati prima) ed estratto 56 claim. Solo per il fenomeno B c'era un claim SRT idoneo.
- 6 chiamate Tavily su 6 autorizzate, tutte riuscite ([registro](chiamate_tavily.json)), prima query della pipeline,
  identica fra v6 e v7. 30 risultati: 19 leggibili, 11 no (403, 404, pagine senza testo utile, verifica anti-bot di
  senato.it, non aggirata).
- Ho scaricato tutti i 5 risultati per claim; il flusso normale ne apre 3. Nei 19 leggibili, 11 stanno nei primi 3
  e 8 in posizione 4–5.
- [Giudizi](giudizi_agente.json) registrati prima di eseguire i selettori (`giudizi_prima_dei_selettori.sha256`). I
  documenti in tema sono stati letti nei punti rilevanti; per quelli estranei ho controllato titolo, apertura e termini
  del claim, anche nel resoconto lungo del 2016.

## Prima e dopo, per claim

| Claim | Che cosa dovrebbe provare la fonte | Leggibili (utili) | Candidati v6 → v7 | Regola nuova | Perché non si attiva |
|---|---|---|---|---|---|
| A1 «questa previsione è stata indebolita» | modifica alla Camera della garanzia di equità del compenso | 4 (0) | 0 → 0 | no | La ripresa «questa previsione» non è fra quelle trattate (solo «fare») |
| A2 «Lo ha fatto con la legge 49/2023» | il Governo ha posto fine agli effetti dell'abolizione delle tariffe con quella legge | 3 (3, parziali) | 3 → 3 | no | Riconosce «Lo ha fatto», ma non estrae «a mettere fine ai disastri»: vuole un articolo dopo l'infinito, e «mettere» non è fra i verbi elencati. Non segnala neppure l'ambiguità |
| B1 «L'intervento umanitario che propongono» | appello di La Valle, Riccardi e Zagrebelsky per navi disarmate a Gaza | 4 (0) | 0 → 0 | no | La frase non nomina chi propone e il contesto non viene passato al selettore; i tre nomi mancano anche nella query |
| B2 «l'ufficio di presidenza … ha deciso di andare avanti» (SRT) | decisione di quell'organo sulla relazione mafia-appalti | 4 (0) | 0 → 0 | no | Nessun soggetto riconosciuto. Causa probabile: l'inciso, in parte storpiato dalla trascrizione, fra organo e verbo (vedi sonda sotto) |
| C1 «22.000 persone» | quella piazza di Parma, il promotore, la cifra | 2 (0) | 0 → 0 | no | La regola sulle quantità vale solo per «migliaia/milioni» senza cifre |
| C2 «solo mille persone» | piazza per la remigrazione a Parma: circa mille, saluto romano | 2 (0) | 0 → 0 | no | «mille» non è fra le quantità trattate |

C1 e C2 vengono dallo stesso passo dello stesso intervento e non sono prove indipendenti.

## Per tipo di claim

| Tipo | Attivazioni | Decisioni o brani migliorati | Peggiorati | Recupero di una fonte utile | Falsi positivi (v6 / v7) |
|---|---|---|---|---|---|
| A, oggetto dal contesto | 0/2 | 0 | 0 | misurabile solo su A2 | 0/4 / 0/4 (A1) |
| B, soggetto preciso | 0/2 | 0 | 0 | **non misurato** | 0/8 / 0/8 |
| C, quantità di persone | 0/2 | 0 | 0 | **non misurato** | 0/4 / 0/4 |

I 16 documenti non utili sono tutti scartati. È un controllo debole: 13 sono del tutto estranei (criptovalute, un
centro estetico, un video sull'Afghanistan e simili). I confronti più vicini sono tre: un resoconto del 2016
sull'equo compenso dei giornalisti (A1.1), un resoconto del Senato sull'Ilva (C1.5, solo contesto generico) e
soprattutto l'articolo sul corteo per la remigrazione **a Roma il 13 giugno 2026** (C1.2). Quest'ultimo è scartato da
entrambe perché ha 3 parole utili su 10 invece di 4, non perché riconosca che città e data sono diverse; nel record
scartato la parte sulla manifestazione risulta anche «coperta».

## I tre documenti utili (tutti per A2), identici in v6 e v7

| Documento (posizione) | Che cosa documenta (giudizio dell'agente) | Brano giusto? | Copertura valutata bene? |
|---|---|---|---|
| [BibLus](https://biblus.acca.it/come-si-calcola-equo-compenso) (2) | contenuto della L. 49/2023; liberalizzazione delle tariffe nel 2006 | **In parte**: identifica la legge, non il passaggio sul 2006 | **No** |
| [testo della legge](https://www.bosettiegatti.eu/info/norme/statali/2023_0049.htm) (4, oltre il limite) | l'art. 12 abroga la norma del DL 223/2006 | **No**: sceglie la disposizione deontologica, non l'art. 12 | **No** |
| [circolare CNI](http://cni-online.it/Home/Details/17611) (5, oltre il limite) | quell'abrogazione e il ritorno delle tariffe, oggi «parametri» | **Sì** | **No** |

Tutti restano «candidata, copertura parziale», quindi nessuno diventa un verdetto. La copertura però è **sovrastimata**:
tutti indicano come coperta l'intera proposizione «Lo ha fatto con la legge 21 aprile 2023, n. 49…». Nessuno dei tre
documenta che sia stato il Governo, e l'attribuzione al Governo non compare fra le parti scoperte. Solo per BibLus il
record segnala che manca ciò a cui rimanda «Lo». Con il limite normale di 3 risultati sarebbe stato aperto solo il
primo dei tre.

Proposta futura, azione compiuta e attribuzione ad altri: **non verificabili** su questo campione, perché per B1 e B2
non è arrivato alcun documento sul fatto. Su A2 l'attribuzione al Governo non viene controllata da nessuna versione.

## Sonde diagnostiche (frasi semplificate da me, fuori dal confronto)

- «L'ufficio di presidenza della Commissione Antimafia ha deciso di andare avanti…»: il soggetto letto è «Commissione
  Antimafia», cioè un organo diverso, e la regola comunque non si attiva. Togliere l'errore di trascrizione non basta.
- «Il sindaco di Parma ha promosso una manifestazione…»: la regola si attiva con soggetto **«Parma»** invece del
  sindaco. È un rischio di attribuzione sbagliata non osservato nei documenti del campione.

## Che cosa si può dire

- Su questi sei claim la v7 non cambia nulla rispetto alla v6. Non c'è prova di un beneficio, né di un danno.
- I miglioramenti visti sui casi noti non si sono estesi a sei claim scelti per fenomeno senza guardare le regole. La
  causa osservata è che le forme riconosciute sono troppo strette. Sei casi non permettono di stimare con quale
  frequenza la regola si attiverà.
- La capacità di recuperare una fonte utile resta non misurata per B, C e A1. La ricerca ha prodotto quasi solo pagine
  estranee; non ho provato quale ne sia la causa.
- La sovrastima della copertura in A2 è un difetto presente in entrambe le versioni.

## Limiti della prova

Sei claim, due dei quali correlati; un solo SRT; documenti utili per un solo claim; selezione e giudizi dello stesso
agente che ha scritto la v7. Ora questo campione è noto: **se servirà a correggere il codice, non potrà più valere come
prova indipendente.** Non ho ritoccato il codice, ripubblicato indice o dashboard, né modificato i file preesistenti
del progetto (controllo con hash). Le sedute PDF sono state lette da copie in `sessioni/`.

## File

`esiti_v6.json`, `esiti_v7.json` (brani completi), `documenti.json` (gli stessi testi passati alle due versioni),
`regole_v7.json`, `strumenti/` (`valuta.py v6|v7` e `diagnosi.py` rieseguibili senza rete; `cerca.py` non ripete le
ricerche registrate). L'insieme dei claim idonei è conservato in `idonei.json`: rifare oggi l'inventario escluderebbe il
campione, che nel frattempo è stato letto.
