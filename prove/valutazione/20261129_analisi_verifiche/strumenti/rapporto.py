"""Genera rapporto.md dai CSV della seduta, così URL, brani e parti coincidono con ciò che è pubblicato."""
import collections
import csv
import importlib.util
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.dont_write_bytecode = True
csv.field_size_limit(10**8)
HERE = Path(__file__).resolve().parent.parent
session = HERE.parents[1] / "live/senatoweb_runs/webtv_20261129_0905"


def rows(name):
    with open(session / name, encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


spec = importlib.util.spec_from_file_location("classificazione", HERE / "classificazione.py")
classes = importlib.util.module_from_spec(spec)
spec.loader.exec_module(classes)
claims = {c["claim_id"]: c for c in rows("fact_checking_senato.csv")}
evidence, attempts = rows("evidenze_senato.csv"), rows("tentativi_senato.csv")
ledger = json.loads((HERE / "chiamate_tavily.json").read_text(encoding="utf-8"))
counts = json.loads((session / "controllo/analisi/conteggi_verificati.json").read_text(encoding="utf-8"))
candidates = [e for e in evidence if e["relazione"] == "candidata"]
accepted_by_selector = [e for e in candidates if "Selettore v9: accettato" in e["note_validazione"]]
beyond_limit = sum(
    any(x["url"] == e["url"] and x["stato"] == "raccolto" and x.get("aperto_dopo_il_limite")
        for a in attempts if a["claim_id"] == e["claim_id"] for x in json.loads(a["risultati"]))
    for e in accepted_by_selector)
per_claim = collections.Counter(e["claim_id"] for e in ledger)
lines = [
    "# Analisi delle verifiche: webtv_20261129_0905 (`sen_1ea8cbc2b127b259130f`)", "",
    "Valutazione dell'agente, non revisione umana. **Nessun verdetto:** una fonte candidata è da leggere. LLM della "
    "pipeline spenti. La registrazione (29/11/2026) è un palinsesto di repertorio: la sua data non è quella dei "
    "discorsi né dei fatti. L'identità di chi parla resta aperta per tutti i claim.", "",
    f"- Chiamate Tavily basic: **{len(ledger)}** su 80, tutte riuscite; massimo {max(per_claim.values())} per claim.",
    f"- Categorie: " + "; ".join(f"{k} {v}" for k, v in counts["per_categoria"].items()) + " (totale 16).",
    f"- Righe candidate: **{len(candidates)}** su {len({e['claim_id'] for e in candidates})} claim. Il selettore "
    f"automatico v9 ne aveva accettate **{len(accepted_by_selector)}** (su {len({e['claim_id'] for e in accepted_by_selector})} claim); "
    "le altre sono state tenute dopo la lettura, con il brano copiato dal testo scaricato.",
    "- **Flusso normale:** candidature del selettore su risultati oltre il limite di 3 documenti per ricerca, aperti "
    f"a mano dai risultati salvati: {beyond_limit}. Candidature automatiche nel flusso "
    f"normale: **{len(accepted_by_selector) - beyond_limit}**.",
    f"- Per claim distinti: {counts['provenienza']['con_automatica']} con almeno una candidatura automatica, "
    f"{counts['provenienza']['solo_lettura']} con candidature emerse solo dalla lettura dell'agente.", "",
    "## I 16 claim", "",
]
for info in sorted(classes.CLAIMS, key=lambda i: claims[i["claim_id"]]["timestamp_inizio"]):
    claim = claims[info["claim_id"]]
    own = [e for e in candidates if e["claim_id"] == info["claim_id"]]
    lines += [f"### {info['sigla']} · {claim['timestamp_inizio'][3:8]} · `{info['claim_id']}`",
              f"> {claim['citazione']}", "",
              f"- **Lettura nel contesto:** {info['motivo']}",
              f"- **Categoria:** {counts['claim'][info['claim_id']]} · ricerche: "
              f"{sum(a['claim_id'] == info['claim_id'] for a in attempts)} · candidate: {len(own)}",
              f"- **Perché resta aperto:** {claim['motivo_apertura']}"]
    if info["fatti"]:
        lines += ["- **Fatti cercati:** " + " ".join(f"{f['codice']} {f['fatto']}" for f in info["fatti"])]
    queries = [e["query"] for e in ledger if e["claim_id"] == info["claim_id"]]
    if queries:
        lines += ["- **Query:** " + " · ".join(f"«{q}»" for q in queries)]
    lines.append("")
    for number, row in enumerate(own, 1):
        lines += [f"**Candidata {number}:** <{row['url']}>",
                  f"- Brano: «{row['brano_pertinente']}»",
                  f"- Documentato: {row['parte_coperta']}",
                  f"- Ancora aperto: {row['parte_non_coperta']}",
                  f"- {row['note_validazione']}", ""]
(HERE / "rapporto.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("candidate", len(candidates), "| accettate dal selettore", len(accepted_by_selector),
      [e["url"][:70] for e in accepted_by_selector])
print("documenti: aperti", sum(1 for a in attempts for x in json.loads(a["risultati"]) if x["stato"] in ("scartato", "raccolto")),
      "| non recuperati", sum(1 for a in attempts for x in json.loads(a["risultati"]) if x["stato"] == "errore_recupero"))
