# Valutazione del selettore v7 su claim nuovi: criterio fissato prima della scelta

Versioni congelate in `congelato/` (hash in `versioni.sha256`). LLM spenti. Massimo 6 chiamate Tavily, una per claim,
con la prima query della pipeline. I giudizi sono **valutazioni dell'agente**, non revisioni umane.

## Insiemi
- «Mai usato»: nessuna ricerca o evidenza salvata; né ID (anche abbreviato) né testo del claim in codice, test, report o
  trascrizioni delle sessioni di lavoro; frase diversa da quella di un claim già cercato (`strumenti/inventario.py`).
- PDF: claim mai usati delle sedute 475 e 476.
- SRT: tutti i 201 + 18 claim SRT esistenti risultano già comparsi. Si usano i minuti 2–23 di `senato_1h`, mai
  trascritti né analizzati, con Whisper `base` e l'estrazione normale. Il minuto 1 è escluso (aveva già un SRT).

## Scelta
- Ordine per `sha256("selettore-v7|" + claim_id)`, separato per PDF e SRT; esclusi i claim di decisione.
- Si legge nell'ordine, frase con contesto. Non si eseguono i selettori e non si guarda se una regola si attiva.
- Per ogni fenomeno si prende il primo PDF e il primo SRT che soddisfa la definizione; se in tutto l'insieme SRT non ce
  n'è uno, il secondo PDF. Un claim occupa un solo posto, quello del primo fenomeno libero che soddisfa.
- Serve un'affermazione di fatto controllabile: no auguri, domande, procedura d'aula, puro giudizio, testo
  incomprensibile per errori di trascrizione.

| Fenomeno | Definizione |
|---|---|
| A. Oggetto dal contesto | La frase afferma o nega un'azione il cui oggetto non è nella frase (ripresa: «farlo», «lo ha deciso», «questo»…) ma si ricava dalle frasi precedenti |
| B. Soggetto preciso | Attribuisce a un soggetto identificabile (persona, ente, partito, governo), in terza persona, una proposta o un'azione di cui è detto l'oggetto |
| C. Quantità di persone | Contiene una quantità (cifra, «migliaia», «milioni», «centinaia», «decine») di persone che compiono o hanno compiuto un'azione |
