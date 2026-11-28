# Copertura delle affermazioni: v7 → v8 (28/11/2026)

Lavoro offline sui documenti già scaricati: nessuna chiamata di ricerca, LLM spenti. A2 e la cache sono ora **dati di
sviluppo**: questi risultati non misurano il comportamento su casi nuovi.

## Criterio ([workers/copertura.py](../../../workers/copertura.py))

Una parte è documentata solo se il brano la mostra; la frase che la giustifica finisce in `elementi_trovati`. In dubbio
resta aperta.

| Parte | Quando è documentata |
|---|---|
| Contenuto | parole in comune sufficienti, nomi propri presenti e, per le azioni di famiglie note, quell'azione non negata |
| Estremi | numero e data di atti, numeri di emendamenti, articoli e commi presenti **nel brano**; la parte con «su cui», «che»… li eredita |
| Riferimento («lo ha fatto») | una frase con la stessa azione, non solo promessa o negata, e almeno metà delle parole di ciò che «lo» richiama |
| Attribuzione | una frase fa del soggetto l'autore di quell'azione. Se il controllo non identifica il soggetto nel claim, non si può chiudere |

Cambia solo la copertura: brano, posizione, accettazione, categoria e relazione restano quelli della v7.

## A2

«Lo ha fatto con la legge 21 aprile 2023, n. 49, la cosiddetta legge dell'equo compenso, nella convinzione che…»,
dopo «…è stato questo Governo a mettere fine ai disastri causati dai decreti Bersani, con l'abolizione delle tariffe
professionali». Brani identici prima e dopo; tutti e tre restano «candidata, parziale». Esito completo:
[prima_dopo.txt](prima_dopo.txt).

| Parte | BibLus prima → dopo | Testo della legge prima → dopo | Circolare CNI prima → dopo |
|---|---|---|---|
| Legge che il claim nomina | coperta → **documentata** | coperta → **aperta** | coperta → **aperta** |
| 21 aprile | compresa nella riga coperta → **aperta** | idem → **aperta** | idem → **aperta** |
| «Lo ha fatto» (fine dei disastri…) | compresa nella riga coperta → **aperta** | idem → **aperta** | idem → **aperta** |
| È stato il Governo | non indicata → **aperta** | non indicata → **aperta** | non indicata → **aperta** |
| Convinzione e giudizio sul lavoro | aperti → aperti | aperti → aperti | aperti → aperti |

### Passaggi

**[BibLus](https://biblus.acca.it/come-si-calcola-equo-compenso).** Frase riportata dal sistema: «Equo compenso: cosa
prevede la legge 49/2023». Nello stesso brano: «…quanto previsto dalla legge n. 49/2023 recante “Disposizioni in
materia di equo compenso delle prestazioni professionali”». Identificano la legge; non contengono 21 aprile, né dicono
chi abbia fatto qualcosa.

**[Testo della legge](https://www.bosettiegatti.eu/info/norme/statali/2023_0049.htm).** Il brano parla delle
disposizioni deontologiche degli ordini e finisce con «…i criteri stabiliti dalle disposizioni della presente legge.
Art.». Non riporta n. 49 né 21 aprile (il numero è altrove nel documento) e non nomina chi abbia agito.

**[Circolare CNI](http://cni-online.it/Home/Details/17611).** «…l'intervenuta abrogazione (per effetto dell'art.12
della legge) della lettera a) del comma 1 dell'art.2 del decreto-legge 4 luglio 2006 n.223, che aveva abrogato le
tariffe obbligatorie, con un effetto di reviviscenza delle tariffe professionali». Il brano non riporta n. 49 e non
nomina il Governo. **Lettura dell'agente, diversa dal sistema:** il passaggio documenta un pezzo di ciò a cui «lo»
rimanda (l'effetto sulle tariffe). Il sistema lo lascia aperto: non riconosce la parafrasi, che non usa «mettere fine»
né nomina Bersani.

## Controlli sull'attribuzione

Claim e contesto reali di A2; **fonti costruite**. Corpo comune, scritto per superare la selezione; cambia solo la frase
sull'autore ([testi ed esiti](controlli_attribuzione.json)). I controlli sono eseguiti sull'intero selettore.

| Frase variabile (inizio) | Riferimento | Attribuzione |
|---|---|---|
| «Si è così messo fine…» | documentato | aperta: «il brano non dice chi l'abbia fatto» |
| «**È stato il Governo Meloni a mettere fine**…» | documentato | **documentata**, con quella frase; aperta l'identità («questo Governo») |
| «È stato il Parlamento a mettere fine…» | documentato | aperta: «attribuisce l'azione a Parlamento» |
| «Si è così messo fine… Il Governo ha commentato in conferenza stampa.» | documentato | aperta: il soggetto è solo nominato |
| «Il Governo ha promesso di mettere fine…» | aperto | aperta |

**Le stesse frasi senza corpo comune sono scartate dalla selezione**, anche quella con l'attribuzione esplicita («4 di
15 parole, ne servono 5»): la selezione conta le parole della frase principale e non quelle della frase a cui «lo»
rimanda. La copertura riconosce l'attribuzione solo in fonti che la selezione fa passare.

Su un documento reale, già noto, l'attribuzione risulta documentata: nell'articolo di Domani sul bollo, «Il suo governo
ha abolito il bollo auto…». L'identità del Governo resta da verificare.

I test in [tests/test_copertura.py](../../../tests/test_copertura.py) usano anche altri soggetti, attivo e passivo.

## Effetto sugli altri abbinamenti salvati

[Invarianza](invarianza.md): 19, 15 e 454 abbinamenti, **0 differenze** in accettazione, categoria, brano, posizione e
relazione. Sugli 80 candidati da affermazioni di 15 + 454:

- 23 hanno almeno una parte prima «coperta» e ora aperta ([elenco](parti_riaperte.json)): 22 perché il brano non
  riporta il numero di emendamento, articolo o comma citato, 1 perché non nomina «Bisenzio» (dice solo «Campi»: caso
  discutibile, risolto per prudenza).
- Altri 6 hanno in più solo l'attribuzione aperta.
- Nella sola cache (78 candidati): 11 passano da «completa» a «parziale»; 25 non hanno alcuna parte documentata;
  nessuna attribuzione risulta documentata.

Le riaperture per numero scoprono un problema di **selezione** rimasto: fra i candidati ci sono brani che parlano di un
altro emendamento (per esempio l'1.1 per un claim sull'1.4). Restano candidati, ora senza parti documentate. Ho
controllato nei brani le riaperture per numero emerse prima dell'estensione agli elenchi: il numero cercato mancava.

## Errori trovati dai controlli e corretti, con un test

Participi in -uso/-iso non riconosciuti; «esprime» preso per un'azione diversa da «ha espresso»; una promessa che
documentava l'effetto; lo stesso verbo su un altro fatto («messo fine alle polemiche…») che chiudeva riferimento e
attribuzione. Il lato «documentato» dipende da forme verbali e parole in comune e va riletto in revisione.

## Limiti

- Non riconosce parafrasi, soggetti come «la 5a Commissione» o «il sindaco», né molte forme verbali: lascia aperto.
- Il contenuto resta un confronto di parole: per i verbi fuori dalle famiglie note non distingue azioni diverse.
- Può aggiungere righe di attribuzione superflue quando «ha …» non indica un autore in senso proprio.
- Decisioni parlamentari, eventi di un atto ed elenchi mantengono la copertura precedente.

## Verifiche

211 test superati. Riesame offline su copie: 0 chiamate, storico non accorciato, revisione umana di prova non toccata,
seconda esecuzione senza riesami; stati dei claim uguali a quelli del codice precedente (v6). Notebook reale, con rete
bloccata, su una copia della seduta 476: tutte le celle superate. Tra i file preesistenti di `prove/`, `kibana/` e
`notebooks/` è cambiata solo la guida `notebooks/README.md`. Dati originali non riesaminati, indice e dashboard non
ripubblicati. `SELECTOR_VERSION` è 8: la prossima esecuzione del notebook su una cartella riesaminerà i risultati
salvati.
