# Telegiornali e sedute del Senato

Se hai già le registrazioni di TG1 e TG LA7, usa il notebook d’archivio. Per registrare una prossima edizione, usa quello per le dirette. In entrambi i casi puoi confrontare le trascrizioni dei telegiornali con gli interventi di una seduta del Senato.

| Notebook | Cosa devi fornire | Cosa produce |
| --- | --- | --- |
| [tg_archivio_comparison.ipynb](tg_archivio_comparison.ipynb) | In `SOURCES`, indica la stessa data (`edition_date`) e lo stesso orario (`edition_time`) per i due TG. Per ogni emittente, inserisci in `local_video` il percorso del file MP4 o MKV. Se hai solo il link ufficiale della puntata, lascia `local_video = None` e compila `official_url`. | Per ogni emittente salva l’audio integrale, i sottotitoli SRT e un CSV da annotare in `prove/archive/tg_comparison/<run>/`. Il file locale ha la precedenza. Se il download della puntata fallisce, `acquisizione.json` indica la fonte mancante e il motivo. |
| [tg_live_comparison.ipynb](tg_live_comparison.ipynb) | In `STREAMS`, indica data e fascia dell’edizione. Controlla il palinsesto e imposta l’ora di inizio (`CAPTURE_START_ISO`) e la durata in secondi (`DURATION_SECONDS`). Se lasci `CAPTURE_START_ISO = None`, la registrazione parte quando esegui le celle e dura 30 minuti con le impostazioni predefinite. | Salva registrazioni, sottotitoli SRT e CSV da annotare in `prove/live/tg_comparison/<run>/`. Se LA7 è indisponibile, puoi comunque trascrivere il TG1 e aggiungere LA7 in seguito con `source_mode="replay"` e `replay_url`, oppure con `source_mode="local"` e `local_video`. |
| [senatoweb_retrieval.ipynb](senatoweb_retrieval.ipynb) | Inserisci in `STREAM_URL` l’indirizzo del flusso HLS del Senato e scegli la durata della registrazione. L’impostazione predefinita è un’ora, suddivisa in segmenti da un minuto. | Crea una cartella in `prove/live/senatoweb_runs/` con i file audio WAV, i sottotitoli SRT di ogni segmento e l’indice temporale `segmenti.csv`. La trascrizione dell’intera seduta è disponibile in `trascrizione_completa.srt` e `trascrizione_completa.txt`. |
| [collegamento_tg_senato.ipynb](collegamento_tg_senato.ipynb) | La modalità dimostrativa usa gli esempi inclusi. Per i tuoi dati, imposta `MODALITA = "progetto"` e seleziona la cartella della seduta e quella dei TG. È sufficiente anche una sola emittente. | In `collegamenti_tg_senato.csv` trovi, per ogni collegamento proposto, i due testi, i tempi nelle rispettive registrazioni e un punteggio di somiglianza. Riascolta i passaggi e annota la tua decisione nella colonna `esito`. |

## Da una diretta della Web TV alla dashboard

1. In [senatoweb_retrieval.ipynb](senatoweb_retrieval.ipynb) imposta `DURATION_SECONDS`, un `RUN_NAME` e, se li
   conosci, `EVENT_TYPE` (per esempio `congresso`) ed `EVENT_TITLE`; poi esegui tutte le celle. Rieseguire con lo
   stesso `RUN_NAME` **non registra di nuovo**: aspetta una registrazione in corso, trascrive ciò che manca e permette
   di completare tipo e titolo. Orari, canale e durata finiscono in `registrazione.json`.
2. In [fact_checking_senato.ipynb](fact_checking_senato.ipynb) imposta `SESSION_DIRECTORY` sulla cartella della
   registrazione ed esegui con `SEARCH_ENABLED = False`. L'identificativo (`sen_<codice>`) deriva dalla cartella: non
   è un numero di seduta. I claim ricevono `evento_tipo`, `evento_titolo`, `evento_canale` e
   `registrazione_avviata_il`. Se completi la scheda dopo, riesegui anche questo notebook.
3. Archivia e pubblica (sezioni 5 e 7):

   ```powershell
   .\.venv\Scripts\python.exe -m workers.archivio_hdfs --session prove/live/senatoweb_runs/<run>
   .\.venv\Scripts\python.exe -m workers.indicizza_es
   ```

4. Nella dashboard (sezione 8) scegli la registrazione nel filtro «Seduta o registrazione»; copia l'ID claim dalla
   riga aperta e risali all'audio:

   ```powershell
   .\.venv\Scripts\python.exe -m workers.riascolta <claim_id>
   ```

   Il comando ritaglia il punto indicato dai timestamp SRT in `<cartella>/riascolto/`. L'orario della diretta è una
   stima (nome del primo segmento HLS più il tempo trascorso). La corrispondenza con il parlato va verificata
   ascoltando il ritaglio.

I canali `SENATO_1_00x` possono trasmettere lo stesso canale satellitare, che fra le sedute manda in onda filmati di
repertorio e programmi diversi uno dopo l'altro: controlla il video prima di indicare tipo e titolo.

## Esecuzione e revisione

Avvia Jupyter dalla cartella del progetto che contiene `docker-compose.yml` o da una sua sottocartella. Per acquisire e trascrivere le registrazioni serve Docker in esecuzione. Se fornisci due video locali, il notebook d’archivio li elabora senza collegarsi a RaiPlay o LA7 Play. Al primo avvio può servire Internet per scaricare le immagini Docker e il modello Whisper.

In entrambi i notebook dei TG, scegli un `RUN_NAME` fisso se prevedi di aggiungere la seconda emittente in seguito. Alla fase di annotazione, apri i file `*_annotazioni.csv`, verifica chi parla e il tipo di voce, quindi imposta `verified=yes` sulle righe controllate. Il confronto richiede almeno una riga verificata per edizione e produce `confronto_metriche.csv` e `confronto_per_categoria.csv`. Le percentuali sono calcolate sulla durata dei soli segmenti verificati.

Per collegare un’edizione d’archivio a una seduta, imposta `CARTELLA_SENATO` sul percorso della seduta e `CARTELLA_TG = "prove/archive/tg_comparison/<run>"`, sostituendo `<run>` con il nome della tua cartella. La ricerca automatica considera le cartelle dei TG in diretta. Per ogni emittente, il notebook usa le righe verificate del CSV oppure, se mancano, i sottotitoli SRT.

# Fact-checking di una seduta del Senato

Notebook: [fact_checking_senato.ipynb](fact_checking_senato.ipynb). Serve il kernel del progetto con `ipykernel` e,
per il resoconto PDF, `pypdf` (`python -m pip install ipykernel pypdf`).

## 1. Preparare la cartella della seduta

Una cartella per seduta, per esempio `prove/archivio/senato/<data>_seduta_<numero>/`, con almeno una fonte:

- **Resoconto ufficiale:** scarica dal sito del Senato il PDF del resoconto stenografico dell'Assemblea e salvalo come
  `resoconto_ufficiale.pdf`. Se è già nella cartella non serve altro. Nessun notebook lo scarica.
- **Diretta:** esegui [senatoweb_retrieval.ipynb](senatoweb_retrieval.ipynb) e usa la sua cartella
  `prove/live/senatoweb_runs/<run>/`, che contiene `trascrizione_completa.srt`. Serve solo se vuoi i claim dall'audio.

Facoltativo: un `progress.json` con `"resoconto_url"` permette di riconoscere le fonti che sono il resoconto della
seduta stessa tramite il loro indirizzo.

## 2. Estrarre i claim

Nella prima cella imposta `SESSION_DIRECTORY`; se la cartella contiene sia PDF sia SRT imposta anche
`CLAIM_SOURCE = "pdf"` o `"srt"`. Lascia `SEARCH_ENABLED = False` ed esegui tutte le celle. Il riepilogo indica
fonte usata, numero di claim e file salvati. Rieseguire con la stessa fonte non modifica i file.

I claim vengono da **una sola fonte**. Cambiando fonte, o se le regole di estrazione producono claim diversi, quelli
precedenti restano nel CSV con `presente_nell_ultima_estrazione=false`, insieme a ricerche ed esiti. Nessun esito
passa a un claim con ID diverso.

**Decisioni parlamentari.** Nei CSV `oggetto_decisione`, `esito_decisione` e `organo_decisione` riportano ciò che
dichiara il testo. «Non posto ai voti», «accolto» e «accolto come raccomandazione» restano distinti; una proposta o un
parere conforme detti in un altro passaggio stanno in `passaggi_collegati` e non cambiano l'esito. Una dichiarazione di
voto o il parere di un organismo esterno riferito in un intervento sono affermazioni. Se cambiano le regole, i claim
con citazione diversa ricevono un nuovo ID e i precedenti restano nel file con le loro revisioni.

**Affermazioni.** `frase_nucleo` e `citazione` restano le parole della fonte. `proposizione` è la parte verificabile
della frase; intenzioni di voto e commenti separabili stanno in `parti_escluse`. `modalita_fatto` segnala negazioni,
condizioni, tempi futuri e richieste: una scadenza o una proposta non è un fatto avvenuto. Quando la frase rimanda a
una precedente («quella lettera»), `riferimenti_risolti` riporta l'antecedente con la frase e le pagine che lo
mostrano; è un collegamento automatico, da controllare. La data della seduta non viene attribuita al fatto.

## 3. Cercare le fonti

**Prima di cercare**, con `SEARCH_ENABLED = False`, leggi `controllo/controllo_query.csv`: contiene la query di partenza
di ogni claim nell'ordine di elaborazione e gli avvisi (`avviso_query`) sui riferimenti rimasti ambigui. La query parte
dalla frase principale; il contesto si aggiunge solo per identificare il fatto. Voti, pareri e ammissibilità includono
oggetto, atto, legislatura e seduta. Per l'SRT non sono disponibili atto, data e parlante.

Quando una frase è troppo lunga, la query ne tiene segmenti interi, dando la precedenza a norme, atti, quantità,
date e nomi; ciò che resta fuori è elencato nell'avviso. La selezione si basa su regole: leggi comunque le query.

**Elenchi di persone.** Ogni voce entra in una query con i propri dettagli, quindi un elenco può richiedere più
ricerche. In `controllo/copertura_elenchi.csv` (e nella colonna `copertura_elenco`) ogni voce ha tre informazioni
distinte: le query che l'hanno inclusa; i risultati di quelle query letti, illeggibili o non ancora aperti (sono
condivisi tra le voci della stessa query); che cosa documentano le fonti collegate (nome, età, luogo, evento).
«Cercata» riguarda solo il tentativo. Una fonte senza il nome è parziale e l'identità resta da accertare; anche con il
nome va verificata. Un brano che riporta il nome con un'altra età non viene collegato alla voce.

La ripresa segue questo ordine, e `prossima_azione` lo mostra:

1. apre senza chiamate i risultati già restituiti e non ancora letti;
2. fa una prima ricerca per ogni voce non ancora cercata;
3. per le voci rimaste senza una fonte utile prova una formulazione con la sola voce e l'accaduto, finché restano
   ricerche entro `MAX_SEARCH_ATTEMPTS_PER_CLAIM`. È un'alternativa da verificare, non una query migliore dimostrata.

Per ogni ricerca si leggono al massimo `MAX_DOCUMENTS_PER_ATTEMPT` documenti: un URL illeggibile non occupa un posto.
`MAX_OPENINGS_PER_ATTEMPT` limita le aperture complessive. Una pagina di blocco o negata si apre una sola volta per
claim; un errore temporaneo al massimo `MAX_OPENINGS_PER_URL` volte, in esecuzioni diverse. Ogni apertura resta nel
registro (`storico_aperture` in `tentativi_senato.csv`). Quando le azioni finiscono, la motivazione nomina le voci
senza riscontro e il perché. Le voci che non entrano nel limite sono `fuori_limite` (`elenco_incompleto`). Queste
regole di apertura valgono per gli elenchi; per gli altri claim si aprono i primi `MAX_DOCUMENTS_PER_ATTEMPT`
risultati. Un elenco con risultati ancora da aprire passa in testa all'ordine di elaborazione.

`MAX_PROVIDER_CALLS_PER_RUN` è il tetto totale di richieste al provider di ricerca **per ogni esecuzione**, comprese
quelle fallite (`None`: nessun tetto). Al tetto il claim in corso resta aperto; rieseguendo si riparte senza ripetere
le ricerche riuscite. Ogni nuova esecuzione può spendere di nuovo fino al tetto. Non conta il download dei documenti
trovati né un eventuale LLM, e non si può usare insieme a `FORCE_RERUN_SEARCH`.

Prima prova live: il notebook ha già `SEARCH_PROVIDER = "tavily"` e `MAX_PROVIDER_CALLS_PER_RUN = 10`; imposta
solo `SEARCH_ENABLED = True`, esegui una volta e riportalo a `False`.

**Download falliti.** Se il provider ha restituito gli URL ma nessun documento è stato letto (anche per
un'interruzione), la ripresa riapre gli URL salvati senza spendere chiamate. Il 28 novembre 2026 le richieste di prova
a `senato.it` hanno ricevuto HTTP 202, 0 byte e `x-amzn-waf-action: challenge`: il sito chiede una verifica del browser.
Il notebook registra la causa e non la aggira; lo snippet del provider non sostituisce il testo mancante.

**Stati della ricerca e riesame.** `stato_ricerca` distingue una ricerca `completata` da una in cui non è stata
letta una fonte potenzialmente decisiva (`accesso_impedito`: il claim resta aperto ed entra in `da_riesaminare.csv`).
Per le decisioni, `riscontro_pdf_locale` mostra pagina e testo del resoconto locale, che non sostituisce l'URL non
letto. All'avvio di ogni esecuzione, anche con `SEARCH_ENABLED = False`, le ricerche salvate con un selettore
precedente vengono rivalutate sui soli documenti salvati; la valutazione precedente resta nelle colonne di storico e
i claim revisionati a mano non cambiano. Piè di pagina, pagine di blocco e schermate di accesso contano come non
letti anche se in cache, e a una ricerca successiva vengono riscaricati.

**Che cosa succede agli URL.** Passaggio e accettazione si basano solo sul testo del documento acquisito.
Per voti, pareri e ammissibilità contano insieme atto, oggetto e tipo di decisione; per le statistiche argomento,
cifra con unità, periodo e territorio, distinguendo ciò che manca (`copertura = parziale`) da ciò che è
incompatibile (fonte scartata). La ricerca si ferma in anticipo solo per una decisione identificata per intero in un
atto parlamentare. Dopo l'esecuzione leggi `controllo/controllo_fonti.csv`: una riga per ogni URL restituito, con
stato, motivo e brano. Il selettore confronta parole, cifre e riferimenti: non capisce il significato, quindi può
scartare una parafrasi o raccogliere un brano che usa le stesse parole per un altro fatto.

**Affermazioni: soggetto, azione e oggetto** ([workers/fatto_cercato.py](../workers/fatto_cercato.py)). In tre casi non
bastano le parole sparse: serve un brano che colleghi gli elementi.

- «l'ha fatto» / «farlo»: l'azione e l'oggetto vengono dal contesto solo se c'è **un solo** antecedente; con più
  antecedenti l'ambiguità resta scritta. Una promessa, una proposta o una negazione non documentano un'azione compiuta.
- Un soggetto identificabile che propone o compie l'azione (dalla frase, o dal contesto se la frase non ha verbo):
  se il brano la attribuisce a un altro la fonte è `incompatibile`. Chi pronuncia la frase non è per questo il soggetto.
  Le sigle valgono solo se il documento permette di scioglierle. Per il Governo, un atto che non lo nomina resta
  leggibile, con il soggetto fra le cose da verificare.
- «migliaia/milioni di persone» senza cifra: servono persone e azione nella stessa frase e l'oggetto vicino.

**Scelta del brano: numeri di emendamento e riprese** ([workers/voci.py](../workers/voci.py),
[workers/antecedente.py](../workers/antecedente.py)).

- **Emendamenti e ordini del giorno.** Se il claim ne cita il numero, si cercano prima nel documento i passaggi su
  quel numero dello stesso atto. «Stesso atto» richiede l'atto del claim (o il decreto) accanto alla menzione; una
  legislatura diversa è un altro atto. Se il claim non indica l'atto, il passaggio resta candidato ma le parti restano
  aperte. Senza un passaggio adatto si distingue **numero assente** (la candidata resta, con la frase del claim che lo
  cita aperta) da **numero diverso** o **altro atto** (l'abbinamento è `incompatibile`, salvo parti indipendenti).
- **«Lo ha fatto», «farlo».** Con un solo antecedente nelle frasi precedenti **dello stesso intervento**, azione e
  oggetto sostituiscono la ripresa nella scelta del brano, con la soglia di sempre; i nomi propri dell'oggetto devono
  comparire. Con più antecedenti non se ne sceglie nessuno. Vale solo per i claim da PDF con oratore: l'SRT non
  distingue chi parla. Le regole si aggiungono al confronto consueto: senza un passaggio collegato decide quello.

**Copertura: che cosa il brano documenta** ([workers/copertura.py](../workers/copertura.py)). Una parte è in
`parte_coperta` solo se il brano la mostra; in `elementi_trovati` c'è la frase che la giustifica, e
`parte_non_coperta` dice perché il resto è aperto.

- **Chi agisce.** Se il claim dice che qualcuno ha compiuto o proposto qualcosa, l'attribuzione resta aperta finché
  una frase del brano non fa di quel soggetto l'autore di quell'azione. Un brano che descrive la misura e tace, o che
  nomina il soggetto soltanto, non basta. Promesse, negazioni e condizionali non attestano un'azione compiuta.
- **«Lo ha fatto», «farlo».** Si documenta ciò che la frase nomina (per esempio la legge) separatamente da ciò a cui
  la ripresa rimanda.
- **Numeri e nomi.** Numero e data di un atto, numeri di emendamenti e articoli e nomi propri devono stare nel brano;
  la parte con «su cui», «che»… eredita il numero di quella precedente.

La copertura non cambia quale brano viene scelto né se la fonte è candidata: una candidata può non avere **nessuna**
parte documentata. Il riconoscimento di chi agisce usa forme verbali limitate; quando non le riconosce lascia aperto.

`elementi_trovati` riporta il fatto cercato; `parte_coperta` e `parte_non_coperta` che cosa resta da verificare, primati
compresi. Una fonte resta **candidata**, non è un verdetto. Sono regole su forme dell'italiano, con elenchi chiusi di
verbi: soggetti non riconosciuti, altre riprese («ci è riuscito»), pronomi e parafrasi seguono il confronto sulle
parole. Decisioni, eventi di un atto ed elenchi di persone non cambiano.


Controlla i claim e il credito del provider (fino a 5 ricerche per claim), metti la chiave in `.env`
(per esempio `TAVILY_API_KEY`) e imposta `SEARCH_ENABLED = True`. Per una prova limitata imposta
`SIMULATE_INTERRUPT_AFTER_CLAIM = 3`: l'esecuzione termina con un `KeyboardInterrupt` voluto; poi riportalo a `None`.
Rieseguendo, il lavoro riprende dai claim aperti. Senza LLM, una fonte candidata lascia il claim `da_verificare`.

## 4. Leggere e revisionare

| Nella cartella della seduta | Contenuto |
| --- | --- |
| `fact_checking_senato.csv` | claim con passaggio, esito e motivo. Filtra `presente_nell_ultima_estrazione = true` per quelli attuali |
| `evidenze_senato.csv` | fonti raccolte, collegate con `claim_id` |
| `tentativi_senato.csv` | ricerche eseguite, errori e risultati scartati |
| `da_riesaminare.csv` | esiti da riesaminare, anche di estrazioni precedenti (colonna `estrazione`). Viene rigenerato |
| `controllo/` | `controllo_citazioni.csv` (pagine o sottotitoli), `controllo_tentativi.csv`, `controllo_passaggi.csv`, `copertura_elenchi.csv` |
| `backup/` | CSV precedenti a ogni modifica |

Per revisionare, in `fact_checking_senato.csv` compila `stato_revisione` (un valore diverso da `da_revisionare`),
`esito_umano` e `note_revisore`, **non** in `da_riesaminare.csv`. Chiudi il file prima di rieseguire.

Per il PDF il claim riporta `pagine`, `oratore`, `atto_in_esame`; `[...]` indica un salto nella citazione.
`tipo_decisione = parere_commissione` non è l'esito di un voto in Aula. Per l'SRT riporta `sottotitolo_ids` e
`timestamp_inizio`/`timestamp_fine`. L'estrazione è euristica: va riletta.

## 5. Archiviare su HDFS e controllare con PySpark

Notebook: [archivio_hdfs_senato.ipynb](archivio_hdfs_senato.ipynb). Dopo il fact-checking di una cartella, imposta la
stessa `SESSION_DIRECTORY` ed esegui tutte le celle. Servono i container:
`docker compose up -d namenode datanode spark-master spark-worker`. Da terminale, con lo stesso effetto:

```powershell
.\.venv\Scripts\python.exe -m workers.archivio_hdfs --session prove\archivio\senato\<cartella>
```

`--solo-controllo` non carica nulla e confronta la cartella con ciò che è già su HDFS. Da Git Bash, se si passa
`--hdfs-base`, serve `MSYS_NO_PATHCONV=1`. La cartella locale viene solo letta e non si fanno ricerche.

**Che cosa si carica:** i tre CSV, byte per byte (quindi con stati, storico e revisioni), la fonte dei claim correnti
(PDF o SRT; anche l'altra, se è presente e qualche claim storico ne viene) e un `manifest.json` con impronte,
cartella di origine e fonte. `progress.json`, documenti scaricati, backup e `controllo/` non si caricano. Claim aperti
ed evidenze con la sola intestazione sono ammessi. Il `seduta_id` si legge dai CSV, non dal nome della cartella.

| Percorso HDFS | Contenuto |
| --- | --- |
| `/disinformation/raw/senato/<seduta_id>/` | versione corrente: una sola per seduta |
| `/disinformation/storico/senato/<seduta_id>/<versione>/` | versioni sostituite, mai cancellate |
| `/disinformation/staging/senato/` | caricamento in corso e blocco della seduta |

**Ricaricare.** Se i file non sono cambiati non si crea nulla (`invariata`). Altrimenti la nuova copia viene scritta
in `staging`, riletta, e solo allora prende il posto della corrente, che passa nello storico. Le altre sedute non
vengono toccate. Il caricamento si ferma, senza modificare HDFS, se:

- i tre CSV non sono coerenti (ID ripetuti, `seduta_id` diversi, righe senza il loro claim) o mancano;
- la seduta su HDFS viene da **un'altra cartella** (`ALLOW_OTHER_FOLDER` o `--consenti-altra-cartella`);
- la copia locale **perderebbe** claim, evidenze, tentativi, revisioni umane o storico, o ha claim più vecchi, per
  esempio dopo aver ripristinato un backup (`ALLOW_REMOVALS` o `--consenti-rimozioni`). Serve la stessa opzione se
  la copia corrente su HDFS non corrisponde più al suo manifest. Anche dopo `FORCE_RERUN_SEARCH` può servire.

Se un caricamento viene interrotto di colpo può restare il blocco `staging/senato/<seduta_id>.lock`: il messaggio
indica il comando per toglierlo, da usare solo se non ci sono altri caricamenti in corso. Se l'interruzione cade tra i
due spostamenti, la versione precedente è nello storico e basta ripetere il caricamento.

**Che cosa controlla PySpark** ([spark_controllo_sedute.py](../workers/spark_controllo_sedute.py), inviato al cluster
con `spark-submit`): legge tutte le sedute correnti solo da HDFS. Per quella scelta, impronta di ogni file, colonne,
**ogni riga** e conteggi (claim correnti e storici, evidenze e tentativi, stati) devono coincidere con il calcolo
locale. In ogni seduta, evidenze e tentativi devono puntare a un claim con lo stesso `seduta_id`, le evidenze a
tentativi del proprio claim e le chiavi devono essere uniche. Tra sedute non devono esserci claim ripetuti. Un claim è
storico solo se `presente_nell_ultima_estrazione=false`; nei formati vecchi, senza il segno, conta come corrente.

**Leggere i dati in altri job.** Usa `read_csv` del job. Con le opzioni predefinite Spark altera dei campi senza dare
errori: cambia i ritorni a capo dentro i testi e cancella i caratteri NUL. Leggi **un CSV alla volta** e unisci con
`unionByName(..., allowMissingColumns=True)`: le sedute possono avere colonne diverse e una lettura unica applica le
colonne del primo file a tutti.

## 6. Elaborare le sedute archiviate in Parquet

Job batch [spark_elabora_sedute.py](../workers/spark_elabora_sedute.py). Legge soltanto da HDFS, scopre da sé tutte
le sedute in `/disinformation/raw/senato/` (comprese quelle aggiunte dopo) e non fa ricerche. Dalla cartella del
progetto, in PowerShell, con i container avviati:

```powershell
.\.venv\Scripts\python.exe -m workers.elabora_hdfs
```

Il comando invia il job al cluster, stampa percorsi, esito per seduta e la query dei conteggi, poi li ricalcola
applicando ai CSV raw (letti da HDFS) le funzioni di `fact_checking_senato.ipynb`. Codici di uscita: `0` superato,
`1` differenze o sedute non elaborabili, `2` errore.

| Opzione | Effetto |
| --- | --- |
| `--solo-query` | non scrive: verifica i Parquet esistenti e li interroga |
| `--ricostruisci` | riscrive tutte le sedute, anche se invariate |
| `--rimuovi-sedute-assenti` | toglie i dati elaborati di sedute che non sono più in raw (altrimenti le segnala soltanto) |
| `--salva-rapporto <file>` | salva il rapporto completo in JSON |
| `--hdfs-base <percorso>` | radice diversa da `/disinformation` |

**Percorsi:** `/disinformation/processed/senato/<tabella>/seduta_id=<id>/part-*.snappy.parquet`.

| Tabella | Contenuto |
| --- | --- |
| `claim`, `evidenze`, `tentativi` | tutte le righe e le colonne dei CSV, come testo. `null` = colonna assente nel formato della seduta; colonne non previste in `altre_colonne` (mappa). Più `versione_raw` |
| `vista_claim` | una riga per claim (`seduta_id`, `claim_id`), anche senza evidenze o tentativi |

In `vista_claim`: `citazione`; riferimento alla fonte (`fonte_claim`, `riferimento_fonte`, `pagine`,
`sottotitolo_ids`, `timestamp_inizio`/`fine`, `parlante`, `file_origine`, `percorso_fonte_hdfs`); `corrente`;
`ricerca_conclusa`, `stato_ricerca`, `esito_proposto`, `metodo_esito`; `stato_revisione`,
`revisione_umana_presente`, `esito_umano`, `note_revisore`, `motivo_riesame`; `n_evidenze` con le parti
`n_evidenze_candidate`, `_solo_attribuzione`, `_ritirate`, `_altre_relazioni`; `ha_fonte_candidata`; `n_tentativi`;
`cartella_origine`, `versione_raw`.

Tre cose restano distinte. Una **fonte candidata** (`relazione = 'candidata'`) è una fonte da leggere. La **ricerca
conclusa** dice solo che la ricerca è terminata. Il **verdetto umano** è soltanto `esito_umano`: `esito_proposto` è
automatico, anche quando nei formati precedenti dice `supportata`. Le relazioni di quei formati (`supporta`,
`contraddice`, ...) sono contate in `n_evidenze_altre_relazioni`, non tra le candidate. `n_evidenze` conta tutte le
righe, anche quelle ritirate. Evidenze e tentativi sono aggregati ciascuno per claim prima del collegamento.

**Conteggi per seduta** (la query è in `QUERY` nel job): claim corrente se `presente_nell_ultima_estrazione` non è
`false`; con fonte candidata se ha almeno un'evidenza candidata; **da revisionare** se non ha revisione umana
(`stato_revisione` vuoto o `da_revisionare` ed `esito_umano` vuoto), anche se non è ancora stato cercato; **in coda
di riesame** il sottoinsieme che il notebook mette in `da_riesaminare.csv` (accesso impedito, esito automatico
precedente o fonti da leggere). La coda del notebook comprende anche claim storici, riportati a parte.

**Aggiornamenti.** A ogni esecuzione il job calcola il risultato atteso da raw e lo confronta con quello salvato. Si
riscrivono solo le partizioni diverse: a parità di input non si scrive nulla, le altre sedute non vengono toccate e
una partizione mancante o rovinata si ricostruisce. Ogni partizione è scritta in `staging/senato_elaborati/`, riletta
e poi spostata. Una seduta con file diversi dal manifest, CSV malformati o riferimenti rotti non viene elaborata: i
suoi dati precedenti restano, il comando lo segnala e le altre procedono. Le quattro tabelle di una seduta si
spostano una alla volta: non interrogarle mentre il job scrive. Dopo un'interruzione basta rieseguirlo; se resta
`staging/senato_elaborati.lock`, il messaggio indica come toglierlo.

**Leggere i Parquet.** Si può interrogare la radice di una tabella; `seduta_id` è la partizione. Per esempio:

```powershell
docker exec disinfo-spark-master /opt/spark/bin/spark-sql --master spark://spark-master:7077 --conf spark.sql.sources.partitionColumnTypeInference.enabled=false -e 'SELECT seduta_id, count_if(corrente) AS correnti, sum(n_evidenze) AS evidenze, sum(n_tentativi) AS tentativi FROM parquet.`/disinformation/processed/senato/vista_claim` GROUP BY seduta_id ORDER BY seduta_id'
```

Se il notebook inizia a salvare una colonna nuova, il test `test_elabora_hdfs.py` chiede di aggiungerla a `COLUMNS`
nel job; fino ad allora finisce in `altre_colonne`.

## 7. Cercare nei claim con Elasticsearch

Con i container avviati (`docker compose up -d namenode datanode spark-master spark-worker elasticsearch`), dalla
cartella del progetto in PowerShell:

```powershell
.\.venv\Scripts\python.exe -m workers.indicizza_es
```

Il comando esegue prima il batch (sezione 6): se non è superato, Elasticsearch non viene toccato. Poi il job
[spark_indicizza_sedute.py](../workers/spark_indicizza_sedute.py) legge `/disinformation/processed/senato/vista_claim/`,
con le partizioni scoperte da sé, e pubblica un documento per claim, correnti e storici.

**Alias:** `disinfo-senato-claim`. `_id` = `<seduta_id>:<claim_id>`. In Kibana crea la data view con **esattamente**
questo nome, senza campo temporale. Dietro l'alias c'è un indice `disinfo-versione-senato-claim-<data>`: non usarlo
direttamente.

| Opzione | Effetto |
| --- | --- |
| `--solo-controllo` | confronta l'alias con i Parquet senza batch e senza scrivere |
| `--ricostruisci` | crea un indice nuovo anche se i documenti non cambiano |
| `--consenti-rimozioni` | pubblica anche se alcuni documenti dell'indice corrente non ci sono più nei Parquet |
| `--salva-rapporto <file>` | salva il rapporto in JSON |

Codici di uscita: `0` superato, `1` non pubblicato o differenze, `2` errore (per esempio blocco presente).

**Campi** ([es_claim.py](../workers/es_claim.py), mapping `strict`): le colonne di `vista_claim` con gli stessi valori.
ID, stati ed esiti sono `keyword`, gli indicatori `boolean`, i conteggi `integer`. `citazione` è testo con analisi
italiana; `citazione.esatta` cerca le parole come sono, separando le elisioni (`dell'energia`). Per risalire alla
fonte: `riferimento_fonte`, `pagine`, `sottotitolo_ids`, `timestamp_inizio`/`fine`, `percorso_fonte_hdfs`,
`file_origine`. Campi derivati solo per filtrare: `da_revisionare`, `in_coda_di_riesame`, `pagine_numeri`,
`sottotitoli` e `stato_ricerca_filtro` (sotto). `stato_ricerca` resta il valore scritto all'origine, per la
tracciabilità: `""` vuoto, `null` se il formato non ha la colonna.

**Stato della ricerca (`stato_ricerca_filtro`).** La regola è una sola, `search_state` in
[es_claim.py](../workers/es_claim.py), con le etichette. La applica l'indicizzatore; il controllo con Spark la usa sui
valori di origine nei Parquet; `cerca_claim` e Kibana leggono il campo dell'indice senza ricalcolarlo.

| Condizione, in ordine | Codice | Etichetta |
| --- | --- | --- |
| stato scritto, qualunque sia | lo stesso valore | per esempio «Completata», «Da completare», «Accesso impedito» |
| vuoto o assente, `ricerca_conclusa` | `conclusa_stato_non_registrato` | Conclusa (stato non registrato) |
| altrimenti, `n_tentativi` > 0 | `tentativi_stato_non_registrato` | Con tentativi (stato non registrato) |
| altrimenti, dati insufficienti | `non_determinabile` | Non determinabile (dati insufficienti) |
| altrimenti | `non_iniziata` | Mai iniziata |

I dati sono insufficienti se il formato non ha la colonna `stato_ricerca` (nella vista una ricerca «non conclusa» non
si distingue da un dato non registrato), se mancano i valori, oppure se senza alcun tentativo restano evidenze, un
metodo di esito o un esito proposto diverso da `da_verificare`. Uno stato scritto non previsto resta com'è.

Se cambia questa regola non serve toccare i Parquet: `indicizza_es` confronta il contenuto dei documenti, pubblica una
versione nuova (anche se il batch è `invariata`) e, a parità di regola e dati, la volta dopo risulta `invariato`.
`ha_fonte_candidata` indica una fonte da leggere, `esito_proposto` è automatico, il solo
verdetto umano è `esito_umano`.

**Aggiornamenti.** Il job tiene il blocco del batch per tutta la durata, quindi non legge partizioni durante la loro
sostituzione, e pubblica solo se ogni `vista_claim` corrisponde ai dati raw attuali. Se i documenti non cambiano non
scrive nulla (`invariato`). Altrimenti carica un indice nuovo, rilegge tutti i documenti, confronta con Spark
conteggi per seduta e totali, filtri e un claim senza evidenze per seduta, e solo allora sposta l'alias con
un'operazione atomica. Un errore di lettura, un caricamento interrotto o un controllo non superato lasciano l'alias
sull'ultima versione completa. Un claim diventato storico è aggiornato con la versione nuova. Se dei documenti
scompaiono, la pubblicazione si ferma e li elenca finché non si usa `--consenti-rimozioni`. Si conserva l'indice
precedente; i più vecchi e quelli incompleti creati da questo flusso si tolgono, gli altri indici non si toccano.
Per tornare a mano alla versione precedente si sposta l'alias con `POST _aliases`. Il comando va comunque rieseguito
dopo ogni batch: l'indice non si aggiorna da solo.

**Cercare:**

```powershell
.\.venv\Scripts\python.exe -m workers.cerca_claim "trasporto pubblico locale"
.\.venv\Scripts\python.exe -m workers.cerca_claim --correnti --fonte-candidata si
```

La frase si cerca con le parole nello stesso ordine. Filtri: `--seduta`, `--stato-ricerca`, `--fonte-candidata si|no`,
`--da-revisionare si|no`, `--stato-revisione`, `--correnti` o `--storici`; `--mostra-query` stampa la query per Dev
Tools di Kibana. `--simili` usa lo stemmer italiano leggero di Elasticsearch: unisce per esempio `comunale` e
`comunali`, ma non cambia le parole brevi (`costo` e `costi` restano distinte) e non trova sinonimi. Dal computer si
usa `127.0.0.1:9200`: con `localhost` Windows prova prima IPv6 e ogni richiesta aspetta circa due secondi.

## 8. Dashboard Kibana

Prima i claim devono essere nell'alias (sezione 7). Dalla cartella del progetto, in PowerShell:

```powershell
docker compose up -d elasticsearch kibana
.\.venv\Scripts\python.exe -m workers.kibana_dashboard --apri
```

Il comando aspetta che Kibana sia disponibile (dopo l'avvio può volerci un minuto o due), controlla l'alias e i campi,
importa [kibana/senato_claim.ndjson](../kibana/senato_claim.ndjson), verifica che non ci siano copie e apre la
dashboard. Senza `--apri` stampa soltanto i collegamenti:

- Claim correnti: <http://127.0.0.1:5601/app/dashboards#/view/disinfo-senato-claim-correnti>
- Claim storici: <http://127.0.0.1:5601/app/dashboards#/view/disinfo-senato-claim-storici>

Ripetere il comando aggiorna gli stessi 29 oggetti (ID fissi), **sovrascrivendo le modifiche fatte a mano** a quegli
oggetti: per personalizzare, salva una copia con un altro nome. Il file si può importare anche da *Stack Management >
Saved Objects*. È preparato per Kibana 9.5 (la versione di `docker-compose.yml`). Per cambiare la dashboard si
modifica [kibana_dashboard.py](../workers/kibana_dashboard.py) e si rigenera il file con `--genera`.

**Correnti e storici** sono due dashboard con lo stesso contenuto. L'insieme è scritto nel titolo e nell'avviso in
cima, che contiene il collegamento all'altra, ed è un filtro salvato dentro ogni pannello: filtri e ricerche possono
solo restringerlo. Cercare `corrente : false` nei correnti non mostra nulla. Passando da una all'altra i filtri
scelti non vengono mantenuti.

**Contenuto.** Quattro indicatori (conteggi di documenti: un documento per claim, anche con più fonti); tre tabelle
distinte per stato della ricerca, presenza di una fonte candidata ed esito umano; riepilogo per seduta; tabella dei
claim con citazione, seduta, pagina PDF o timestamp SRT, evidenze, candidate, tentativi e stato della revisione.
Aprendo una riga si leggono la citazione intera, l'ID del claim, la cartella di origine e la fonte su HDFS. La
tabella carica al massimo 500 righe. Filtri: seduta, stato ricerca, fonte candidata, stato revisione, esito umano; le
opzioni vengono dai dati.

**Ricerca:** nella barra in alto, per esempio `citazione : "trasporto pubblico locale"` (analisi italiana) oppure
`citazione.esatta : "..."` (parole come sono). Il selettore del tempo, che Kibana mostra comunque, non ha effetto:
non c'è un campo temporale.

**Aggiornamenti.** La data view `disinfo-senato-claim` legge l'alias, senza asterisco: nuove versioni dell'indice e
nuove sedute PDF o SRT compaiono con «Refresh» o ricaricando la pagina, senza reinstallare. I numeri non sono salvati
nella dashboard.

**Analisi delle verifiche.** Sotto gli indicatori:

- **Quando emergono i claim:** barre per minuto di inizio (1 = da 00:00 a 00:59), una volta per claim, con i minuti a
  zero. La durata viene dalla trascrizione archiviata su HDFS. Per leggere i minuti scegli una sola registrazione; i
  resoconti PDF non hanno minuti.
- **Quanti hanno trovato una fonte:** categorie esclusive che sommano ai claim della selezione (con fonte candidata,
  cercato senza fonte utile, non verificabile dal contesto, in sospeso, non ancora esaminato).
- **Da dove vengono le candidature:** claim distinti con almeno una candidatura automatica, oppure con candidature
  emerse solo dalla lettura di chi analizza. La decisione automatica viene dal registro dei tentativi; aprendo una riga,
  «Candidature: dettaglio» riporta per ogni fonte provenienza, parte documentata e parte aperta. Una candidatura
  automatica su una pagina aperta a mano oltre il limite è segnalata. Nessuna delle due è una revisione umana.
- **Quali rivedere per primi:** citazione, timestamp, tentativi, candidate, perché resta aperto, esito umano e
  indirizzi delle candidate, ordinati per priorità di lettura.

Un clic su una barra aggiunge il filtro corrispondente (si toglie dalla barra dei filtri; Kibana lo ricorda finché
resta aperta la sessione). Le regole di categoria, motivo e priorità sono in [es_claim.py](../workers/es_claim.py).
`verificabilita` e `motivo_apertura` sono colonne facoltative di `fact_checking_senato.csv`, compilate da chi legge i
claim: senza, un claim mai cercato risulta «non ancora esaminato». **Nessuna di queste voci è un giudizio sulla
veridicità**: lo è solo `esito_umano`.

**Stato della ricerca.** Tabella, filtro e distribuzione usano il campo `stato_ricerca_filtro` dell'indice
(sezione 7); la dashboard non calcola nulla e aggiunge soltanto le etichette, prese dalla stessa regola. Aprendo una
riga si vede anche «Stato ricerca scritto all'origine». Dopo una modifica della regola esegui prima `indicizza_es` e
poi `kibana_dashboard`. Il menu dei filtri elenca i valori e i conteggi di **tutti** i documenti, correnti e storici
insieme, perché il filtro dell'insieme sta nei pannelli: pannelli e tabella mostrano solo l'insieme della dashboard, e
scegliere un valore che lì non esiste dà zero.

Con la sicurezza disattivata, nel log del browser compaiono risposte 403/404/500 di funzioni di Kibana legate
all'utente (profilo, notifiche, registro delle visite): la stessa risposta 500 si ottiene per una dashboard creata da
Kibana, e le richieste dei dati non ne sono interessate.

## Codice condiviso e test

Estrattore PDF: [workers/resoconto_senato.py](../workers/resoconto_senato.py); proposizioni, riferimenti, query compatte ed
elenchi: [workers/affermazioni.py](../workers/affermazioni.py); oggetto, organo ed esito delle
decisioni: [workers/decisioni_parlamentari.py](../workers/decisioni_parlamentari.py); controlli:
[workers/controlli_seduta.py](../workers/controlli_seduta.py); selezione di passaggi e fonti:
[workers/selezione_fonti.py](../workers/selezione_fonti.py) e
[workers/fatto_cercato.py](../workers/fatto_cercato.py); ripresa degli elenchi:
[workers/ripresa_elenchi.py](../workers/ripresa_elenchi.py); archivio su HDFS:
[workers/archivio_hdfs.py](../workers/archivio_hdfs.py); elaborazione in Parquet:
[workers/elabora_hdfs.py](../workers/elabora_hdfs.py); indice e ricerca:
[workers/es_claim.py](../workers/es_claim.py), [workers/indicizza_es.py](../workers/indicizza_es.py),
[workers/cerca_claim.py](../workers/cerca_claim.py); dashboard:
[workers/kibana_dashboard.py](../workers/kibana_dashboard.py). Test, dalla cartella del progetto:
`python -m unittest discover -s tests`.
