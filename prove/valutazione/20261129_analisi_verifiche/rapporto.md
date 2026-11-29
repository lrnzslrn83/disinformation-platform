# Analisi delle verifiche: webtv_20261129_0905 (`sen_1ea8cbc2b127b259130f`)

Valutazione dell'agente, non revisione umana. **Nessun verdetto:** una fonte candidata è da leggere. LLM della pipeline spenti. La registrazione (29/11/2026) è un palinsesto di repertorio: la sua data non è quella dei discorsi né dei fatti. L'identità di chi parla resta aperta per tutti i claim.

- Chiamate Tavily basic: **23** su 80, tutte riuscite; massimo 5 per claim.
- Categorie: Con fonte candidata 6; Cercato senza fonte utile 1; Non verificabile dal contesto 9; In sospeso (errore o limite) 0; Non ancora esaminato 0 (totale 16).
- Righe candidate: **16** su 6 claim. Il selettore automatico v9 ne aveva accettate **1** (su 1 claim); le altre sono state tenute dopo la lettura, con il brano copiato dal testo scaricato.
- **Flusso normale:** candidature del selettore su risultati oltre il limite di 3 documenti per ricerca, aperti a mano dai risultati salvati: 1. Candidature automatiche nel flusso normale: **0**.
- Per claim distinti: 1 con almeno una candidatura automatica, 5 con candidature emerse solo dalla lettura dell'agente.

## I 16 claim

### C01 · 00:00 · `clm_d3723b9e8bf19a1b7bab`
> che gli ha servito con dedicione con rigore va il nostro impegno a costodire con lo stesso senso di responsabilità le istituzioni della repubblica e i valori sul quale se si fonda.

- **Lettura nel contesto:** Frammento: coda di un intervento iniziato prima della registrazione. Non si sa chi «ha servito» né chi parli; il resto è un impegno («va il nostro impegno a custodire…»), non un fatto.
- **Categoria:** Non verificabile dal contesto · ricerche: 0 · candidate: 0
- **Perché resta aperto:** Non verificabile: frammento (coda di un intervento) e impegno; non si sa chi parli né di chi si parli.

### C02 · 00:30 · `clm_cac8cf70e3e4789a433f`
> Avete già purtroppo la notizia, triste, che a l'età di 78 anni si espenta e mabonino a cui tutto il Parlamento era legato e lei verrà altro il Parlamento la percorso in tutte le direzioni e la strada.

- **Lettura nel contesto:** Annuncia la morte di una persona e la sua età. Il nome è storpiato nell'SRT («mabonino»); è chiaro da «Emma Bonino» nello stesso discorso. «Tutto il Parlamento era legato» è un giudizio; la fine della frase è confusa.
- **Categoria:** Con fonte candidata · ricerche: 3 · candidate: 3
- **Perché resta aperto:** Morte a 78 anni documentata da 3 candidate; restano il giudizio sul Parlamento, la frase confusa e la lettura umana.
- **Fatti cercati:** F01 Emma Bonino è morta all'età di 78 anni.
- **Query:** «Emma Bonino è morta all'età di 78 anni» · «morta Emma Bonino a 78 anni storica leader radicale» · «Addio a Emma Bonino, aveva 78 anni: è morta l'ex ministra degli Esteri 11 settembre 2026»

**Candidata 1:** <https://tg24.sky.it/politica/2026/09/11/emma-bonino-morta-reazioni>
- Brano: «L'attivista storica del partito Radicale e fondatrice di +Europa è morta a Roma all'età di 78 anni»
- Documentato: F01: Emma Bonino è morta a 78 anni (pagina dell'11 settembre 2026).
- Ancora aperto: «A cui tutto il Parlamento era legato» è un giudizio; la fine della frase è confusa nella trascrizione. La pagina non dice quando fu pronunciata la commemorazione registrata.
- Candidata dalla lettura dell'agente, non è una revisione umana né un verdetto. Selettore v9: scartato (stessa cifra, ma l'argomento non è riconoscibile: nel brano 2 di 13 parole della frase principale (ne servono 5)).

**Candidata 2:** <https://www.ansa.it/sito/notizie/politica/2026/09/11/addio-a-emma-bonino-una-vita-in-prima-linea-per-i-diritti_759e1d37-70c0-4a4e-836e-dc86007ae0b8.html>
- Brano: «Emma Bonino è morta stamattina a Roma a 78 anni, dopo anni di lotta contro una lunga malattia.»
- Documentato: F01: morte ed età.
- Ancora aperto: La pagina reca la data 14 settembre 2026 ma scrive «stamattina» e ha l'11 settembre nell'indirizzo: il giorno va preso da altre fonti. Il giudizio sul legame del Parlamento resta aperto.
- Candidata dalla lettura dell'agente, non è una revisione umana né un verdetto. Selettore v9: scartato (stessa cifra, ma l'argomento non è riconoscibile: nel brano 0 di 13 parole della frase principale (ne servono 5)).

**Candidata 3:** <https://www.repubblica.it/politica/2026/09/11/diretta/emma_bonino_morta_oggi_radicali_europa-425578424>
- Brano: «Emma Bonino si è spenta oggi a Roma . […] La storica leader del movimento radicale, ora esponente di +Europa, aveva 78 anni»
- Documentato: F01: morte ed età (diretta dell'11 settembre 2026).
- Ancora aperto: Il giudizio sul legame del Parlamento resta aperto.
- Candidata dalla lettura dell'agente, non è una revisione umana né un verdetto. Selettore v9: scartato (parla d'altro: nel brano 4 di 13 parole della frase principale (ne servono 5)).

### C03 · 01:13 · `clm_495eb0f7811dc2114e11`
> Io ero Vice Presidente della Camera nel 1994 e alle reunioni di capi gruppolei partecipava e già aveva la autorevolezza

- **Lettura nel contesto:** Contiene un ricordo in prima persona. «Io ero Vice Presidente della Camera nel 1994» non è verificabile: il contesto non stabilisce chi sia «io». «Lei», la persona commemorata, è chiara: si può cercare la sua partecipazione alle riunioni dei capigruppo nel 1994. «Aveva l'autorevolezza» è un giudizio.
- **Categoria:** Cercato senza fonte utile · ricerche: 5 · candidate: 0
- **Perché resta aperto:** Cercato 5 volte (limite del claim): nessuna fonte letta mostra Bonino nelle riunioni dei capigruppo del 1994. Chi dice «io ero vicepresidente» resta non identificato.
- **Fatti cercati:** F02 Nel 1994 Emma Bonino partecipava alle riunioni dei capigruppo della Camera.
- **Query:** «Emma Bonino 1994 Camera dei deputati conferenza dei capigruppo gruppo Forza Italia Riformatori» · «1994 XII legislatura Emma Bonino presidente di gruppo parlamentare Camera Conferenza dei presidenti di gruppo» · «Emma Bonino 1994 deputata Forza Italia riformatori riunione dei capigruppo Montecitorio» · «Camera dei deputati XII legislatura 1994 resoconto stenografico Bonino riformatori Conferenza dei presidenti di gruppo calendario» · «Bonino 1994 capogruppo alla Camera gruppo riformatori Forza Italia aprile 1994 storia dei Radicali nella XII legislatura»

### C04 · 01:21 · `clm_a99dda0839ea0ffb9a11`
> la capacità di imprimere alla sua azione politica una coerenza e una linearità che l'anno contraddistinta per tutta la vita, le sue battaglie, le conoscete, e la battaglie sempre sentite profondamente e che hanno portato al riconoscimento degli amici, naturalmente mangia degli avversari, pensate che papa Francesco andò a trovarla a casa, è fu un momento toccante e significato.

- **Lettura nel contesto:** In gran parte elogio (coerenza, linearità, riconoscimento di amici e avversari: giudizi). Contiene un fatto: la visita del Papa a casa sua («la» = Emma Bonino).
- **Categoria:** Con fonte candidata · ricerche: 1 · candidate: 3
- **Perché resta aperto:** Visita del Papa (5 novembre 2024) documentata da 3 candidate; il resto sono giudizi. Manca la lettura umana.
- **Fatti cercati:** F03 Papa Francesco andò a trovare Emma Bonino a casa.
- **Query:** «Papa Francesco visita Emma Bonino a casa»

**Candidata 1:** <https://www.ilpost.it/flashes/papa-francesco-incontro-emma-bonino>
- Brano: «Il 5 novembre del 2024, quasi due anni fa, papa Francesco andò a trovare a casa sua a Roma la storica leader radicale Emma Bonino»
- Documentato: F03: la visita a casa, con la data (5 novembre 2024), che il claim non dice.
- Ancora aperto: «Momento toccante e significativo», coerenza e linearità e il riconoscimento di amici e avversari sono giudizi. Chi parla nella registrazione non è identificato.
- Candidata dalla lettura dell'agente, non è una revisione umana né un verdetto. Selettore v9: scartato (parla d'altro: nel brano 4 di 26 parole della frase principale (ne servono 5)).

**Candidata 2:** <https://www.rainews.it/articoli/2025/04/porto-sempre-nel-cuore-il-nostro-incontro-emma-bonino-ricorda-la-visita-a-sorpresa-di-bergoglio-56490c6d-2d75-48f4-a056-57f31d8200dd.html>
- Brano: «Il pontefice fa sosta a casa di Emma Bonino , l'esponente radicale leader del partito +Europa»
- Documentato: F03: la visita a casa.
- Ancora aperto: L'articolo (21 aprile 2025) è scritto per la morte del Papa; gli elogi del claim restano giudizi.
- Candidata dalla lettura dell'agente, non è una revisione umana né un verdetto. Selettore v9: scartato (parla d'altro: nel brano 4 di 26 parole della frase principale (ne servono 5)).

**Candidata 3:** <https://www.today.it/attualita/papa-francesco-morto-emma-bonino.html>
- Brano: «Era lo scorso novembre quando Papa Francesco le fece visita a casa, a sorpresa.»
- Documentato: F03: la visita a casa, nel novembre precedente all'articolo.
- Ancora aperto: Gli elogi del claim restano giudizi.
- Candidata dalla lettura dell'agente, non è una revisione umana né un verdetto. Selettore v9: scartato (parole in comune sparse, nessuna parte del claim è coperta: nel brano 5 di 26 parole della frase principale (ne servono 5)).

### C05 · 02:00 · `clm_7967d8df1df3a667b207`
> La ricordiamo oggi, ricordando appunto le sue battaglie e la sua personalità, e rivolgiamo ai suoi familiari e ai suoi cari alla sua comunità politica le più sinciere condoglianze e nel fare questo e chiediamo all'Aula un minuto qualche attimo se volete di raccoglimento in sua memoria.

- **Lettura nel contesto:** Atto del discorso: condoglianze e richiesta di un minuto di raccoglimento. Non afferma un fatto sul mondo: documenta se stesso nella registrazione.
- **Categoria:** Non verificabile dal contesto · ricerche: 0 · candidate: 0
- **Perché resta aperto:** Non verificabile: condoglianze e richiesta di un minuto di raccoglimento, atto del discorso.

### C06 · 03:38 · `clm_e39afff6c0e3ff644b85`
> Purtroppo i lutti spesso non mengono da soli e oggi ne ricordiamo purtroppo un'altro.

- **Lettura nel contesto:** Frase di raccordo («i lutti spesso non vengono da soli… un altro»): giudizio e annuncio. Il nome della persona è nella frase successiva, che è un altro claim.
- **Categoria:** Non verificabile dal contesto · ricerche: 0 · candidate: 0
- **Perché resta aperto:** Non verificabile: frase di raccordo con un giudizio; la persona è nominata solo nella frase successiva.

### C07 · 03:49 · `clm_c61e22f68697203c4c1c`
> E' ancora di un altro grande protagonista della vita politica italiana parlo di Raffaele, La faele costa liberale è stato Prima vice-secretario, e poi fino al suo scioglimento secretario del Partito Liberale Italiano parlamentare di lunga data, ma anche vice-ministero sotto secretari, e poi ministro nei governi amato Ciampi Berlinguer si espendo alle dati novantani.

- **Lettura nel contesto:** Biografia di Raffaele Costa («La faele costa liberale» nell'SRT). Il terzo governo è dubbio: entrambe le trascrizioni sentono «Berlinguer», non lo correggo. «Si espendo alle dati novantani» = si è spento all'età di 90 anni (lettura confermata da Whisper small).
- **Categoria:** Con fonte candidata · ricerche: 5 · candidate: 5
- **Perché resta aperto:** 5 candidate. Aperti: «viceministro» (una fonte dice che rifiutò la nomina nel 2001), il terzo governo trascritto «Berlinguer» (le fonti dicono Berlusconi I) e la lettura umana.
- **Fatti cercati:** F04 Raffaele Costa fu vicesegretario e poi segretario del Partito Liberale Italiano fino al suo scioglimento. F05 Raffaele Costa fu parlamentare a lungo, e sottosegretario e viceministro. F06 Raffaele Costa fu ministro nei governi Amato e Ciampi. F07 Raffaele Costa è morto all'età di 90 anni.
- **Query:** «Raffaele Costa vicesegretario segretario del Partito Liberale Italiano fino allo scioglimento» · «Raffaele Costa deputato sottosegretario viceministro biografia parlamentare» · «Raffaele Costa ministro governo Amato governo Ciampi» · «È morto Raffaele Costa a 90 anni, ex segretario del Partito Liberale» · «Raffaele Costa vicesegretario del Partito Liberale Italiano biografia politico di Mondovì»

**Candidata 1:** <https://www.targatocn.it/2026/09/11/amp/argomenti/politica/articolo/addio-a-raffaele-costa-politico-liberale-e-primo-europarlamentare-della-granda.html>
- Brano: «vicesegretario del partito tra il 1985 e il 1986 e poi Segretario dalla primavera 1993 allo scioglimento del PLI nel febbraio 1994. […] fu deputato per trent’anni dal 1976 al 2001 dove ricoprì diversi ruoli come sottosegretario e come ministro. […] Nel 2001 Silvio Berlusconi gli chiese di diventare viceministro della Salute, ma Costa delcina»
- Documentato: F04: vicesegretario (1985-86) e segretario fino allo scioglimento. F05: deputato a lungo e sottosegretario. F07: la stessa pagina riporta la morte a 90 anni.
- Ancora aperto: DISCORDANZA su «viceministro»: la pagina dice che nel 2001 gli fu proposto e che declinò. Questo brano non nomina i governi Amato, Ciampi e Berlinguer. Dice deputato fino al 2001, Wikipedia in inglese fino al 2006.
- Candidata dalla lettura dell'agente, non è una revisione umana né un verdetto. Selettore v9: accettato.

**Candidata 2:** <https://arenula70.giustizia.it/page/it/morto_lex_ministro_raffaele_costa_fu_sottosegretario_alla_giustizia?contentId=ART17583>
- Brano: «È morto all’età di 90 anni, compiuti solo tre giorni fa, l’ex ministro Raffaele Costa . […] l’ultimo segretario nazionale, fra il 1993 e il 1994, prima dello scioglimento. […] fu quattro volte ministro nei governi Amato (alle Politiche comunitarie e regionali e poi alla Sanità), Ciampi (Trasporti) e Berlusconi I (di nuovo alla Sanità). Ancora prima, nel governo Cossiga I che rimase in carica dal 5 agosto 1979 al 4 aprile 1980, Costa fu sottosegretario alla Giustizia»
- Documentato: F04: segretario fino allo scioglimento. F05: sottosegretario. F06: ministro con Amato e Ciampi. F07: morto a 90 anni (pagina dell'11 settembre 2026).
- Ancora aperto: Non documenta vicesegretario né viceministro. Come terzo governo nomina Berlusconi I: il «Berlinguer» della trascrizione non trova riscontro come capo di governo (possibile errore di trascrizione o di pronuncia, da ascoltare).
- Candidata dalla lettura dell'agente, non è una revisione umana né un verdetto. Selettore v9: scartato (parole in comune sparse, nessuna parte del claim è coperta: nel brano 9 di 25 parole della frase principale (ne servono 5)).

**Candidata 3:** <https://www.alanews.it/2026/09/11/politica/morto-raffaele-costa-lex-ministro-aveva-90-anni-fu-lultimo-segretario-del-partito-liberale>
- Brano: «tra il 1993 e il 1994, l’ultimo segretario nazionale , prima dello scioglimento del partito. […] Con Giuliano Amato fu ministro per il Coordinamento delle Politiche comunitarie e gli Affari regionali e successivamente ministro della Sanità. Nel governo guidato da Carlo Azeglio Ciampi ricoprì invece l’incarico di ministro dei Trasporti. Tornò poi alla guida della Sanità nel primo governo di Silvio Berlusconi»
- Documentato: F04: segretario fino allo scioglimento. F06: ministro con Amato e Ciampi. F07: il titolo della pagina riporta la morte a 90 anni.
- Ancora aperto: Non documenta vicesegretario, sottosegretario né viceministro.
- Candidata dalla lettura dell'agente, non è una revisione umana né un verdetto. Selettore v9: scartato (parole in comune sparse, nessuna parte del claim è coperta: nel brano 5 di 25 parole della frase principale (ne servono 5)).

**Candidata 4:** <https://en.wikipedia.org/wiki/Raffaele_Costa>
- Brano: «Raffaele Costa (8 September 1936 – 11 September 2026) was an Italian politician who was a deputy for decades and a minister and undersecretary in various governments. […] Previously, he had served as the parliamentary undersecretary of state in the Ministry of Grace and Justice in the first Francesco Cossiga government (1979–1980)»
- Documentato: F05: deputato per decenni, ministro e sottosegretario. F07: morto l'11 settembre 2026 a 90 anni (dalle date).
- Ancora aperto: Enciclopedia modificabile da chiunque. Questo brano non documenta vicesegretario né viceministro.
- Candidata dalla lettura dell'agente, non è una revisione umana né un verdetto. Selettore v9: scartato (parla d'altro: nel brano 4 di 25 parole della frase principale (ne servono 5)).

**Candidata 5:** <https://en.wikipedia.org/wiki/Ciampi_government>
- Brano: «Minister of Transport and Navigation Raffaele Costa 29 April 1993 – 11 May 1994 Italian Liberal Party»
- Documentato: F06, una parte: ministro nel governo Ciampi.
- Ancora aperto: Non copre gli altri fatti del claim. Enciclopedia modificabile da chiunque.
- Candidata dalla lettura dell'agente, non è una revisione umana né un verdetto. Selettore v9: scartato (parla d'altro: nel brano 3 di 25 parole della frase principale (ne servono 5)).

### C08 · 04:20 · `clm_72f545f3cfda065bbf70`
> La sua stata una coerente azione politica, lunghissima, lunga tanti anni, molti di voi l'hanno conosciuto Presidente Casini, o stesso l'abbiamo avuto collega in Parlamento

- **Lettura nel contesto:** Giudizio («coerente azione politica») e ricordo personale: «molti di voi», «io stesso» non sono identificati e non è chiaro se «Presidente Casini» sia il destinatario o un soggetto di «l'hanno conosciuto».
- **Categoria:** Non verificabile dal contesto · ricerche: 0 · candidate: 0
- **Perché resta aperto:** Non verificabile: giudizio e ricordo personale con «io stesso» e «molti di voi» non identificati.

### C09 · 04:28 · `clm_483fc0f89aa9b84066e4`
> la sua linearità nel mantenere sempre alta la aspettativa di risultati liberali da parte del governo della vita politica italiana, non lo hanno mai abbandonato.

- **Lettura nel contesto:** Giudizio sulla linearità e sulle aspettative liberali; «lo» richiama la persona commemorata ma non afferma un fatto controllabile.
- **Categoria:** Non verificabile dal contesto · ricerche: 0 · candidate: 0
- **Perché resta aperto:** Non verificabile: giudizio sulla coerenza liberale.

### C10 · 05:00 · `clm_fcd9abc1468a8734542b`
> Stato anche nel Governo Berlusconi, non dimenticamolo, vanno le nostre le mie e le vostre contoglianze e anche, in questo caso, vi prego di osservare qualche attimo di silenzio.

- **Lettura nel contesto:** Frammento che però contiene un fatto: «[È] stato anche nel Governo Berlusconi», riferito a Raffaele Costa per continuità del discorso (il nome è circa un minuto prima). Il resto è condoglianze e richiesta di silenzio.
- **Categoria:** Con fonte candidata · ricerche: 1 · candidate: 1
- **Perché resta aperto:** Governo Berlusconi I documentato da 1 candidata; il soggetto (Costa) viene dal discorso precedente. Manca la lettura umana.
- **Fatti cercati:** F08 Raffaele Costa fece parte di un governo Berlusconi.
- **Query:** «Raffaele Costa ministro nel governo Berlusconi»

**Candidata 1:** <https://arenula70.giustizia.it/page/it/morto_lex_ministro_raffaele_costa_fu_sottosegretario_alla_giustizia?contentId=ART17583>
- Brano: «fu quattro volte ministro nei governi Amato (alle Politiche comunitarie e regionali e poi alla Sanità), Ciampi (Trasporti) e Berlusconi I (di nuovo alla Sanità).»
- Documentato: F08: Raffaele Costa fu ministro della Sanità nel governo Berlusconi I.
- Ancora aperto: Il claim non nomina Costa: il collegamento viene dalla continuità del discorso. Condoglianze e richiesta di silenzio non sono fatti da verificare.
- Candidata dalla lettura dell'agente, non è una revisione umana né un verdetto. Selettore v9: scartato (parla d'altro: nel brano 2 di 11 parole della frase principale (ne servono 4)).

### C11 · 05:36 · `clm_f1aae10b3f974cc69236`
> Il progetto europeo è il più grande progetto dei nostri tempi che si è realizzato.

- **Lettura nel contesto:** Giudizio di valore con superlativo («il più grande progetto dei nostri tempi»). Chi parla non è identificato e il brano è un inserto diverso dalle commemorazioni.
- **Categoria:** Non verificabile dal contesto · ricerche: 0 · candidate: 0
- **Perché resta aperto:** Non verificabile: giudizio di valore con superlativo.

### C12 · 06:09 · `clm_f844b6c9c748200401a7`
> Simon Veil, firma a metà dicembre la decisione che lascia la comunità senza un inacertabile bilancio fino al 30 maggio 1980.

- **Lettura nel contesto:** Fatto storico su Simone Veil («Simon Veil» nell'SRT). «Inacertabile bilancio» è storpiato: non è chiaro se dica che la Comunità resta senza bilancio. L'anno della firma non è detto (la frase cita il 1980).
- **Categoria:** Con fonte candidata · ricerche: 5 · candidate: 1
- **Perché resta aperto:** LA FONTE DOCUMENTA SOLTANTO IL CONTESTO (il 13 dicembre 1979 il Parlamento respinse il bilancio 1980). NON documentati: la firma di Veil, la Comunità senza bilancio, il 30 maggio 1980 (trascrizione dubbia). L'archivio del Parlamento va confrontato.
- **Fatti cercati:** F09 A metà dicembre Simone Veil firmò la decisione che lasciò la Comunità europea senza bilancio fino al 1980 (il claim dice «fino al 30 maggio 1980»).
- **Query:** «Simone Veil dicembre 1979 Parlamento europeo respinge il bilancio 1980 firma della presidente» · «European Parliament rejects 1980 Community budget December 1979 President Simone Veil declares» · «Parlamento europeo dicembre 1979 respinge bilancio comunitario 1980, dodicesimi provvisori fino all'estate 1980» · «13 décembre 1979 le Parlement européen rejette le budget 1980 Simone Veil signe, Communauté sans budget douzièmes provisoires» · «history EU budget: in December 1979 European Parliament rejected the 1980 draft budget for the first time, adopted only in July 1980»

**Candidata 1:** <https://europeanmemories.net/stories/10elections>
- Brano: «the first elected European Parliament rejected the Council’s draft budget for the 1980 financial year on 13 December 1979»
- Documentato: SOLO IL CONTESTO, non il fatto affermato: il 13 dicembre 1979 il Parlamento europeo respinse il progetto di bilancio 1980.
- Ancora aperto: IL FATTO DEL CLAIM NON È DOCUMENTATO: il brano non nomina Simone Veil né la sua firma, non dice che la Comunità restò senza bilancio e non riporta la data del 30 maggio 1980. L'archivio del Parlamento europeo (letto, non candidato) riporta le parole di Veil, che scrive di aver dichiarato ADOTTATO un bilancio 1980, senza data nel brano: da chiarire se sia un atto successivo.
- Candidata dalla lettura dell'agente, non è una revisione umana né un verdetto. Selettore v9: scartato (parla d'altro: nel brano 2 di 9 parole della frase principale (ne servono 4)).

### C13 · 06:27 · `clm_5ca9cd7482572e680af5`
> è ricordarla come una grande europeista per il suo senso dell'estituzioni, la sua dedizione all'Europa, al suo modo di comportarsi nell'estituzioni da ministro, poi da Presidente, da parlamentare europeo.

- **Lettura nel contesto:** Elogio (grande europeista, senso delle istituzioni: giudizi) che presuppone tre ruoli di Simone Veil, «la» per la frase precedente.
- **Categoria:** Con fonte candidata · ricerche: 3 · candidate: 3
- **Perché resta aperto:** I tre ruoli di Veil sono documentati da 3 candidate; l'elogio resta un giudizio. Manca la lettura umana.
- **Fatti cercati:** F10 Simone Veil è stata ministro, presidente (del Parlamento europeo) e parlamentare europeo.
- **Query:** «Simone Veil biografia ministro della sanità presidente del Parlamento europeo eurodeputata» · «Simone Veil politica francese ministro della Sanità, prima presidente del Parlamento europeo eletto nel 1979» · «Simone Veil historical archives European Parliament presidents political posts held Minister of Health Member of the European Parliament»

**Candidata 1:** <https://historicalarchives.europarl.europa.eu/en/presidents/simone-veil>
- Brano: «1974-1979: French Minister of Health, Social Security and the Family 1979-1993: Member of the European Parliament (Liberal and Democratic Group, which became the Liberal, Democratic and Reform Group) 1979-1982: President of the European Parliament»
- Documentato: F10: ministra, parlamentare europea e presidente del Parlamento europeo, con gli anni.
- Ancora aperto: Grande europeista, senso delle istituzioni e dedizione sono giudizi. Chi parla nella registrazione non è identificato.
- Candidata dalla lettura dell'agente, non è una revisione umana né un verdetto. Selettore v9: scartato (parla d'altro: nel brano 1 di 10 parole della frase principale (ne servono 4)).

**Candidata 2:** <https://jwa.org/encyclopedia/article/veil-simone>
- Brano: «She left the ministry of health in 1979 to run in the first direct-suffrage European parliamentary elections and became the first woman president of the European Parliament (with a set term of three years: 1979-1982). She was elected to the parliament for further terms»
- Documentato: F10: ministra della Sanità, presidente del Parlamento europeo e parlamentare europea.
- Ancora aperto: Gli elogi restano giudizi.
- Candidata dalla lettura dell'agente, non è una revisione umana né un verdetto. Selettore v9: scartato (parla d'altro: nel brano 2 di 10 parole della frase principale (ne servono 4)).

**Candidata 3:** <https://european-union.europa.eu/principles-countries-history/history-eu/eu-pioneers/simone-veil_en>
- Brano: «first female President of the European Parliament […] In 1974 she joined the French government under President Giscard d’Estaing as Minister for Health.»
- Documentato: F10, in parte: ministra della Sanità e presidente del Parlamento europeo.
- Ancora aperto: Il brano non dice espressamente che fu parlamentare europea dopo la presidenza. Gli elogi restano giudizi.
- Candidata dalla lettura dell'agente, non è una revisione umana né un verdetto. Selettore v9: scartato (parla d'altro: nel brano 1 di 10 parole della frase principale (ne servono 4)).

### C14 · 06:48 · `clm_f149dade935f05d8fc85`
> Va bene non perdere la memoria, ma la memoria deve servire per organizzare il presente e il futuro.

- **Lettura nel contesto:** Opinione normativa sull'uso della memoria («deve servire»).
- **Categoria:** Non verificabile dal contesto · ricerche: 0 · candidate: 0
- **Perché resta aperto:** Non verificabile: opinione su come usare la memoria.

### C15 · 06:56 · `clm_95c897d1052f62f9cb08`
> è il rapporto in giustizia, buona giustizia.

- **Lettura nel contesto:** Frammento senza predicato verificabile («è il rapporto in giustizia, buona giustizia»), staccato dalla frase precedente dall'estrazione.
- **Categoria:** Non verificabile dal contesto · ricerche: 0 · candidate: 0
- **Perché resta aperto:** Non verificabile: frammento senza un predicato controllabile.

### C16 · 07:00 · `clm_23fdfcd5155b6f066fee`
> è il rapporto fondante di una democrazia liberale nel rapporto stato cittadino.

- **Lettura nel contesto:** Opinione sul rapporto fra giustizia e democrazia liberale; il soggetto della frase è nel frammento precedente.
- **Categoria:** Non verificabile dal contesto · ricerche: 0 · candidate: 0
- **Perché resta aperto:** Non verificabile: opinione sul rapporto fra giustizia e democrazia; il soggetto è nel frammento precedente.

