"""Candidature dopo la lettura dei documenti scaricati. Valutazione dell'agente, NON revisione umana e NON verdetto.

Una fonte è candidata solo se un brano preciso, copiato dal testo scaricato, documenta almeno una parte di un fatto del
claim. url: parte dell'indirizzo che identifica un solo documento fra i risultati di quel claim.
passaggio: una o più frasi copiate dal documento, separate da " […] ".
"""
NOMINA = "Chi parla nella registrazione non è identificato."
ALTRO_CLAIM = ""

CANDIDATURE = {
    # C02 — morte ed età
    "clm_cac8cf70e3e4789a433f": [
        ("tg24.sky.it/politica/2026/09/11/emma-bonino-morta",
         "L'attivista storica del partito Radicale e fondatrice di +Europa è morta a Roma all'età di 78 anni",
         "F01: Emma Bonino è morta a 78 anni (pagina dell'11 settembre 2026).",
         "«A cui tutto il Parlamento era legato» è un giudizio; la fine della frase è confusa nella trascrizione. La pagina "
         "non dice quando fu pronunciata la commemorazione registrata."),
        ("ansa.it/sito/notizie/politica/2026/09/11/addio-a-emma-bonino",
         "Emma Bonino è morta stamattina a Roma a 78 anni, dopo anni di lotta contro una lunga malattia.",
         "F01: morte ed età.",
         "La pagina reca la data 14 settembre 2026 ma scrive «stamattina» e ha l'11 settembre nell'indirizzo: il giorno va "
         "preso da altre fonti. Il giudizio sul legame del Parlamento resta aperto."),
        ("repubblica.it/politica/2026/09/11/diretta/emma_bonino",
         "Emma Bonino si è spenta oggi a Roma . […] La storica leader del movimento radicale, ora esponente di +Europa, aveva "
         "78 anni",
         "F01: morte ed età (diretta dell'11 settembre 2026).",
         "Il giudizio sul legame del Parlamento resta aperto."),
    ],
    # C04 — visita del Papa
    "clm_a99dda0839ea0ffb9a11": [
        ("ilpost.it/flashes/papa-francesco-incontro-emma-bonino",
         "Il 5 novembre del 2024, quasi due anni fa, papa Francesco andò a trovare a casa sua a Roma la storica leader "
         "radicale Emma Bonino",
         "F03: la visita a casa, con la data (5 novembre 2024), che il claim non dice.",
         "«Momento toccante e significativo», coerenza e linearità e il riconoscimento di amici e avversari sono giudizi. " + NOMINA),
        ("rainews.it/articoli/2025/04/porto-sempre-nel-cuore",
         "Il pontefice fa sosta a casa di Emma Bonino , l'esponente radicale leader del partito +Europa",
         "F03: la visita a casa.",
         "L'articolo (21 aprile 2025) è scritto per la morte del Papa; gli elogi del claim restano giudizi."),
        ("today.it/attualita/papa-francesco-morto-emma-bonino",
         "Era lo scorso novembre quando Papa Francesco le fece visita a casa, a sorpresa.",
         "F03: la visita a casa, nel novembre precedente all'articolo.",
         "Gli elogi del claim restano giudizi."),
    ],
    # C07 — biografia di Raffaele Costa
    "clm_c61e22f68697203c4c1c": [
        ("targatocn.it/2026/09/11/amp/argomenti/politica/articolo/addio-a-raffaele-costa",
         "vicesegretario del partito tra il 1985 e il 1986 e poi Segretario dalla primavera 1993 allo scioglimento del PLI "
         "nel febbraio 1994. […] fu deputato per trent’anni dal 1976 al 2001 dove ricoprì diversi ruoli come sottosegretario "
         "e come ministro. […] Nel 2001 Silvio Berlusconi gli chiese di diventare viceministro della Salute, ma Costa delcina",
         "F04: vicesegretario (1985-86) e segretario fino allo scioglimento. F05: deputato a lungo e sottosegretario. F07: "
         "la stessa pagina riporta la morte a 90 anni.",
         "DISCORDANZA su «viceministro»: la pagina dice che nel 2001 gli fu proposto e che declinò. Questo brano non "
         "nomina i governi Amato, Ciampi e Berlinguer. Dice deputato fino al 2001, Wikipedia in inglese fino al 2006."),
        ("arenula70.giustizia.it/page/it/morto_lex_ministro_raffaele_costa",
         "È morto all’età di 90 anni, compiuti solo tre giorni fa, l’ex ministro Raffaele Costa . […] l’ultimo segretario "
         "nazionale, fra il 1993 e il 1994, prima dello scioglimento. […] fu quattro volte ministro nei governi Amato (alle "
         "Politiche comunitarie e regionali e poi alla Sanità), Ciampi (Trasporti) e Berlusconi I (di nuovo alla Sanità). "
         "Ancora prima, nel governo Cossiga I che rimase in carica dal 5 agosto 1979 al 4 aprile 1980, Costa fu sottosegretario "
         "alla Giustizia",
         "F04: segretario fino allo scioglimento. F05: sottosegretario. F06: ministro con Amato e Ciampi. F07: morto a 90 "
         "anni (pagina dell'11 settembre 2026).",
         "Non documenta vicesegretario né viceministro. Come terzo governo nomina Berlusconi I: il «Berlinguer» della "
         "trascrizione non trova riscontro come capo di governo (possibile errore di trascrizione o di pronuncia, da ascoltare)."),
        ("alanews.it/2026/09/11/politica/morto-raffaele-costa",
         "tra il 1993 e il 1994, l’ultimo segretario nazionale , prima dello scioglimento del partito. […] Con Giuliano Amato "
         "fu ministro per il Coordinamento delle Politiche comunitarie e gli Affari regionali e successivamente ministro "
         "della Sanità. Nel governo guidato da Carlo Azeglio Ciampi ricoprì invece l’incarico di ministro dei Trasporti. "
         "Tornò poi alla guida della Sanità nel primo governo di Silvio Berlusconi",
         "F04: segretario fino allo scioglimento. F06: ministro con Amato e Ciampi. F07: il titolo della pagina riporta la "
         "morte a 90 anni.",
         "Non documenta vicesegretario, sottosegretario né viceministro."),
        ("en.wikipedia.org/wiki/Raffaele_Costa",
         "Raffaele Costa (8 September 1936 – 11 September 2026) was an Italian politician who was a deputy for decades and a "
         "minister and undersecretary in various governments. […] Previously, he had served as the parliamentary "
         "undersecretary of state in the Ministry of Grace and Justice in the first Francesco Cossiga government (1979–1980)",
         "F05: deputato per decenni, ministro e sottosegretario. F07: morto l'11 settembre 2026 a 90 anni (dalle date).",
         "Enciclopedia modificabile da chiunque. Questo brano non documenta vicesegretario né viceministro."),
        ("en.wikipedia.org/wiki/Ciampi_government",
         "Minister of Transport and Navigation Raffaele Costa 29 April 1993 – 11 May 1994 Italian Liberal Party",
         "F06, una parte: ministro nel governo Ciampi.",
         "Non copre gli altri fatti del claim. Enciclopedia modificabile da chiunque."),
    ],
    # C10 — governo Berlusconi
    "clm_fcd9abc1468a8734542b": [
        ("arenula70.giustizia.it/page/it/morto_lex_ministro_raffaele_costa",
         "fu quattro volte ministro nei governi Amato (alle Politiche comunitarie e regionali e poi alla Sanità), Ciampi "
         "(Trasporti) e Berlusconi I (di nuovo alla Sanità).",
         "F08: Raffaele Costa fu ministro della Sanità nel governo Berlusconi I.",
         "Il claim non nomina Costa: il collegamento viene dalla continuità del discorso. Condoglianze e richiesta di "
         "silenzio non sono fatti da verificare."),
    ],
    # C12 — Simone Veil e il bilancio
    "clm_f844b6c9c748200401a7": [
        ("europeanmemories.net/stories/10elections",
         "the first elected European Parliament rejected the Council’s draft budget for the 1980 financial year on 13 December "
         "1979",
         "SOLO IL CONTESTO, non il fatto affermato: il 13 dicembre 1979 il Parlamento europeo respinse il progetto di "
         "bilancio 1980.",
         "IL FATTO DEL CLAIM NON È DOCUMENTATO: il brano non nomina Simone Veil né la sua firma, non dice che la Comunità "
         "restò senza bilancio e non riporta la data del 30 maggio 1980. L'archivio del Parlamento europeo (letto, non candidato) riporta le parole di Veil, che "
         "scrive di aver dichiarato ADOTTATO un bilancio 1980, senza data nel brano: da chiarire se sia un atto successivo."),
    ],
    # C13 — ruoli di Simone Veil
    "clm_5ca9cd7482572e680af5": [
        ("historicalarchives.europarl.europa.eu/en/presidents/simone-veil",
         "1974-1979: French Minister of Health, Social Security and the Family 1979-1993: Member of the European Parliament "
         "(Liberal and Democratic Group, which became the Liberal, Democratic and Reform Group) 1979-1982: President of the "
         "European Parliament",
         "F10: ministra, parlamentare europea e presidente del Parlamento europeo, con gli anni.",
         "Grande europeista, senso delle istituzioni e dedizione sono giudizi. " + NOMINA),
        ("jwa.org/encyclopedia/article/veil-simone",
         "She left the ministry of health in 1979 to run in the first direct-suffrage European parliamentary elections and "
         "became the first woman president of the European Parliament (with a set term of three years: 1979-1982). She was "
         "elected to the parliament for further terms",
         "F10: ministra della Sanità, presidente del Parlamento europeo e parlamentare europea.",
         "Gli elogi restano giudizi."),
        ("european-union.europa.eu/principles-countries-history/history-eu/eu-pioneers/simone-veil",
         "first female President of the European Parliament […] In 1974 she joined the French government under President "
         "Giscard d’Estaing as Minister for Health.",
         "F10, in parte: ministra della Sanità e presidente del Parlamento europeo.",
         "Il brano non dice espressamente che fu parlamentare europea dopo la presidenza. Gli elogi restano giudizi."),
    ],
}

# Perché ogni claim resta aperto. Nessun claim ha una revisione umana.
MOTIVI = {
    "clm_d3723b9e8bf19a1b7bab": "Non verificabile: frammento (coda di un intervento) e impegno; non si sa chi parli né di chi si parli.",
    "clm_cac8cf70e3e4789a433f": "Morte a 78 anni documentata da 3 candidate; restano il giudizio sul Parlamento, la frase confusa e la lettura umana.",
    "clm_495eb0f7811dc2114e11": "Cercato 5 volte (limite del claim): nessuna fonte letta mostra Bonino nelle riunioni dei capigruppo del 1994. Chi dice «io ero vicepresidente» resta non identificato.",
    "clm_a99dda0839ea0ffb9a11": "Visita del Papa (5 novembre 2024) documentata da 3 candidate; il resto sono giudizi. Manca la lettura umana.",
    "clm_7967d8df1df3a667b207": "Non verificabile: condoglianze e richiesta di un minuto di raccoglimento, atto del discorso.",
    "clm_e39afff6c0e3ff644b85": "Non verificabile: frase di raccordo con un giudizio; la persona è nominata solo nella frase successiva.",
    "clm_c61e22f68697203c4c1c": "5 candidate. Aperti: «viceministro» (una fonte dice che rifiutò la nomina nel 2001), il terzo governo trascritto «Berlinguer» (le fonti dicono Berlusconi I) e la lettura umana.",
    "clm_72f545f3cfda065bbf70": "Non verificabile: giudizio e ricordo personale con «io stesso» e «molti di voi» non identificati.",
    "clm_483fc0f89aa9b84066e4": "Non verificabile: giudizio sulla coerenza liberale.",
    "clm_fcd9abc1468a8734542b": "Governo Berlusconi I documentato da 1 candidata; il soggetto (Costa) viene dal discorso precedente. Manca la lettura umana.",
    "clm_f1aae10b3f974cc69236": "Non verificabile: giudizio di valore con superlativo.",
    "clm_f844b6c9c748200401a7": "LA FONTE DOCUMENTA SOLTANTO IL CONTESTO (il 13 dicembre 1979 il Parlamento respinse il bilancio 1980). NON documentati: la firma di Veil, la Comunità senza bilancio, il 30 maggio 1980 (trascrizione dubbia). L'archivio del Parlamento va confrontato.",
    "clm_5ca9cd7482572e680af5": "I tre ruoli di Veil sono documentati da 3 candidate; l'elogio resta un giudizio. Manca la lettura umana.",
    "clm_f149dade935f05d8fc85": "Non verificabile: opinione su come usare la memoria.",
    "clm_95c897d1052f62f9cb08": "Non verificabile: frammento senza un predicato controllabile.",
    "clm_23fdfcd5155b6f066fee": "Non verificabile: opinione sul rapporto fra giustizia e democrazia; il soggetto è nel frammento precedente.",
}
