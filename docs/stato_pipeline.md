# Stato della pipeline di fact-checking del Senato (28/11/2026)

**Dove siamo, cosa funziona, da dove ripartire.** La pipeline va da un resoconto PDF, o da una diretta registrata e
trascritta, fino a claim consultabili in Kibana; i passaggi fra una fase e l'altra si lanciano a mano. La versione 9
del selettore delle fonti è completata e provata offline, ma **non è ancora applicata ai dati pubblicati**. Su sedute
reali funzionano estrazione dei claim dal resoconto PDF e dall'SRT; la pubblicazione (HDFS → Spark → Elasticsearch →
Kibana) è stata verificata sulle quattro cartelle presenti, con le evidenze del selettore di allora. **La qualità di
ricerca e selezione delle fonti non è ancora dimostrata:** nelle prove la ricerca ha restituito molte pagine estranee,
non c'è alcun verdetto automatico affidabile e nessun claim reale ha ricevuto una revisione umana. Domani si riparte
dalla prova della regola sulle riprese («lo ha fatto») su **nuovi claim PDF e fonti reali, con i giudizi attesi fissati
prima**.

## Fasi

| Fase | Input | Output | Stato effettivo |
|---|---|---|---|
| Acquisizione video o resoconto | diretta Senato Web TV (HLS), oppure PDF stenografico scaricato a mano | `minuto_*.wav`, `segmenti.csv`, `registrazione.json`; oppure `resoconto_ufficiale.pdf` | **Funziona.** Si registra solo l'audio. Il PDF non viene scaricato da nessun notebook. Nell'ultima prova dal vivo (10 minuti) il canale trasmetteva filmati di repertorio, non il congresso indicato |
| Trascrizione | audio WAV | SRT per minuto e `trascrizione_completa.srt` (whisper.cpp `base` in Docker) | **Funziona, con errori di testo** (nomi e parole storpiati). Nessuna distinzione di chi parla |
| Estrazione dei claim | resoconto PDF **oppure** SRT | `fact_checking_senato.csv` | **Funziona su sedute reali**, con regole (LLM spenti). PDF: 434 claim (seduta 476) e 1.277 righe, di cui 543 attuali (475, cartella `_verifica`). SRT: 201 claim da una registrazione del 27/11, 18 dalla prova del 28/11. L'estrazione è euristica e va riletta |
| Ricerca delle fonti | claim, query a regole, Tavily | `tentativi_senato.csv`, documenti scaricati | **Funziona tecnicamente, qualità debole.** Tetto di chiamate per esecuzione; ogni ricerca live richiede autorizzazione. Nella prova v7 su 6 claim: 30 risultati, 19 leggibili, quasi tutti estranei. Alcune pagine di senato.it hanno una verifica anti-bot, che non viene aggirata |
| Selezione dei brani | documenti leggibili e claim | `evidenze_senato.csv` (candidata, solo attribuzione, ritirata) | **v9 completata, provata su casi costruiti e documenti salvati.** Una candidata è una fonte da leggere, non un verdetto. Non applicata ai dati originali o pubblicati |
| Verifica delle parti documentate | brano scelto e claim | `parte_coperta`, `parte_non_coperta`, frase che giustifica in `elementi_trovati` | **Introdotta in v8, conservata ed estesa in v9** per le affermazioni. In dubbio la parte resta aperta; una candidata può non documentare nulla. Il contenuto si basa ancora sulle parole. Decisioni, eventi di un atto ed elenchi usano la copertura precedente |
| Revisione umana | claim ed evidenze nei CSV | `stato_revisione`, `esito_umano`, `note_revisore` | **Prevista, non esercitata su dati reali:** nelle quattro cartelle i claim con `esito_umano` sono 0. La protezione al riesame è stata provata su copie, con una revisione inserita per prova |
| Pubblicazione dei risultati | CSV della cartella | HDFS, Parquet, indice Elasticsearch, dashboard Kibana | **Collegata, a comandi manuali.** Ultimo stato verificato: 1.930 documenti nell'indice, 1.195 claim correnti uguali in CSV, Parquet, Elasticsearch e Kibana. Non rieseguita dopo le modifiche v7–v9 |

## HDFS, Spark, Elasticsearch, Kibana, Kafka

| Componente | Collegato alla pipeline | Come | Provato solo separatamente |
|---|---|---|---|
| HDFS | **Sì** | [archivio_hdfs.py](../workers/archivio_hdfs.py) carica CSV, fonte e manifest, con storico delle versioni | — |
| Spark (PySpark, in container) | **Sì** | controllo dopo il caricamento ([spark_controllo_sedute.py](../workers/spark_controllo_sedute.py)), batch HDFS → Parquet ([spark_elabora_sedute.py](../workers/spark_elabora_sedute.py)), pubblicazione ([spark_indicizza_sedute.py](../workers/spark_indicizza_sedute.py)). Fact-checking e selezione girano in locale, non su Spark | — |
| Elasticsearch | **Sì** | [indicizza_es.py](../workers/indicizza_es.py), alias `disinfo-senato-claim`; ricerca con `workers.cerca_claim` | — |
| Kibana | **Sì** | [kibana_dashboard.py](../workers/kibana_dashboard.py) importa [senato_claim.ndjson](../kibana/senato_claim.ndjson); legge l'alias | — |
| Kafka | **No** | nessun codice o notebook della pipeline lo usa | presente in `docker-compose.yml`; il README principale segnala la prova di produzione e consumo di messaggi |

Nessuna orchestrazione: dopo una modifica ai CSV vanno rilanciati archiviazione e indicizzazione. In questa chiusura i
container non sono stati controllati né rieseguiti: lo stato di pubblicazione è quello della prova precedente del
28/11. L'indice contiene evidenze prodotte da selettori precedenti.

## Che cosa è cambiato rispetto alla v8

- **Emendamenti e ordini del giorno** ([voci.py](../workers/voci.py)): se il claim ne cita il numero, si cercano nel
  documento i passaggi su quel numero e sullo stesso atto. Si distinguono **numero assente** (la candidata resta, la
  frase del claim che cita il numero è aperta), **numero diverso o altro atto** (abbinamento `incompatibile`, salvo
  parti indipendenti) e **atto non confermato** (candidata con quella frase aperta). Una legislatura diversa è un altro
  atto.
- **«Lo ha fatto», «farlo»** ([antecedente.py](../workers/antecedente.py)): con un solo antecedente nello stesso
  intervento, azione e oggetto entrano nella scelta del brano, con la soglia di sempre; i nomi propri dell'oggetto
  devono comparire. Solo claim PDF con oratore: l'SRT non garantisce lo stesso intervento.
- Nel notebook cambia solo il passaggio del campo `contesto_intervento`; le query dei 1.767 claim controllati sono
  identiche. `SELECTOR_VERSION = 9`.
- La copertura per parti (v8, [copertura.py](../workers/copertura.py)) resta: il numero ora vincola tutta la frase del
  claim che lo cita quando il passaggio giusto non è stabilito.

## Test eseguiti

- **222 test superati, offline** (`python -m unittest discover -s tests`).
- 29 casi nuovi costruiti, con giudizio atteso fissato prima di scrivere le due modifiche, su quattro varianti.
- Regressione offline su 19 documenti, 15 documenti e **454 abbinamenti in cache**, compresi i brani scartati dalla v8.
- Riesame dei risultati salvati su **copie**: nessuna chiamata di ricerca, storico non accorciato, revisione umana di
  prova non toccata, seconda esecuzione senza nuovi riesami.
- Notebook reale con rete bloccata su una **copia** della seduta 476: tutte le celle superate.

## Osservazioni

### Dati reali già noti

- **454 abbinamenti in cache: i candidati passano da 80 a 70. Eliminati 10 abbinamenti errati sugli emendamenti**
  (numero diverso o assente dal documento, oppure XVII legislatura per un claim della XIX). Il giudizio di «errato» è
  una lettura dell'agente, non una revisione umana; in quella lettura non risultano fonti utili perse.
- **Nessuna nuova fonte reale recuperata.** La scelta di un passaggio giusto lontano nello stesso documento è provata
  solo sui casi costruiti.
- Restano 9 candidati dubbi su claim con numeri, con numero assente: ora non documentano alcuna parte.
- Sui 19 e sui 15 documenti non cambiano le candidature (3 e 2). Sui tre documenti di A2 non cambia nulla.
- La cache non contiene claim con «lo ha fatto» o «farlo»: **non misura la regola sulle riprese**.

### Casi nuovi (costruiti)

| Versione | Emendamenti: attese rispettate | Riprese: attese rispettate | Riprese: fonti utili recuperate |
|---|---|---|---|
| v8 | 5/14 | 8/15 | 0/10 |
| solo emendamenti | 14/14 | 8/15 | 0/10 |
| solo riprese | 5/14 | 14/15 | 6/10 |
| v9 | 14/14 | 14/15 | 6/10 |

**Per le riprese come «lo ha fatto» il recupero è stato osservato solo nei casi costruiti** (compresa la frase con
attribuzione esplicita a partire da claim e contesto reali di A2, con fonte costruita). Casi e codice hanno lo stesso
autore: non è una prova cieca. Dopo la prima esecuzione, regressione e sonde hanno trovato tre errori che i casi non
vedevano (atto non indicato trattato come lo stesso; parere documentato su altri emendamenti; «decreti Salvini» scambiati
per «decreti Bersani»), poi corretti e coperti da test. Il 28/29 sopravvaluta la robustezza.

## Limiti che restano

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
[selezione (v9)](../prove/valutazione/20261128_selezione_v9/rapporto.md). I rapporti più vecchi descrivono lo stato di
allora; alcuni loro collegamenti puntano a file rimasti in locale.

## Che cosa non è nel repository

Il repository è pubblico. Restano solo sul PC di lavoro (esclusi da [.gitignore](../.gitignore)):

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

**Cartella della seduta:** `prove/archivio/senato/2026-11-17_seduta_476/` (PDF), insieme a
`prove/archivio/senato/2026-11-11_seduta_475_verifica/`.

**Attenzione:** eseguire [fact_checking_senato.ipynb](../notebooks/fact_checking_senato.ipynb) su una cartella con
risultati salvati li **riesamina con la v9 anche con `SEARCH_ENABLED = False`**. Usare una copia. La `SESSION_DIRECTORY`
salvata nel notebook punta ancora alla cartella `webtv_20261128_1853`.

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
