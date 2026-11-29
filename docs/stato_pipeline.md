# Stato della pipeline di fact-checking del Senato (29/11/2026)

**Dove siamo, cosa funziona, da dove ripartire.** La pipeline va da un resoconto PDF, o da una diretta registrata e
trascritta, fino a claim consultabili in Kibana; i passaggi fra una fase e l'altra si lanciano a mano. Il 29/11 è stata
percorsa per intero su una nuova registrazione di 10 minuti, con ricerche passate dal selettore versione 9, e
pubblicata con una dashboard che mostra quando emergono i claim, quanti hanno una fonte da leggere, da dove viene la
candidatura e quali rivedere per primi. **La qualità di ricerca e selezione delle fonti non è dimostrata:** su 7 claim
ricercabili 6 hanno una candidata dopo la lettura dell'agente, ma il selettore automatico ha accettato una sola fonte,
su una pagina che il flusso normale non avrebbe aperto. Non c'è alcun verdetto automatico affidabile e nessun claim
reale ha ricevuto una revisione umana. Si riparte dai due limiti emersi sull'SRT (fonti pertinenti scartate, fatti
saltati in estrazione) e dalla prova della regola sulle riprese («lo ha fatto») su nuovi claim PDF e fonti reali.

**Consultabile anche a Docker spento:** [rapporto sintetico con immagini della dashboard](prova_webtv_20261129/README.md).

## Prova del 29/11: passaggi effettivamente eseguiti

Registrazione `webtv_20261129_0905` (SENATO_1_001, 600 secondi, 09:05:40; seduta `sen_1ea8cbc2b127b259130f`). Il canale
trasmetteva un palinsesto di repertorio: la data della registrazione non è quella dei discorsi né dei fatti.

| Passaggio | Che cosa è stato fatto ed esito |
|---|---|
| Servizi | Avviati namenode, datanode, spark-master, spark-worker, elasticsearch e kibana con Docker Compose |
| Acquisizione e trascrizione | Dal flusso di Senato Web TV: 10 file WAV e SRT con whisper.cpp |
| Estrazione | 16 claim dall'SRT con le regole del notebook, LLM spenti |
| Ricerca | Classificazione fissata prima delle ricerche; query scritte dall'agente ed eseguite con il flusso del notebook; **23 chiamate Tavily basic**, tutte riuscite, al massimo 5 per claim. 43 letture di documenti (29 indirizzi distinti), 27 tentativi di recupero falliti |
| Archiviazione e indice | HDFS, batch Spark in Parquet, Elasticsearch: controlli superati |
| Conteggi | ID, categorie, minuti e provenienza uguali in CSV, Parquet ed Elasticsearch |
| Dashboard | Verificata con un browser senza finestra (grafici, clic, filtri, apertura di una riga), controllata anche su altre due registrazioni e su un resoconto PDF |
| Riascolto e riesecuzione | Estratto un passaggio dall'audio registrato; notebook rieseguito a rete spenta senza modifiche ai CSV |

| Risultato | Claim |
|---|---|
| **Esaminati** | **16** |
| **Ricercabili** | **7** (gli altri 9 non sono verificabili dal contesto) |
| **Con fonte candidata dopo la lettura dell'agente** | **6** (16 fonti) |
| Cercati senza fonte utile | 1 |
| **Con almeno una candidatura automatica** | **1** |
| Con candidature emerse solo dalla lettura | 5 |

**L'«1 con candidata automatica» va letto con la sua condizione:** la fonte accettata dal selettore era il quarto
risultato, oltre il limite di 3 documenti per ricerca, ed è stata aperta a mano dai risultati salvati. **Nel flusso
normale i claim con candidata automatica sarebbero 0.** La dashboard lo scrive nel dettaglio della riga. La provenienza
non è una revisione umana: `esito_umano` è vuoto in tutti i 16 claim.

**Due limiti emersi sull'SRT:**

1. **Fonti pertinenti scartate:** 15 delle 16 fonti tenute dopo la lettura erano state scartate dal selettore, tutte fra
   i primi tre risultati (10 «parla d'altro», 3 «parole in comune sparse», 2 argomento non riconoscibile con la stessa
   cifra). La pertinenza è un giudizio dell'agente.
2. **Almeno un fatto saltato in estrazione:** la frase fra 01:00 e 01:13, con le cariche attribuite a Emma Bonino, non è
   in nessun claim. Le altre eventuali omissioni non sono state contate.

Per il claim sul bilancio e Simone Veil la fonte **documenta soltanto il contesto**: lo dicono il motivo di apertura e
il dettaglio della riga. Altre discrepanze da rileggere sono nel rapporto sintetico.

## Fasi

| Fase | Input | Output | Stato effettivo |
|---|---|---|---|
| Acquisizione video o resoconto | diretta Senato Web TV (HLS), oppure PDF stenografico scaricato a mano | `minuto_*.wav`, `segmenti.csv`, `registrazione.json`; oppure `resoconto_ufficiale.pdf` | **Funziona**, provata di nuovo il 29/11 (10 minuti). Si registra solo l'audio. Il PDF non viene scaricato da nessun notebook |
| Trascrizione | audio WAV | SRT per minuto e `trascrizione_completa.srt` (whisper.cpp `base` in Docker) | **Funziona, con errori di testo** (nomi e parole storpiati). Nessuna distinzione di chi parla |
| Estrazione dei claim | resoconto PDF **oppure** SRT | `fact_checking_senato.csv` | **Funziona su sedute reali**, con regole (LLM spenti). PDF: 434 claim (seduta 476) e 1.277 righe, di cui 543 attuali (475, cartella `_verifica`). SRT: 201 claim (27/11), 18 (28/11), 16 (29/11). Euristica, da rileggere: il 29/11 ha saltato almeno un fatto |
| Ricerca delle fonti | claim, query a regole, Tavily | `tentativi_senato.csv`, documenti scaricati | **Funziona tecnicamente, qualità debole.** Tetto di chiamate per esecuzione; ogni ricerca live richiede autorizzazione. Il 29/11: 23 chiamate, con **query scritte dall'agente**, non generate dalle regole del notebook. Alcune pagine di senato.it hanno una verifica anti-bot, che non viene aggirata |
| Selezione dei brani | documenti leggibili e claim | `evidenze_senato.csv` (candidata, solo attribuzione, ritirata) | **v9: sull'SRT del 29/11 ha accettato una sola fonte**, oltre il limite di documenti. Le candidate pubblicate per quella registrazione vengono per 15 su 16 solo dalla lettura dell'agente. Una candidata è una fonte da leggere, non un verdetto. La v9 non è applicata ai dati delle altre sessioni |
| Verifica delle parti documentate | brano scelto e claim | `parte_coperta`, `parte_non_coperta`, frase che giustifica in `elementi_trovati` | **Introdotta in v8, conservata ed estesa in v9** per le affermazioni. In dubbio la parte resta aperta; una candidata può non documentare nulla. Il contenuto si basa ancora sulle parole. Per le 16 fonti del 29/11 le parti sono state scritte dall'agente |
| Revisione umana | claim ed evidenze nei CSV | `stato_revisione`, `esito_umano`, `note_revisore` | **Prevista, non esercitata su dati reali:** i claim con `esito_umano` sono 0. La protezione al riesame è stata provata su copie, con una revisione inserita per prova |
| Pubblicazione dei risultati | CSV della cartella | HDFS, Parquet, indice Elasticsearch, dashboard Kibana | **Collegata, a comandi manuali, rieseguita il 29/11:** 1.946 documenti nell'indice, 1.211 claim correnti, 5 sessioni, 8 claim correnti con fonte candidata. Dashboard con analisi delle verifiche (29 oggetti) |

## HDFS, Spark, Elasticsearch, Kibana, Kafka

| Componente | Collegato alla pipeline | Come | Provato solo separatamente |
|---|---|---|---|
| HDFS | **Sì** | [archivio_hdfs.py](../workers/archivio_hdfs.py) carica CSV, fonte e manifest, con storico delle versioni | — |
| Spark (PySpark, in container) | **Sì** | controllo dopo il caricamento ([spark_controllo_sedute.py](../workers/spark_controllo_sedute.py)), batch HDFS → Parquet ([spark_elabora_sedute.py](../workers/spark_elabora_sedute.py)), pubblicazione ([spark_indicizza_sedute.py](../workers/spark_indicizza_sedute.py)). Fact-checking e selezione girano in locale, non su Spark | — |
| Elasticsearch | **Sì** | [indicizza_es.py](../workers/indicizza_es.py), alias `disinfo-senato-claim`; ricerca con `workers.cerca_claim` | — |
| Kibana | **Sì** | [kibana_dashboard.py](../workers/kibana_dashboard.py) importa [senato_claim.ndjson](../kibana/senato_claim.ndjson); legge l'alias | — |
| Kafka | **No** | nessun codice o notebook della pipeline lo usa | presente in `docker-compose.yml`; il README principale segnala la prova di produzione e consumo di messaggi |

Nessuna orchestrazione: dopo una modifica ai CSV vanno rilanciati archiviazione e indicizzazione. Il 29/11 HDFS,
Spark, Elasticsearch e Kibana sono stati eseguiti e controllati. Per le sessioni precedenti l'indice contiene evidenze
prodotte da selettori precedenti.

## Dashboard: analisi delle verifiche

- **Claim per minuto** (compresi i minuti a zero) e **cinque categorie esclusive**: con fonte candidata, cercato senza
  fonte utile, non verificabile dal contesto, in sospeso, non ancora esaminato.
- **Provenienza per claim distinti:** almeno una candidatura automatica, oppure solo dalla lettura dell'agente. Si
  ricava dal registro dei tentativi (voce «raccolto»); aprendo una riga, «Candidature: dettaglio» dice per ogni fonte
  provenienza, parte documentata e parte aperta.
- **Tabella «Quali rivedere per primi»**; il clic sulle barre filtra la dashboard. La revisione umana resta nel campo
  «Esito umano», separato da categoria e provenienza.

## Selettore v9: che cosa è cambiato rispetto alla v8

- **Emendamenti e ordini del giorno** ([voci.py](../workers/voci.py)): si cercano i passaggi sullo stesso numero e atto;
  numero assente, numero diverso, altro atto e atto non confermato sono distinti.
- **«Lo ha fatto», «farlo»** ([antecedente.py](../workers/antecedente.py)): con un solo antecedente nello stesso
  intervento, azione e oggetto entrano nella scelta del brano. Solo claim PDF con oratore.
- Offline, su 454 abbinamenti in cache i candidati passano da 80 a 70: eliminati 10 abbinamenti errati sugli
  emendamenti (lettura dell'agente). Nessuna nuova fonte reale recuperata.
- **Per le riprese il recupero è stato osservato solo su casi costruiti** (14/15 attese, 6/10 fonti utili; emendamenti
  14/14), scritti dallo stesso autore del codice: non è una prova cieca.

## Test eseguiti

- **227 test superati, offline** (`python -m unittest discover -s tests`).
- 29/11: conteggi calcolati a parte su CSV, Parquet ed Elasticsearch; controlli in Kibana; notebook reale a rete spenta
  sulla cartella del 29/11, con i CSV invariati.
- v9: 29 casi costruiti con attese fissate prima, regressione su 19 documenti, 15 documenti e 454 abbinamenti in cache,
  riesame su copie.

## Limiti che restano

- SRT: il selettore scarta fonti pertinenti e l'estrazione salta almeno un fatto (prova del 29/11, sopra).
- Documenti: 27 tentativi di recupero falliti il 29/11; il limite di 3 documenti per ricerca lascia fuori risultati.
- Ricerca: molte pagine estranee; query lunghe; a volte i nomi necessari restano nel contesto e non entrano nella query.
- Emendamenti: non riconosciute le voci di allegato senza la parola «emendamento» e i numeri non puntati; gli intervalli
  restano da controllare; lo stesso atto si riconosce dalle citazioni vicine; senza atto nel claim la frase resta aperta.
- Riprese: solo forme con «fare», due frasi di contesto e poche costruzioni; esclusi parafrasi, antecedenti nominali e
  SRT. Fatti simili con gli stessi nomi e parole potrebbero passare; la selezione consueta può tenere candidata una
  fonte che non documenta né azione né autore.
- Copertura: riconosce poche forme verbali e di soggetto; in dubbio lascia aperto, ma una parte «documentata» va riletta.
- Nessun verdetto automatico affidabile; revisione umana ancora da fare.
- Trascrizione `base` con errori; l'SRT non ha oratore, atto né data.

## Rapporti

Tutti in `prove/valutazione/`: [qualità del fact-checking](../prove/valutazione/20261128_qualita/rapporto.md),
[correzione del selettore (v7)](../prove/valutazione/20261128_correzione_selettore/confronto.md),
[v7 su sei claim nuovi](../prove/valutazione/20261128_selettore_v7/rapporto.md),
[copertura (v8)](../prove/valutazione/20261128_copertura_v8/rapporto.md),
[selezione (v9)](../prove/valutazione/20261128_selezione_v9/rapporto.md),
[analisi delle verifiche del 29/11](../prove/valutazione/20261129_analisi_verifiche/rapporto.md). I rapporti più vecchi descrivono lo stato di
allora; alcuni loro collegamenti puntano a file rimasti in locale.

## Che cosa non è nel repository

Il repository è pubblico. Restano solo sul PC di lavoro (esclusi da [.gitignore](../.gitignore)):

- **Sessione del 29/11:** `prove/live/senatoweb_runs/webtv_20261129_0905/` (WAV, SRT, CSV, documenti scaricati, clip di
  riascolto, controlli, backup, anche degli oggetti Kibana). Della sua valutazione restano locali le cartelle `kibana/` e
  `kibana_prima/` (immagini e testi di lavoro, copia degli oggetti installati). Gli script di quella valutazione si
  rieseguono solo con la cartella della sessione.
- **Registrazioni:** `prove/live/senatoweb_runs/20261127_113310/` e `webtv_20261128_1853/` (audio, SRT, CSV),
  `prove/live/senato_1h/` (circa 22 minuti), `prove/live/senato_10min.wav`, `prova_live.wav`; il video
  `prove/live/tg_comparison/20261126_115009/tg1/tg1.mkv` (598 MB).
- **Dati di seduta:** `prove/archivio/senato/` (claim, evidenze, tentativi, resoconti PDF, documenti scaricati,
  backup). Sono pubblicati solo i rapporti `.md` della cartella `controllo/`.
- **Materiale delle valutazioni:** copie e sessioni, testi delle pagine scaricate (`documenti.json`, `documenti_letti/`,
  `documenti_testo/`), insiemi dei claim idonei (`idonei.json`, `ordine_*.json`), esiti integrali `cache_*.json` e
  `campione_*.json`.
- **Contenuti dei volumi Docker** (HDFS, Elasticsearch, modelli Whisper).
- La copia di `senatoweb_retrieval.ipynb` con i log originali
  (`prove/live/senatoweb_retrieval_con_log_originali.ipynb`): nella versione pubblicata il percorso del PC è sostituito
  da `<repository>`.

Da un clone pulito si eseguono codice e test. Per rifare le regressioni servono anche i file locali; il materiale
scaricato con le 6 chiamate della prova v7 non si ricrea identico con nuove ricerche. **Non c'è una copia di sicurezza
di questi file nel repository.**

## Da dove ripartire

**Primo punto, senza nuove ricerche:** sui documenti salvati del 29/11 studiare perché il selettore scarta le fonti
pertinenti su frasi lunghe e trascritte male, e rileggere l'SRT per contare i fatti saltati. I 16 claim sono ormai dati
di sviluppo: una correzione va provata su un'altra registrazione, con i giudizi fissati prima.

**Secondo punto:** la regola sulle riprese. **Cartella della seduta:** `prove/archivio/senato/2026-11-17_seduta_476/`
(PDF), insieme a `prove/archivio/senato/2026-11-11_seduta_475_verifica/`.

**Attenzione:** eseguire [fact_checking_senato.ipynb](../notebooks/fact_checking_senato.ipynb) su una cartella con
risultati salvati da versioni precedenti li **riesamina con la v9 anche con `SEARCH_ENABLED = False`**. Usare una copia.
La `SESSION_DIRECTORY` salvata nel notebook punta ancora alla cartella `webtv_20261128_1853`.

```powershell
# 1. Controllo di partenza
.\.venv\Scripts\python.exe -B -m unittest discover -s tests

# 2. Copia di lavoro (l'originale non si tocca)
New-Item -ItemType Directory -Force prove\valutazione\riprese_pdf | Out-Null
Copy-Item -Recurse prove\archivio\senato\2026-11-17_seduta_476 prove\valutazione\riprese_pdf\seduta_476

# 3. Notebook sulla copia, a rete bloccata (richiede il kernel Jupyter del progetto)
.\.venv\Scripts\python.exe prove\valutazione\20261128_selezione_v9\strumenti\verifiche\eseguire_notebook.py `
    notebooks\fact_checking_senato.ipynb --session prove\valutazione\riprese_pdf\seduta_476
```

**Prossimo passo concreto:** verificare la regola sulle riprese su **nuovi claim PDF e fonti reali, con i giudizi
attesi fissati prima** di vedere risultati ed esiti del selettore.

1. Nelle sedute 475 e 476 dieci claim PDF attuali con oratore contengono «lo ha fatto», «l'ha fatto» o forme simili o
   «farlo» (ricerca testuale), senza ricerche salvate in quelle cartelle. Due sono già dati di sviluppo (A2 e il claim
   del bollo) e vanno esclusi; per gli altri controllare che non siano stati usati in prove precedenti
   ([criterio di inventario](../prove/valutazione/20261128_selettore_v7/criterio.md)). Alcuni sono già stati letti
   durante le scelte dei campioni: dichiararlo, oppure prendere una seduta nuova.
2. Per ciascuno scrivere antecedente atteso (o ambiguità), che cosa deve documentare la fonte e quali fonti vanno
   scartate; registrare ora e hash.
3. Cercare le fonti reali. Se non sono già salvate serve **una nuova autorizzazione per le chiamate Tavily**, con un
   tetto. Congelare i documenti e confrontare v8 e v9 sugli stessi testi, senza ritoccare il codice sul campione.
4. Contare separatamente fonti utili recuperate, fonti utili perse e abbinamenti errati; se la ricerca non trova fonti
   utili, il recupero resta non misurato.

Solo dopo: decidere se applicare la v9 ai dati (copia, poi originali), quindi ripubblicare con
`.\.venv\Scripts\python.exe -m workers.archivio_hdfs --session <cartella>` e
`.\.venv\Scripts\python.exe -m workers.indicizza_es` (sezioni 5–8 della [guida](../notebooks/README.md)).
