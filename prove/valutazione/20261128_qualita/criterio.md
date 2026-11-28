# Criterio di campionamento (scritto prima di estrarre il campione e prima di qualsiasi ricerca)

**Popolazione:** i claim correnti delle quattro cartelle pubblicate su HDFS:
PDF 2026-11-11_seduta_475_verifica e 2026-11-17_seduta_476; SRT 20261127_113310 e webtv_20261128_1853.

**Caselle (5 claim):** PDF-evento, SRT-evento, PDF-numero, SRT-numero, PDF-decisione.

**Bacino di ogni casella, per campi dell'estrattore:**
- decisione: `tipo_decisione` non vuoto;
- numero: `claim_type` fra dato_quantitativo, statistica, risorsa_finanziaria, senza `tipo_decisione`;
- evento: `claim_type` fra fatto_generico, atto_parlamentare, scadenza, senza `tipo_decisione`.

**Ordine:** SHA-256 di `qualita-senato-1|<seduta_id>|<claim_id>`, crescente. Si prende il PRIMO claim ammissibile.
Ogni claim scartato prima di quello scelto va annotato con un solo motivo (il primo che si applica):
1. `saluto_o_rito`: saluti, ringraziamenti, formule di conduzione della seduta;
2. `opinione_o_intenzione`: giudizio, auspicio, richiesta, proposta o intenzione, senza un fatto separabile;
3. `incomprensibile`: errori di trascrizione o di estrazione impediscono di capire che cosa si afferma;
4. `contesto_insufficiente`: anche leggendo il contesto non si identificano soggetto e fatto;
5. `non_della_casella`: non è del tipo della casella (evento = un fatto accaduto, con soggetto e azione
   identificabili; numero = una quantità attribuita a un fenomeno identificabile, non il numero di un atto o di un
   articolo; decisione = un esito deliberato da un organo parlamentare su un oggetto);
6. `non_verificabile`: fatto privato o personale che nessuna fonte pubblica potrebbe documentare.
Un errore di trascrizione che lascia comprensibile il fatto NON esclude: si annota.

**Spesa:** massimo 10 chiamate Tavily in tutto, fallite comprese. Si procede a giri nell'ordine delle caselle sopra:
una nuova chiamata per claim e per giro, finché il flusso non chiude il claim o il budget non finisce. I risultati
salvati si riusano come fa il flusso. LLM spenti. Esecuzioni su COPIE delle cartelle.

**Per ogni claim, prima della ricerca:** che cosa deve documentare una fonte utile.

**Giudizio sui documenti (valutazione della prova, non revisione umana):** `inaccessibile`, `fuori_tema`,
`ripete_la_dichiarazione`, `documenta_in_parte`, `documenta_tutto`.
