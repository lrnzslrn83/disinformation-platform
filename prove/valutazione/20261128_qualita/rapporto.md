# Qualità del fact-checking del Senato: prova su 5 claim (28/11/2026)

I giudizi sono la **valutazione di questa prova**, fatta da Claude leggendo i testi salvati: non sono revisioni umane e
non sono scritti nei CSV della pipeline. Criterio: [criterio.md](criterio.md). Campione e requisiti delle fonti,
scritti prima della ricerca: [campione.md](campione.md). 10 richieste Tavily su 10 ([registro](chiamate_tavily.json)),
LLM spenti, flusso eseguito su copie. Ogni claim ha avuto due ricerche: nessuno è stato chiuso dal flusso e ogni
claim ha ancora strategie non provate. Nessuno aveva risultati salvati da riusare.

## Numeri

- URL restituiti: 37. Letti: 15. Non recuperati: 8. Non aperti per il limite di 3: 14.
- Accettati dal flusso: 3, tutti fuori tema (due sono lo stesso testo).
- Scartati: 12. Di questi, documentano in parte il fatto: 2. Gli altri sono fuori tema.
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

**Come misurarla senza nuove chiamate:** sui 15 documenti salvati, l'articolo sul bollo deve diventare candidato,
i 3 sul piano del Governo devono essere scartati e gli altri fuori tema restare scartati; poi vanno ripetuti i test e il
riesame delle evidenze salvate della 475. Sono esempi usati per trovare il problema: serve poi un campione nuovo.

**Che cosa non risolverebbe:** il falso scarto sull'esodo (parole diverse per lo stesso fatto: «emigranti»,
«spopolamento» invece di «fuggono»), la trascrizione dei nomi e il blocco di senato.it. La strategia con domini
ufficiali merita una seconda misura: qui è costata metà del budget senza documenti utili.

## Limiti

Cinque claim, un solo campione e due ricerche ciascuno. Un solo valutatore, che non ha ascoltato l'audio. Dei 14
URL non aperti non si sa nulla. Le pagine bloccate non sono state aggirate né sostituite con gli estratti del provider.
Il testo dei documenti è quello estratto dal flusso, in [documenti_letti/](documenti_letti/).

## PDF-evento — `clm_cfa7da3aa92e497f00d3`

**Citazione:** «Però, quanti Governi in passato, in campagna elettorale, hanno promesso di eliminare il bollo auto? Questo è il primo Governo, nella storia della nostra Repubblica, che effettivamente l'ha fatto, quindi è sicuramente un'iniziativa utile.»

**Fatto da controllare:** Questo Governo ha eliminato il bollo auto (fino a 80 kW) ed è il primo nella storia della Repubblica a farlo.

### Ricerca 1 (precisa) — esito del flusso: `nessuna_evidenza_pertinente`

**Query:** `Questo è il primo Governo, nella storia della nostra Repubblica, che effettivamente l'ha fatto, quindi è sicuramente un'iniziativa utile — quanti Governi in passato, in campagna elettorale, hanno promesso di eliminare il bollo auto?`

| Documento | Letto? | Passaggio esaminato dal flusso | Decisione del selettore | Mio giudizio |
|---|---|---|---|---|
| Legislatura 19ª - Aula - Resoconto stenografico della seduta n. 475 del …<br><https://www.senato.it/show-doc?leg=19&tipodoc=Resaula&id=1528094&idoggetto=0&part=doc_dc> | no | — | non recuperato | **inaccessibile** — verifica anti-bot di senato.it (HTTP 202), non aggirata. |
| Meloni abolisce il bollo auto, ma allontana il voto anticipato<br><https://www.editorialedomani.it/politica/italia/governo-abolisce-bollo-auto-meloni-berlusconi-ncwt8tiz> | sì | «Si tratta di una misura strutturale a fronte di una emergenza», perché sgrava le famiglie che hanno una utilitaria di una spesa fissa: un’alternativa alla continua decretazione d’urgenza che invece è un beneficio orizzontale di cui si giovano tutti. La … | scartato: parla d'altro: nel brano 2 di 8 parole della frase principale (ne servono 3) | **documenta_in_parte** — Documenta l'abolizione decisa dal Consiglio dei ministri (fino a 80 kW, annunciata come strutturale, ma per ora prevista per il 2027). Sul «primo» dice solo che Berlusconi la promise nel 2008 senza realizzarla: non esclude altri precedenti. Articolo di stampa, non l'atto. Passaggio utile nel documento: «Il suo governo ha abolito il bollo auto per le vetture di piccola e media potenza fino a 80 kilowattora» (sic); «Per ora, infatti, il taglio è previsto per il 2027». |
| Bollo auto abolito, è scontro. Bonelli: «Mossa alla Cetto La Qualunque». Ecco …<br><https://www.youtube.com/watch?v=xJEdUTydIIY> | no | — | non recuperato | **inaccessibile** — solo menu e piè di pagina (video). |
| Press conference with Giorgia Meloni following the Council of Ministers<br><https://www.youtube.com/watch?v=TG8fxkhA4s8> | no | — | non aperto (limite di 3) | non valutato |
| Conferenza stampa del Consiglio dei Ministri n. 189<br><https://www.youtube.com/watch?v=qH6eGFtW4Ik> | no | — | non aperto (limite di 3) | non valutato |

### Ricerca 2 (fonte_ufficiale) — esito del flusso: `nessun_risultato`

**Query:** `site:gov.it Questo è il primo Governo, nella storia della nostra Repubblica, che effettivamente l'ha fatto, quindi è sicuramente un'iniziativa utile — quanti Governi in passato, in campagna elettorale, hanno promesso di eliminare il bollo auto?`

Nessun URL restituito: la chiamata è stata consumata senza documenti.

**Stato nel flusso dopo la prova:** esito proposto `da_verificare`, ricerca `da_completare`, revisione `da_revisionare`, esito umano vuoto: sì.

## SRT-evento — `clm_8021d25efd7884c3c14d`

**Citazione:** «E menche meno nei paesi dell'Europa dell'Est, come l'Acecoslovacchia, dove il tetativo di Dukecek di creare un socialismo dal volto umano, provocò una sanguinosa restaurazione del domino soggetico.»

**Fatto da controllare:** Il tentativo di Dubček in Cecoslovacchia (1968) provocò una sanguinosa restaurazione del dominio sovietico.

### Ricerca 1 (precisa) — esito del flusso: `nessuna_evidenza_pertinente`

**Query:** `menche meno nei paesi dell'Europa dell'Est, come l'Acecoslovacchia, dove il tetativo di Dukecek di creare un socialismo dal volto umano, provocò una sanguinosa restaurazione del domino soggetico`

| Documento | Letto? | Passaggio esaminato dal flusso | Decisione del selettore | Mio giudizio |
|---|---|---|---|---|
| Nexo (NEXO) prezzo, grafici, capitalizzazione di mercato e altre metriche \| …<br><https://coinmarketcap.com/it/currencies/nexo> | sì | Anche i detentori di token ricevono dividendi dai profitti di Nexo. Il progetto è stato annunciato per la prima volta a dicembre 2017 ed è stato lanciato nell'aprile 2018. Chi sono i fondatori di Nexo? | scartato: parla d'altro: nel brano 1 di 16 parole della frase principale (ne servono 5) | **fuori_tema** — Quotazione di una criptovaluta; nessun termine storico del claim. |
| Meno scartoffie, più cucina: l'AI di Ordinoo restituisce tempo ai ristoratori - …<br><https://horecanews.it/meno-scartoffie-piu-cucina-lai-di-ordinoo-restituisce-tempo-ai-ristoratori> | sì | Questo elimina gran parte della documentazione cartacea e riduce il rischio di errori o sanzioni in caso di controlli. Secondo Arturo, la tecnologia non deve sostituire il lavoro umano ma affiancarlo: " Per noi l'intelligenza artificiale non deve mai … | scartato: parla d'altro: nel brano 1 di 16 parole della frase principale (ne servono 5) | **fuori_tema** — Software per ristoratori; nessun termine storico del claim. |
| Marsh \| Leader nei servizi di gestione del rischio, strategia, capitale umano …<br><https://www.marsh.com/it-it/home.html> | sì | Che cosa fa Marsh? Marsh è un business di Marsh, (NYSE: MRSH), leader globale nei servizi di gestione del rischio, riassicurazione e ottimizzazione del capitale, e nella consulenza in ambito risorse umane, investimenti e management, al fianco dei clienti in … | scartato: parla d'altro: nel brano 2 di 16 parole della frase principale (ne servono 5) | **fuori_tema** — Pagina commerciale di una società di consulenza; nessun termine storico del claim. |
| Apri una Dutch BV da 3 a 5 giorni \| Intercompany Solutions<br><https://it.intercompanysolutions.com/start-horticulture-business> | no | — | non aperto (limite di 3) | non valutato |
| Marsh \| Leader nei servizi di gestione del rischio, strategia, capitale umano …<br><https://www.marsh.com/it/it/home.html> | no | — | non aperto (limite di 3) | non valutato |

### Ricerca 2 (fonte_ufficiale) — esito del flusso: `nessun_risultato`

**Query:** `site:gov.it menche meno nei paesi dell'Europa dell'Est, come l'Acecoslovacchia, dove il tetativo di Dukecek di creare un socialismo dal volto umano, provocò una sanguinosa restaurazione del domino soggetico`

Nessun URL restituito: la chiamata è stata consumata senza documenti.

**Stato nel flusso dopo la prova:** esito proposto `da_verificare`, ricerca `da_completare`, revisione `da_revisionare`, esito umano vuoto: sì.

## PDF-numero — `clm_810eb39c3c1e0f4cfd7e`

**Citazione:** «8,2 miliardi e poi un miliardo per un piano sociale per il clima, per un pacchetto complessivo di circa 15 miliardi.»

**Fatto da controllare:** Bolletta sociale di Alleanza Verdi e Sinistra: 8,2 miliardi + 1 miliardo, pacchetto di circa 15.

### Ricerca 1 (precisa) — esito del flusso: `evidenza_raccolta`

**Query:** `8,2 miliardi e poi un miliardo per un piano sociale per il clima, per un pacchetto complessivo di circa 15 miliardi — Alleanza Verdi e Sinistra propone la bolletta sociale. Buona idea`

| Documento | Letto? | Passaggio esaminato dal flusso | Decisione del selettore | Mio giudizio |
|---|---|---|---|---|
| Cosa c’è nel Piano sociale per il clima varato dal Governo - ASviS<br><https://asvis.it/cosa-ce-nel-piano-sociale-per-il-clima-varato-dal-governo> | sì | Dal primo gennaio 2028 il sistema europeo di scambio delle quote di emissione includerà anche edifici e trasporto su strada, coinvolgendo una platea finora esclusa, in particolare piccole e medie imprese. È in questo quadro che, all’inizio di agosto, il … | candidata, copertura parziale | **fuori_tema** — Piano sociale per il clima del GOVERNO (9,346 miliardi): altro soggetto e altro strumento. Alleanza Verdi e Sinistra e la bolletta sociale non compaiono («Alleanza» è nel nome di ASviS). Falso positivo. |
| Gruppo consiliare Alleanza Verdi e Sinistra Regione Toscana<br><https://tavily.com/knowledge/company/wqlGi3CYfjrM> | no | — | non recuperato | **inaccessibile** — HTTP 404. |
| STAGE (STAGE) prezzo, grafici, capitalizzazione di mercato e altre metriche \| …<br><https://coinmarketcap.com/it/currencies/stage> | sì | GOLD 3338,76 € 2.41% | scartato: parla d'altro: nel brano 0 di 5 parole della frase principale (ne servono 2) | **fuori_tema** — Quotazione di una criptovaluta. |
| KEK AI (KEKAI) prezzo, grafici, capitalizzazione di mercato e altre metriche \| …<br><https://coinmarketcap.com/it/currencies/kek-ai> | no | — | non aperto (limite di 3) | non valutato |
| Helmet.insure (HELMET) prezzo, grafici, capitalizzazione di mercato e altre …<br><https://coinmarketcap.com/it/currencies/helmet-insure> | no | — | non aperto (limite di 3) | non valutato |

### Ricerca 2 (fonte_ufficiale) — esito del flusso: `evidenza_raccolta`

**Query:** `site:gov.it 8,2 miliardi e poi un miliardo per un piano sociale per il clima, per un pacchetto complessivo di circa 15 miliardi — Alleanza Verdi e Sinistra propone la bolletta sociale. Buona idea`

| Documento | Letto? | Passaggio esaminato dal flusso | Decisione del selettore | Mio giudizio |
|---|---|---|---|---|
| Il CDM ha esaminato il Piano Sociale per il Clima: 9,3 miliardi per ...<br><https://www.mase.gov.it/portale/-/il-cdm-ha-esaminato-il-piano-sociale-per-il-clima-9-3-miliardi-per-famiglie-microimprese-e-mobilita> | sì | Il ministro Pichetto: “Coniuga impegno ambientale e tutela delle fasce più vulnerabili” Roma, 5 agosto - Il Consiglio dei ministri di martedì 4 agosto ha esaminato il Piano Sociale per il Clima, predisposto dal Ministero dell’Ambiente e della Sicurezza … | candidata, copertura parziale | **fuori_tema** — Stesso piano del Governo (9,3 miliardi); AVS non compare. Falso positivo. |
| Il CDM ha esaminato il Piano Sociale per il Clima: 9,3 miliardi per famiglie, …<br><https://www.mase.gov.it/portale/web/guest/-/il-cdm-ha-esaminato-il-piano-sociale-per-il-clima-9-3-miliardi-per-famiglie-microimprese-e-mobilita> | sì | Il ministro Pichetto: “Coniuga impegno ambientale e tutela delle fasce più vulnerabili” Roma, 5 agosto - Il Consiglio dei ministri di martedì 4 agosto ha esaminato il Piano Sociale per il Clima, predisposto dal Ministero dell’Ambiente e della Sicurezza … | candidata, copertura parziale | **fuori_tema** — Stesso testo del documento precedente con un altro URL: falso positivo e doppione fra le evidenze. |

**Stato nel flusso dopo la prova:** esito proposto `da_verificare`, ricerca `da_completare`, revisione `da_revisionare`, esito umano vuoto: sì.

## SRT-numero — `clm_cf31d6d8d99eb807c532`

**Citazione:** «Sono milioni gli italiani che fuggono la delle campagne, scompare un intero strato sociale, il più antico ceto della storia, quello dei contadini.»

**Fatto da controllare:** In Italia, fra anni Cinquanta e Sessanta, milioni di persone lasciarono le campagne; il ceto contadino scompare.

### Ricerca 1 (precisa) — esito del flusso: `nessuna_evidenza_pertinente`

**Query:** `Sono milioni gli italiani che fuggono la delle campagne, scompare un intero strato sociale, il più antico ceto della storia, quello dei contadini — ancora il settore tre inante nella nostra economia. Dieci anni dopo, invece, l'industria in testa, seguita dal settore terziario`

| Documento | Letto? | Passaggio esaminato dal flusso | Decisione del selettore | Mio giudizio |
|---|---|---|---|---|
| L'Esodo Rurale che Cambiò l'Italia: Quello che la Campagna Insegnò alle Città …<br><https://www.youtube.com/watch?v=aIm4tJDXrnc> | no | — | non recuperato | **inaccessibile** — solo menu e piè di pagina (video). |
| https://www.diesse.org/cm-files/2008/02/05/p-vignaroli-aspetti-dello-sviluppo-ec …<br><https://www.diesse.org/cm-files/2008/02/05/p-vignaroli-aspetti-dello-sviluppo-economico-e-sociale-nell.pdf> | sì | In altri termini la grande differenziazione sociale e, massimamente, la "privatizzazione" della coscienza individuale, appiattita sul "valore" del consumo, determinarono un allontanamento dalla vita politica, che, in democrazia, dovrebbe essere un aspetto … | scartato: parla d'altro: nel brano 2 di 10 parole della frase principale (ne servono 4) | **documenta_in_parte** — Studio divulgativo (2008) che cita Galeotti, Ginsborg e Istat: stima l'esodo e il calo degli attivi agricoli. Documenta «milioni» e il forte ridimensionamento, non la scomparsa del ceto. Fonte secondaria da risalire. Passaggio utile nel documento: «La popolazione attiva in agricoltura in Italia passa da 8.2 milioni […] nel 1951 a 5,6 milioni nel 1961 […] a 3,7 milioni (19,3%) nel 1970»; «cifra indicativa dell'esodo totale variante tra 6,75 e 7,2 milioni di individui tra il 1951 e 1970». |
| Fuga in campagna, in stile hippy:la sfida dei nuovi contadini anarchici<br><https://www.corriere.it/cronache/15_febbraio_27/fuga-campagna-stile-hippy-sfida-nuovi-contadini-anarchici-96e7b160-be5c-11e4-abd1-822f1e0f1ed7.shtml> | sì | La rete sociale e l’etica del cibo E’ una comunit� che - date le radici ben piantate nella cultura dei centri sociali - non prescinde dall’impegno ambientalista e politico: �la storia e le realt� del movimento � storia di resistenza contadina in nome della … | scartato: parla d'altro: nel brano 3 di 10 parole della frase principale (ne servono 4) | **fuori_tema** — Articolo del 2015 sui nuovi contadini; «anni Sessanta» riguarda le comunità hippy. |
| Scappo dalla campagna e torno in città<br><https://confprofessioni.eu/scappo-dalla-campagna-e-torno-in-citta> | no | — | non aperto (limite di 3) | non valutato |
| Una scomoda eredità per i territori italiani *<br><https://lavoce.info/archives/114655/una-scomoda-eredita-per-i-territori-italiani> | no | — | non aperto (limite di 3) | non valutato |

### Ricerca 2 (fonte_ufficiale) — esito del flusso: `nessuna_evidenza_pertinente`

**Query:** `(site:governo.it OR site:mef.gov.it OR site:ragioneria.gov.it) Sono milioni gli italiani che fuggono la delle campagne, scompare un intero strato sociale, il più antico ceto della storia, quello dei contadini — ancora il settore tre inante nella nostra economia. Dieci anni dopo, invece, l'industria in testa, seguita dal settore terziario`

| Documento | Letto? | Passaggio esaminato dal flusso | Decisione del selettore | Mio giudizio |
|---|---|---|---|---|
| Assemblea nazionale 2026 della Croce Rossa Italiana, il messaggio del …<br><https://www.governo.it/en/node/31579> | sì | Abbiamo rilanciato l’attuazione della riforma del Terzo Settore e abbiamo prorogato al 2036 le norme sull’IVA per il Terzo Settore, riconoscendo la specificità delle attività che gli Enti svolgono nella costruzione del bene comune. È una scelta, quest’ultima, … | scartato: parla d'altro: nel brano 1 di 10 parole della frase principale (ne servono 4) | **fuori_tema** — Messaggio del 2026 alla Croce Rossa. |
| Assemblea nazionale 2026 della Croce Rossa Italiana, il messaggio del …<br><https://www.governo.it/it/articolo/assemblea-nazionale-2026-della-croce-rossa-italiana-il-messaggio-del-presidente-meloni> | sì | Abbiamo rilanciato l’attuazione della riforma del Terzo Settore e abbiamo prorogato al 2036 le norme sull’IVA per il Terzo Settore, riconoscendo la specificità delle attività che gli Enti svolgono nella costruzione del bene comune. È una scelta, quest’ultima, … | scartato: parla d'altro: nel brano 1 di 10 parole della frase principale (ne servono 4) | **fuori_tema** — Stesso messaggio alla Croce Rossa, altro URL. |
| Assemblea nazionale 2026 della Croce Rossa Italiana, il messaggio del …<br><https://governo.it/it/articolo/assemblea-nazionale-2026-della-croce-rossa-italiana-il-messaggio-del-presidente-meloni> | sì | Abbiamo rilanciato l’attuazione della riforma del Terzo Settore e abbiamo prorogato al 2036 le norme sull’IVA per il Terzo Settore, riconoscendo la specificità delle attività che gli Enti svolgono nella costruzione del bene comune. È una scelta, quest’ultima, … | scartato: parla d'altro: nel brano 1 di 10 parole della frase principale (ne servono 4) | **fuori_tema** — Stesso messaggio alla Croce Rossa, terzo URL. |
| Il Sottosegretario Mantovano partecipa al 3° Festival dell'«Umano Tutto Intero» …<br><https://www.governo.it/it/articolo/il-sottosegretario-mantovano-partecipa-al-3-festival-dell-umano-tutto-intero/32094> | no | — | non aperto (limite di 3) | non valutato |
| Il Sottosegretario Mantovano partecipa al 3° Festival dell'«Umano Tutto Intero» …<br><https://www.governo.it/en/node/32094> | no | — | non aperto (limite di 3) | non valutato |

**Stato nel flusso dopo la prova:** esito proposto `da_verificare`, ricerca `da_completare`, revisione `da_revisionare`, esito umano vuoto: sì.

## PDF-decisione — `clm_f1318727213f1e89e2ed`

**Citazione:** «Indìco la votazione nominale con scrutinio simultaneo dell'emendamento 2.9, presentato dal senatore Bazoli e da altri senatori, identico all'emendamento 2.10, presentato dalle senatrici Lopreiato e Bilotti. [...] Il Senato non approva.»

**Fatto da controllare:** Il Senato non ha approvato gli emendamenti identici 2.9 e 2.10 al DDL S.2045 (seduta 475, 11/11/2026).

### Ricerca 1 (precisa) — esito del flusso: `nessuna_evidenza_pertinente`

**Query:** `Senato votazione emendamento 2.9 identico a 2.10 non approvato DDL Senato n. 2045 XIX legislatura Delega al Governo per la riforma della disciplina dell'ordinamento della professione seduta n. 475 11 novembre 2026`

| Documento | Letto? | Passaggio esaminato dal flusso | Decisione del selettore | Mio giudizio |
|---|---|---|---|---|
| XIX Legislatura: progetti di legge attualmente in discussione - Avviso Pubblico<br><https://www.avvisopubblico.it/home/home/cosa-facciamo/informare/osservatorio-parlamentare/attivita-legislativa/attivita-legislativa-nella-xix-legislatura/xix-legislatura-progetti-di-legge-attualmente-in-discussione> | sì | — | scartato: l'oggetto «emendamento 2.9 identico a 2.10» non compare nel testo | **fuori_tema** — Elenco di progetti di legge: né il DDL 2045 né gli emendamenti 2.9/2.10. |
| Legislatura 19ª - 9ª Commissione permanente - Resoconto sommario n. 131 del …<br><https://www.senato.it/japp/bgt/showdoc/19/SommComm/0/1418507/index.html?part=doc_dc-sedetit_isr-ddlbl_dagimdf> | no | — | non recuperato | **inaccessibile** — verifica anti-bot di senato.it (HTTP 202), non aggirata. |
| XIX Legislatura - Lavori - Progetti di legge - Scheda del progetto di legge<br><https://www.camera.it/leg19/126?leg=19&idDocumento=2700> | sì | — | scartato: l'oggetto «emendamento 2.9 identico a 2.10» non compare nel testo | **fuori_tema** — Scheda di un altro progetto di legge della Camera. |
| I lavori parlamentari della settimana dall' 11 al 15 maggio<br><https://www.anaao.it/content.php?cont=45374> | no | — | non aperto (limite di 3) | non valutato |
| Progetti di legge approvati non promulgati o pubblicati<br><https://www.parlamento.it/leg/ldl_new/v3/sldlelencoddlappnonpub.htm> | no | — | non aperto (limite di 3) | non valutato |

### Ricerca 2 (fonte_ufficiale) — esito del flusso: `documenti_non_recuperati`

**Query:** `site:senato.it Senato votazione emendamento 2.9 identico a 2.10 non approvato DDL Senato n. 2045 XIX legislatura Delega al Governo per la riforma della disciplina dell'ordinamento della professione seduta n. 475 11 novembre 2026`

| Documento | Letto? | Passaggio esaminato dal flusso | Decisione del selettore | Mio giudizio |
|---|---|---|---|---|
| Parlamento Italiano - Disegno di legge S. 2045 - 19ª Legislatura<br><https://www.senato.it/leggi-e-documenti/disegni-di-legge/scheda-ddl?tab=trattazioni_consultiva&did=60481> | no | — | non recuperato | **inaccessibile** — verifica anti-bot di senato.it (HTTP 202), non aggirata. |
| Atto Senato n. 2045<br><https://www.senato.it/export/ddl/full/60481> | no | — | non recuperato | **inaccessibile** — verifica anti-bot di senato.it (HTTP 202), non aggirata. |
| Disegni di legge e documenti maggiormente richiesti<br><https://www.senato.it/leggi-e-documenti/disegni-di-legge/i-ddl-piu-richiesti> | no | — | non recuperato | **inaccessibile** — verifica anti-bot di senato.it (HTTP 202), non aggirata. |
| Atti in calendario \| Senato della Repubblica<br><https://www.senato.it/leggi-e-documenti/ultimi-atti-pubblicati/calendario> | no | — | non aperto (limite di 3) | non valutato |
| Notizie \| Senato della Repubblica<br><https://www.senato.it/attualita/in-copertina> | no | — | non aperto (limite di 3) | non valutato |

### Riscontro sul PDF locale (senza ricerca)

| Documento | Passaggio | Decisione del flusso | Mio giudizio |
|---|---|---|---|
| resoconto_ufficiale.pdf, pagina [39] | Indìco la votazione nominale con scrutinio simultaneo dell'emendamento 2.9, presentato dal senatore Bazoli e da altri senatori, identico all'emendamento 2.10, presentato dalle senatrici Lopreiato e Bilotti. (Segue la votazione). Il Senato non approva. (v. Allegato B). | copertura completa | **documenta_tutto** — Registra l'esito sull'oggetto esatto. È la stessa fonte da cui è estratto il claim: prova la decisione, non è un riscontro indipendente. |

**Stato nel flusso dopo la prova:** esito proposto `da_verificare`, ricerca `da_completare`, revisione `da_revisionare`, esito umano vuoto: sì.
