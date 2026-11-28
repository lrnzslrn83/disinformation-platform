"""Perché la regola nuova non si attiva. Sola lettura sul codice congelato v7."""
import csv, json, sys, inspect, re
sys.path.insert(0, __file__.rsplit("diagnosi.py", 1)[0]); sys.stdout.reconfigure(encoding="utf-8"); sys.dont_write_bytecode = True
csv.field_size_limit(10**8)
import banco
SESSION = {"A1": "pdf_475", "A2": "pdf_475", "B1": "pdf_476", "B2": "srt_senato_1h", "C1": "pdf_476", "C2": "pdf_476"}
queries = json.loads((banco.EVAL / "query_v7.json").read_text(encoding="utf-8"))
spaces = {}
for label, item in queries.items():
    folder = banco.EVAL / "sessioni" / SESSION[label]
    space = spaces.setdefault(folder.name, banco.load("v7", folder))
    with open(folder / "fact_checking_senato.csv", encoding="utf-8-sig", newline="") as handle:
        claim = next(r for r in csv.DictReader(handle) if r["claim_id"] == item["claim_id"])
    from workers import fatto_cercato as f
    fact = space["fact_profile"](claim)
    core = fact["nucleo"]
    print(f"== {label} nucleo: {core}")
    print("   contesto passato al selettore:", fact.get("contesto"), "| serve_contesto:", fact.get("serve_contesto"), "| decisione/evento:", bool(fact.get("decisione")), bool(fact.get("evento")))
    print("   ripresa con «fare»:", bool(f.PRO_VERB.search(core)), "| soggetti visti nel nucleo:", [(m["nome"], m["modo"], m["verbo"]) for m in f.agent_mentions(core)],
          "| quantità di persone:", bool(f.MAGNITUDE.search(core)))
src = inspect.getsource(f.build_frame)
print(src)
for name in ("PRO_VERB", "INFINITIVE_PHRASE", "MAGNITUDE", "PEOPLE", "PEOPLE_FIGURE", "ACTION_FAMILIES", "DOING"):
    value = getattr(f, name, None)
    print(name, "=", getattr(value, "pattern", value))

# Controlli puntuali
from workers import fatto_cercato as f
phrase = "Ricordo, prima di tutto a me stesso, che è stato questo Governo a mettere fine ai disastri causati dai decreti Bersani, con l'abolizione delle tariffe professionali."
core_a2 = "Lo ha fatto con la legge 21 aprile 2023, n. 49"
print("\nA2 antecedenti:", f._antecedents(core_a2, [phrase], 0), "| sintagma con infinito:", [m.group(0) for m in f.INFINITIVE_PHRASE.finditer(phrase)], "| famiglia di «mettere»:", f.family_of("mettere") or "nessuna")
results = json.loads((banco.EVAL / "esiti_v7.json").read_text(encoding="utf-8"))
marks = json.loads((banco.EVAL / "giudizi_agente.json").read_text(encoding="utf-8"))
flat = lambda t: " ".join(t.split()).lower()
for r in results:
    if r["accettato"]:
        found = [m for m in marks[r["chiave"]]["brano_giusto"] if flat(m) in flat(r["brano"])]
        print(r["chiave"], "| lunghezza brano", len(r["brano"]), "| frammenti attesi nel brano:", found, "su", marks[r["chiave"]]["brano_giusto"])
        print("   BRANO INTERO:", flat(r["brano"]))

print("\nSonde diagnostiche (frasi modificate, non fanno parte del confronto):")
for text in ("L'ufficio di presidenza della Commissione Antimafia ha deciso di andare avanti sulla relazione mafia-appalti.",
             "Che l'ufficio di presidenza della Commissione Antimafia ha approvato la relazione.",
             "Il sindaco di Parma ha promosso una manifestazione per l'antifascismo."):
    fr = f.build_frame({"nucleo": text, "contesto": []})
    print(" ", text, "->", [(m["nome"], m["modo"]) for m in f.agent_mentions(text)], "| percorso:", fr["percorso"] or "nessuno")
