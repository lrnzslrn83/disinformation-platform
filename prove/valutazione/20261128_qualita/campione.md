# Campione (estratto secondo criterio.md; scritto prima di generare query e di cercare)

Interpretazione applicata a tutte le caselle: l'ammissibilità si giudica sulla frase che il flusso cerca
(`frase_nucleo` quando c'è, altrimenti la citazione), letta nel contesto.

| N | Casella | claim_id | Fonte | Candidati letti / scartati |
|---|---|---|---|---|
| 1 | PDF-evento | clm_cfa7da3aa92e497f00d3 | 475, PDF p. 25 (Trevisi) | 13 / 12 |
| 2 | SRT-evento | clm_8021d25efd7884c3c14d | SRT 20261127, 00:34:00 | 5 / 4 |
| 3 | PDF-numero | clm_810eb39c3c1e0f4cfd7e | 475, PDF p. 30 (Garavaglia) | 4 / 3 |
| 4 | SRT-numero | clm_cf31d6d8d99eb807c532 | SRT 20261127, 00:01:18 | 2 / 1 |
| 5 | PDF-decisione | clm_f1318727213f1e89e2ed | 475, PDF p. 39 | 1 / 0 |

## Scarti (posizione nell'ordine dichiarato: motivo)
- PDF-evento: 1,2,3,4,6,8,9,10,11,12 opinione_o_intenzione; 5 non_della_casella (è una quantità, «60.000 morti ogni
  anno», classificata dall'estrattore come fatto_generico); 7 non_della_casella (contenuto di un testo di legge).
- SRT-evento: 1,4 opinione_o_intenzione; 2,3 non_della_casella (contenuto di articoli della Costituzione).
- PDF-numero: 1 opinione_o_intenzione («Euro 5» ha fatto classificare la frase come dato quantitativo);
  2 non_della_casella (esempio ipotetico); 3 non_della_casella (nessuna quantità).
- SRT-numero: 1 opinione_o_intenzione.

Errori di trascrizione visti leggendo i candidati SRT: due frasi fuse in un claim (evento 1); «alla bandiera»,
«quali dimissioni» (evento 2); nei claim scelti, vedi sotto.

## Che cosa deve documentare una fonte utile

1. **Bollo auto.** Fatto separabile: questo Governo ha eliminato il bollo (dal contesto: auto fino a 80 kW, DL del
   DDL S.2085) ed è il primo nella storia della Repubblica ad averlo fatto. Servono: il testo o un atto che disponga
   l'eliminazione, con perimetro e durata (conferma solo in parte); e una ricostruzione dei precedenti che sostenga o
   smentisca «il primo». «Utile» è un giudizio, non si verifica.
2. **Dubček.** Nel contesto: il tentativo di Dubček di un «socialismo dal volto umano» in Cecoslovacchia (1968) provocò
   una sanguinosa restaurazione del dominio sovietico. Serve una fonte storica che documenti l'intervento del Patto di
   Varsavia, il ritorno al controllo sovietico, il legame con le riforme di Dubček e le vittime («sanguinosa»).
   Trascrizione salvata: «Dukecek», «Acecoslovacchia», «domino soggetico»; il secondo modello dà «Diupcek»,
   «Czechoslovacchia», «domino sovietico». La frase inizia con «E men che meno», che dipende dalla negazione
   precedente, resa male nell'SRT.
3. **AVS.** Soggetto solo nel contesto: la «bolletta sociale» di Alleanza Verdi e Sinistra. Servono un documento di
   AVS (o una fonte che ne riporti i conti) con 8,2 miliardi, 1 miliardo per il piano sociale per il clima e il totale
   di circa 15 miliardi, spiegando le componenti: 8,2 + 1 non fa 15. Il discorso di Garavaglia riportato non prova.
4. **Esodo dalle campagne.** Nel contesto: Italia, dagli anni Cinquanta ai Sessanta. Servono dati (Istat, Banca
   d'Italia, studi storici) sul numero di persone che lasciarono campagne o agricoltura e sul calo degli occupati
   agricoli. «Scompare un intero ceto» è un'iperbole: documentabile solo come forte ridimensionamento.
   Trascrizione: «fuggono la delle campagne» (per «dalle campagne»); soggetto e numero corretti.
5. **Voto.** Serve l'atto del Senato (resoconto o votazione, 475ª seduta, 11 novembre 2026, DDL S.2045) che registri
   la non approvazione degli emendamenti identici 2.9 e 2.10. Il resoconto della stessa seduta prova la decisione, ma
   non è un riscontro indipendente.
