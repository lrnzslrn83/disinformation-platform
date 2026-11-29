"""Lettura dei 16 claim di webtv_20261129_0905 (sen_1ea8cbc2b127b259130f), fissata PRIMA delle ricerche.

Valutazione dell'agente, non revisione umana. Fonte della lettura: citazione e contesto nell'SRT pubblicato (Whisper
base); come ausilio, una seconda trascrizione Whisper small in controllo/analisi/ (SRT e claim non sono cambiati).
La data della registrazione (29/11/2026) non è la data dei fatti né quella dei discorsi: sono programmi di repertorio.
L'identità di chi parla non è stabilita dal contesto per nessun claim e resta aperta.

fatti: solo per i claim verificabili. Ogni fatto ha un codice, il testo da verificare e che cosa resta comunque aperto.
"""
NV, V = "non_verificabile", "verificabile"


def claim(code, claim_id, verifiable, reason, facts=()):
    return {"sigla": code, "claim_id": claim_id, "verificabilita": verifiable, "motivo": reason,
            "fatti": [{"codice": c, "fatto": f, "nota": n} for c, f, n in facts]}


CLAIMS = [
    claim("C01", "clm_d3723b9e8bf19a1b7bab", NV,
          "Frammento: coda di un intervento iniziato prima della registrazione. Non si sa chi «ha servito» né chi parli; "
          "il resto è un impegno («va il nostro impegno a custodire…»), non un fatto."),
    claim("C02", "clm_cac8cf70e3e4789a433f", V,
          "Annuncia la morte di una persona e la sua età. Il nome è storpiato nell'SRT («mabonino»); è chiaro da «Emma "
          "Bonino» nello stesso discorso. «Tutto il Parlamento era legato» è un giudizio; la fine della frase è confusa.",
          [("F01", "Emma Bonino è morta all'età di 78 anni.", "la data della morte non è nel claim")]),
    claim("C03", "clm_495eb0f7811dc2114e11", V,
          "Contiene un ricordo in prima persona. «Io ero Vice Presidente della Camera nel 1994» non è verificabile: "
          "il contesto non stabilisce chi sia «io». «Lei», la persona commemorata, è chiara: si può cercare la sua "
          "partecipazione alle riunioni dei capigruppo nel 1994. «Aveva l'autorevolezza» è un giudizio.",
          [("F02", "Nel 1994 Emma Bonino partecipava alle riunioni dei capigruppo della Camera.",
            "chi parla e il suo ruolo nel 1994 restano aperti")]),
    claim("C04", "clm_a99dda0839ea0ffb9a11", V,
          "In gran parte elogio (coerenza, linearità, riconoscimento di amici e avversari: giudizi). Contiene un fatto: "
          "la visita del Papa a casa sua («la» = Emma Bonino).",
          [("F03", "Papa Francesco andò a trovare Emma Bonino a casa.", "la data della visita non è nel claim; «momento "
            "toccante» è un giudizio")]),
    claim("C05", "clm_7967d8df1df3a667b207", NV,
          "Atto del discorso: condoglianze e richiesta di un minuto di raccoglimento. Non afferma un fatto sul mondo: "
          "documenta se stesso nella registrazione."),
    claim("C06", "clm_e39afff6c0e3ff644b85", NV,
          "Frase di raccordo («i lutti spesso non vengono da soli… un altro»): giudizio e annuncio. Il nome della "
          "persona è nella frase successiva, che è un altro claim."),
    claim("C07", "clm_c61e22f68697203c4c1c", V,
          "Biografia di Raffaele Costa («La faele costa liberale» nell'SRT). Il terzo governo è dubbio: entrambe le "
          "trascrizioni sentono «Berlinguer», non lo correggo. «Si espendo alle dati novantani» = si è spento all'età "
          "di 90 anni (lettura confermata da Whisper small).",
          [("F04", "Raffaele Costa fu vicesegretario e poi segretario del Partito Liberale Italiano fino al suo "
            "scioglimento.", ""),
           ("F05", "Raffaele Costa fu parlamentare a lungo, e sottosegretario e viceministro.", "«lunga data» è generico"),
           ("F06", "Raffaele Costa fu ministro nei governi Amato e Ciampi.", "il terzo nome pronunciato è incerto"),
           ("F07", "Raffaele Costa è morto all'età di 90 anni.", "la data della morte non è nel claim")]),
    claim("C08", "clm_72f545f3cfda065bbf70", NV,
          "Giudizio («coerente azione politica») e ricordo personale: «molti di voi», «io stesso» non sono identificati "
          "e non è chiaro se «Presidente Casini» sia il destinatario o un soggetto di «l'hanno conosciuto»."),
    claim("C09", "clm_483fc0f89aa9b84066e4", NV,
          "Giudizio sulla linearità e sulle aspettative liberali; «lo» richiama la persona commemorata ma non afferma "
          "un fatto controllabile."),
    claim("C10", "clm_fcd9abc1468a8734542b", V,
          "Frammento che però contiene un fatto: «[È] stato anche nel Governo Berlusconi», riferito a Raffaele Costa "
          "per continuità del discorso (il nome è circa un minuto prima). Il resto è condoglianze e richiesta di silenzio.",
          [("F08", "Raffaele Costa fece parte di un governo Berlusconi.", "quale dei governi Berlusconi e con quale "
            "incarico non è detto")]),
    claim("C11", "clm_f1aae10b3f974cc69236", NV,
          "Giudizio di valore con superlativo («il più grande progetto dei nostri tempi»). Chi parla non è identificato "
          "e il brano è un inserto diverso dalle commemorazioni."),
    claim("C12", "clm_f844b6c9c748200401a7", V,
          "Fatto storico su Simone Veil («Simon Veil» nell'SRT). «Inacertabile bilancio» è storpiato: non è chiaro se "
          "dica che la Comunità resta senza bilancio. L'anno della firma non è detto (la frase cita il 1980).",
          [("F09", "A metà dicembre Simone Veil firmò la decisione che lasciò la Comunità europea senza bilancio fino al "
            "1980 (il claim dice «fino al 30 maggio 1980»).", "anno della firma dedotto, non detto; la data del 30 maggio "
            "dipende dalla trascrizione")]),
    claim("C13", "clm_5ca9cd7482572e680af5", V,
          "Elogio (grande europeista, senso delle istituzioni: giudizi) che presuppone tre ruoli di Simone Veil, «la» "
          "per la frase precedente.",
          [("F10", "Simone Veil è stata ministro, presidente (del Parlamento europeo) e parlamentare europeo.",
            "il claim dice «presidente» senza dire di che cosa")]),
    claim("C14", "clm_f149dade935f05d8fc85", NV, "Opinione normativa sull'uso della memoria («deve servire»)."),
    claim("C15", "clm_95c897d1052f62f9cb08", NV,
          "Frammento senza predicato verificabile («è il rapporto in giustizia, buona giustizia»), staccato dalla frase "
          "precedente dall'estrazione."),
    claim("C16", "clm_23fdfcd5155b6f066fee", NV,
          "Opinione sul rapporto fra giustizia e democrazia liberale; il soggetto della frase è nel frammento precedente."),
]
