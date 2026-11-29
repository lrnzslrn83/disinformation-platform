# Prova dal vivo e analisi delle verifiche (29/11/2026)

Registrazione di 10 minuti da Senato Web TV (`webtv_20261129_0905`, seduta `sen_1ea8cbc2b127b259130f`), portata fino a
Kibana. **Nessun verdetto e nessuna revisione umana:** una fonte candidata è una fonte da leggere. LLM della pipeline
spente. Il canale trasmetteva un palinsesto di repertorio: la data della registrazione non è quella dei discorsi né
dei fatti, e chi parla non è identificato.

![Dashboard filtrata sulla registrazione del 29/11](dashboard.png)

*Dashboard «Claim correnti» filtrata su questa registrazione (Kibana locale, 29/11/2026). La tabella continua oltre
l'immagine.*

## Risultato

| Misura | Valore |
|---|---|
| Claim esaminati | **16** |
| Ricercabili (classificazione fissata prima delle ricerche) | **7** |
| Non verificabili dal contesto, nessuna ricerca | 9 |
| Con fonte candidata **dopo la lettura dell'agente** | **6** |
| Cercati senza fonte utile | 1 |
| In sospeso per errore o limite | 0 |
| Claim con almeno una candidatura del selettore automatico v9 | **1**, vedi sotto |
| Claim con candidature emerse solo dalla lettura dell'agente | 5 |
| Chiamate Tavily basic | **23**, tutte riuscite (al massimo 5 per claim) |
| Fonti tenute | 16 |

**Come leggere l'«1 automatico».** L'unica fonte accettata dal selettore era il **quarto** risultato di una ricerca. Il
flusso normale apre al massimo 3 documenti per ricerca: quella pagina è stata aperta a mano dai risultati salvati,
senza nuove chiamate. **Con il flusso normale il selettore automatico non avrebbe dato una candidata a nessuno dei 16
claim.** Anche per quella riga, brano e parti documentate che si leggono in dashboard sono stati riscritti
dall'agente; la decisione originale del selettore resta nel registro dei tentativi e nello storico delle selezioni.
Provenienza «automatica» o «lettura» non sono una revisione umana: `esito_umano` è vuoto in tutti i 16 claim.

Claim per minuto, da 1 a 10: 2, 2, 1, 2, 2, 2, 4, 1, 0, 0. Dal minuto 7,5 la registrazione contiene musica. Il picco
del minuto 7 comprende due claim su Simone Veil con fonti candidate e due fra giudizi e frammenti.

## Che cosa è stato provato

1. Avvio dei servizi Docker e registrazione dal flusso di Senato Web TV (600 secondi, solo audio).
2. Trascrizione con whisper.cpp ed estrazione di 16 claim dall'SRT con le regole del notebook.
3. Classificazione dei 16 claim e dei fatti da cercare, registrata con ora e hash prima delle ricerche.
4. Cinque giri di ricerca con Tavily, con query scritte dall'agente (non generate dalle regole del notebook), e
   lettura dei documenti recuperati: 43 letture, 29 indirizzi distinti, 27 tentativi
   di recupero falliti. I brani tenuti sono copiati parola per parola dal testo scaricato.
5. Archiviazione su HDFS, batch Spark in Parquet, indice Elasticsearch, dashboard Kibana.
6. Confronto di ID, categorie, minuti e provenienza fra CSV, Parquet ed Elasticsearch, con conteggi scritti a parte.
7. Controllo in Kibana con un browser senza finestra: grafici, clic sulle barre, filtri e apertura di una riga.
8. Riascolto di un passaggio dall'audio registrato; notebook rieseguito a rete spenta, con i CSV rimasti identici.

## Dettaglio di un claim: bilancio e Veil

![Dettaglio del claim sul bilancio](dettaglio_veil.png)

La riga aperta dichiara che la fonte documenta **soltanto il contesto** (il Parlamento europeo respinse il progetto di
bilancio 1980 il 13 dicembre 1979). Non sono documentati la firma di Veil, la Comunità rimasta senza bilancio e la data
del 30 maggio 1980. Un archivio del Parlamento europeo, letto ma non candidato, riporta parole di Veil su un bilancio
1980 dichiarato adottato, senza data nel brano: la differenza resta da chiarire.

Il claim conta nella categoria «Con fonte candidata» anche se la fonte copre solo il contesto: la categoria dice che
c'è qualcosa da leggere, non quanto del claim sia documentato.

## Due limiti emersi sull'SRT

1. **Fonti pertinenti scartate.** 15 delle 16 fonti tenute dopo la lettura erano state scartate dal selettore, tutte
   fra i primi tre risultati: 10 come «parla d'altro», 3 per «parole in comune sparse», 2 perché con la stessa cifra
   l'argomento non era riconoscibile. In gran parte la soglia chiede parole della frase principale, che nella
   trascrizione è lunga, confusa o storpiata. «Pertinente» è un giudizio dell'agente, non una revisione umana.
2. **Almeno un fatto saltato in estrazione.** La frase fra 01:00 e 01:13, con le cariche attribuite a Emma Bonino
   (Vice Presidente del Senato, Ministro degli Esteri nel Governo Letta, Ministro del commercio internazionale nel
   Governo Prodi, Deputata e Senatrice, Commissario europeo), non è in nessuno dei 16 claim. Non è stata fatta una
   rilettura completa dell'audio per contare altre omissioni.

## Da rileggere

- Raffaele Costa «viceministro»: una fonte riporta che rifiutò la nomina nel 2001.
- La trascrizione nomina un governo «Berlinguer»; le fonti lette indicano il governo Berlusconi I.
- Bilancio 1980: da confrontare il rigetto del dicembre 1979 con il ricordo di archivio descritto sopra.

Dettaglio dei 16 claim con query, indirizzi, brani e parti aperte:
[rapporto completo](../../prove/valutazione/20261129_analisi_verifiche/rapporto.md). Stato generale:
[stato_pipeline.md](../stato_pipeline.md). La dashboard dal vivo richiede Docker acceso e i dati locali; le due immagini
sono consultabili anche senza.
