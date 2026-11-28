"""Lettura per il giudizio: titolo, apertura e occorrenze dei termini del campione. Non chiama alcun selettore."""
import json, re, sys
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8")
EVAL = Path(__file__).resolve().parent.parent
store = json.loads((EVAL / "documenti.json").read_text(encoding="utf-8"))
TERMS = {"A1": r"equo compenso|indebolit|pattuizione|2045|esame alla Camera|approvat\w+ dalla Camera",
         "A2": r"questo Governo|Governo Meloni|tariffe|Bersani|approvat",
         "B1": r"Gaza|La Valle|Riccardi|Zagrebelsky|Pellicano|disarmat|appello",
         "B2": r"mafia.{0,3}appalti|Antimafia|ufficio di presidenza|ritirat",
         "C1": r"Parma|22\.?000|22 ?mila|ventiduemila|remigrazione|sindaco",
         "C2": r"Parma|remigrazione|mille persone|saluto romano|un migliaio"}
for key, record in store.items():
    if "documento" not in record or not key.startswith(sys.argv[1]):
        continue
    text = " ".join(record["documento"]["text"].split())
    (EVAL / "documenti_testo").mkdir(exist_ok=True)
    (EVAL / "documenti_testo" / f"{key}.txt").write_text(record["documento"]["text"], encoding="utf-8")
    hits = list(re.finditer(TERMS[record["sigla"]], text, re.I))
    counts = {}
    for h in hits:
        counts[h.group(0).lower()] = counts.get(h.group(0).lower(), 0) + 1
    print(f"=== {key} | {record['documento'].get('title','')[:110]} | {len(text)} caratteri\n{record['url']}")
    print("APERTURA:", text[:int(sys.argv[2])])
    print("OCCORRENZE:", counts)
    last, shown = -10**9, 0
    for h in hits:
        if h.start() - last < 300 or shown >= int(sys.argv[3]):
            continue
        last, shown = h.start(), shown + 1
        print(f"  @{h.start()}: …{text[max(0, h.start() - 150):h.end() + 220]}…")
