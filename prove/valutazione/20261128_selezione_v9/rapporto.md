# Selezione delle fonti: v8 → v9 (28/11/2026)

Lavoro offline, LLM spenti, nessuna ricerca. Le due modifiche sono provate separatamente (`USE_ITEM_PASSAGES`,
`USE_REBUILT_REFERENCE`) e insieme; versioni in `congelato/`. I giudizi sono dell'agente, non revisioni umane.

## Che cosa cambia

**Emendamenti e ordini del giorno** ([voci.py](../../../workers/voci.py)). Si cercano nel documento i passaggi sul
numero citato dal claim, dello stesso atto; il brano si ferma prima del numero successivo. Senza un passaggio che
riporti il fatto:

| Situazione del brano | Candidatura | Frase del claim che cita il numero |
|---|---|---|
| numero assente | resta | aperta |
| numero diverso, o numero giusto ma fatto legato a un altro, o altro atto | tolta, salvo contenuto di un'altra frase del claim | aperta |
| numero giusto, atto non stabilibile (anche perché il claim non lo indica) | resta | aperta |

Una legislatura diversa è un altro atto.

**«Lo ha fatto», «farlo»** ([antecedente.py](../../../workers/antecedente.py)). Con un solo antecedente nelle frasi
precedenti dello stesso intervento, azione e oggetto sostituiscono la ripresa: soglia calcolata come sempre, azione
vicina all'oggetto principale, nomi propri dell'oggetto presenti. Promesse e negazioni non attestano un fatto
compiuto. Se non c'è un passaggio collegato decide il percorso della v8. Solo PDF con oratore: per l'SRT lo stesso
intervento non è garantito. Nel notebook cambia solo il campo `contesto_intervento` (cella 8); le query dei 1.767
claim controllati sono identiche.

## Casi nuovi, giudizio fissato prima del codice

29 casi costruiti ([casi_nuovi.py](casi_nuovi.py); ora e hash in `casi_fissati_il.txt`). **Non è una prova cieca:**
casi e codice sono dello stesso autore, e i testi sono brevi e costruiti.

| Versione | Emendamenti: attese rispettate | utili candidate | errate rimaste candidate | Ripresa: attese rispettate | utili candidate | errate rimaste candidate |
|---|---|---|---|---|---|---|
| v8 | 5/14 | 8/8 | 6/6 | 8/15 | 0/10 | 0/5 |
| solo emendamenti | 14/14 | 8/8 | 0/6 | 8/15 | 0/10 | 0/5 |
| solo ripresa | 5/14 | 8/8 | 6/6 | 14/15 | 6/10 | 0/5 |
| **v9** | **14/14** | 8/8 | **0/6** | **14/15** | **6/10** | 0/5 |

- Sugli emendamenti la v8 teneva candidate anche le fonti utili, ma in E3 ed E8 sceglieva il brano sbagliato. La v9
  sceglie la frase sul numero e sull'atto giusti, anche quando viene dopo quella sbagliata.
- Sulle riprese, delle 4 fonti utili non recuperate 3 erano attese come non recuperabili (due azioni possibili, azioni
  coordinate, SRT). La quarta, una parafrasi (R15), è l'unica attesa non rispettata.
- Il risultato 28/29 è quello della prima esecuzione ed è rimasto tale nel codice finale. Esiti della prima esecuzione:
  `esiti/prima_prova_*.json`.

**I casi non hanno visto tre errori**, trovati dopo con la regressione e con una sonda, poi corretti e coperti da test:

1. Senza atto nel claim il numero giusto risultava «stesso atto»: due passaggi della **XVII** legislatura venivano
   dati per documentati per claim della XIX.
2. «Stante il parere contrario…» risultava documentato con brani su altri emendamenti, in due casi un parere **non
   ostativo** (questo errore c'era già in v8).
3. Una fonte sui «decreti **Salvini**» documentava effetto e attribuzione di un claim sui «decreti **Bersani**».

## A2: claim e contesto reali, fonti costruite, senza il paragrafo aggiunto

([esiti v8](esiti/a2_v8.json), [esiti v9](esiti/a2_v9.json))

| Fonte | v8 candidata | v9 candidata | Effetto | Attribuzione al Governo |
|---|---|---|---|---|
| «È stato il Governo Meloni a mettere fine…», con la legge | no | sì | documentato | documentata |
| la stessa, senza citare la legge | no | sì | documentato | documentata |
| «Si è così messo fine…» | no | sì | documentato | aperta |
| «È stato il Parlamento…» | no | sì | documentato | aperta |
| «Il Governo ha promesso di mettere fine…» | no | no | — | — |
| «Il Governo non ha messo fine…» | no | no | — | — |
| «…messo fine alle polemiche sulle tariffe professionali» | no | no | — | — |
| «…ai disastri causati dai decreti Salvini sulla sicurezza» | no | no | — | — |

L'identità di «questo Governo» resta da verificare. Una variante **lunga** della frase sui decreti Salvini, con legge
ed equo compenso, resta candidata perché le sue parole superano il confronto consueto; effetto e attribuzione restano
aperti.

Sui tre documenti reali di A2 non cambia nulla: nessuno contiene una frase che mostri quell'azione.

## Regressione sui documenti salvati

Confronto su tutti gli abbinamenti, **brani scartati dalla v8 compresi**.

| Insieme | Candidati v8 → solo emendamenti | → solo ripresa | → v9 |
|---|---|---|---|
| 19 documenti dei sei claim | 3 → 3 | 3 → 3 | 3 → 3 |
| 15 della prova di qualità | 2 → 2 | 2 → 2 | 2 → 2 |
| cache 475/476 (454) | 80 → 70 | 80 → 80 | 80 → 70 |

**La regressione quasi non esercita la regola sulle riprese:** nella cache nessun claim contiene «lo ha fatto» o
«farlo». Ci sono solo A2 e il claim del bollo (percorso già esistente). L'invarianza non ne dimostra la sicurezza.

**Nessun nuovo candidato:** nessuna fonte reale viene recuperata.

### I 10 abbinamenti eliminati ([elenco completo](esiti/voci_in_cache.json))

| Claim (emendamento) | Documento | Perché è errato |
|---|---|---|
| 1.4, 1.6, 1.0.10 | resoconto Senato, XVII legislatura | brano sull'1.1; altra legislatura (1.4 e 1.6 compaiono nel documento) |
| 1.19 | parere di Commissione | brano su 1.3, 1.0.1…; 1.19 non c'è |
| 1.12 e 1.13 | Commissioni riunite | elenco 01.1, …, 11.12, 11.13; 1.12 e 1.13 non ci sono |
| 1.12 e 1.13 | Astrid, decreto vaccini | i numeri ci sono, detti «inammissibili», ma è la XVII legislatura |
| 1.0.9 | resoconto Camera | brano sull'1.1 |
| 1.0.13, 1.0.30 | resoconto Camera | brano sull'1.06 |
| da 5.1 a 5.0.1 | resoconto Senato, XVII legislatura | parere sugli emendamenti 1.1–1.5; altra legislatura |

**Fonti utili perse: nessuna, secondo la mia lettura.** Un [audit indipendente dal selettore](esiti/audit_numeri_v9.json)
trova un numero cercato in 5 documenti su 120 abbinamenti. Quattro sono della XVII legislatura. Il quinto (1.14–1.16,
XIX) li elenca in un allegato come «Precluso», senza la parola «emendamento»: il selettore **non riconosce quella
forma**. Il brano non sostiene «improcedibili» e il claim non indica l'atto. I claim di cui ho controllato i dati
vengono da un'estrazione superata e non indicano l'atto.

**Restano 9 candidati su claim con numeri**, tutti con «numero assente». Nei brani letti (regolamento, dossier, legge
elettorale, un parere non ostativo) non vedo il fatto sull'emendamento: sono abbinamenti dubbi che la regola chiesta
lascia candidati. Ora nessuna parte vi risulta documentata. Tre coperture sono passate da una frase «documentata» a
nulla.

## Limiti

- Stesso atto: si riconosce dalle citazioni vicine; un atto citato solo nel titolo della pagina o lontano risulta non
  confermato. Senza atto nel claim, nessuna parte della frase si può documentare.
- Numeri: non riconosciute le voci di allegato senza la parola «emendamento», i numeri non puntati e le forme a parole;
  gli intervalli («da 1.2 a 1.5») restano «da controllare».
- Più numeri nella stessa frase: la divisione si basa su «mentre», «invece», «e sull'»; altrimenti non si attribuisce.
- Ripresa: solo «fare», due frasi di contesto, azioni con articolo o «fine a»; parafrasi, antecedenti nominali, SRT
  esclusi. Frasi con gli stessi nomi e parole ma un fatto diverso possono ancora passare.
- La candidatura non è un verdetto; il contenuto resta un confronto di parole.

## Verifiche

222 test superati. Riesame offline su copie: 0 chiamate, storico non accorciato, revisione umana di prova non toccata,
seconda esecuzione senza riesami. Notebook reale con rete bloccata su copia della 476: tutte le celle superate. File
preesistenti cambiati: la guida e la cella 8 del notebook. Dati originali non riesaminati, indice e dashboard non
ripubblicati, nessun commit. `SELECTOR_VERSION` è 9: la prossima esecuzione del notebook su una cartella riesaminerà i
risultati salvati.
