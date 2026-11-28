"""Sonde offline sul selettore ATTUALE (nessuna rete, nessuna modifica): non fanno parte dei risultati della prova."""
import contextlib
import hashlib
import io
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.stdout.reconfigure(encoding="utf-8")
sys.argv, area = [sys.argv[0], "x", "prove/valutazione/20261128_qualita"], "prove/valutazione/20261128_qualita"
source = (HERE / "prova.py").read_text(encoding="utf-8").split('\nif mode == "anteprima":')[0]
ns = {"__name__": "prova"}
exec(compile(source, "prova", "exec"), ns)


def claim_of(label):
    folder, claim_id = next((f, c) for name, f, c in ns["SAMPLE"] if name == label)
    space = ns["notebook"](ns["copy_of"](folder), SEARCH_ENABLED="False")
    claim, _, _ = ns["claim_state"](space, claim_id)
    return space, claim


def show(title, space, claim, text, url):
    result = space["selezione_fonti"].assess({"url": url, "title": "", "text": text, "page_texts": [], "content_type": "text/html"},
                                             space["fact_profile"](claim))
    print(f"== {title}\n   accettato {result['accettato']} | {result['categoria']} | {result['motivo'][:330]}")
    print(f"   mancanti {result['elementi_mancanti']}")


def captured(fragment):
    for path in (Path(area) / "documenti_letti").glob("*.json"):
        record = json.loads(path.read_text(encoding="utf-8"))
        if fragment in record["url"] and record.get("documento"):
            return record["documento"]["text"], record["url"]


text, url = captured("diesse")
start = text.find("La popolazione attiva in agricoltura")
section = text[max(0, start - 700) : start + 1900]
space, claim = claim_of("SRT-numero")
show("1a. SRT-numero, SOLA sezione sull'esodo del PDF letto (testo reale)", space, claim, section, url)
show("1b. stessa sezione, claim con la sola correzione «dalle campagne»", space,
     {**claim, "citazione": claim["citazione"].replace("la delle campagne", "dalle campagne")}, section, url)

invented = ("Nel 1968, in Cecoslovacchia, il tentativo di Alexander Dubček di creare un socialismo dal volto umano fu "
            "interrotto in agosto dall'intervento delle truppe del Patto di Varsavia. L'invasione provocò decine di "
            "morti e una sanguinosa restaurazione del dominio sovietico nel paese dell'Europa orientale. " * 2)
space, claim = claim_of("SRT-evento")
show("2. SRT-evento come trascritto, testo INVENTATO con grafia corretta", space, claim, invented, "https://esempio.invalid/storia")
fixed = claim["citazione"]
for wrong, right in (("Dukecek", "Dubček"), ("l'Acecoslovacchia", "la Cecoslovacchia"), ("domino soggetico", "dominio sovietico"),
                     ("menche meno", "men che meno"), ("tetativo", "tentativo")):
    fixed = fixed.replace(wrong, right)
show("3. stesso testo INVENTATO, claim con i nomi corretti a mano (solo sonda)", space, {**claim, "citazione": fixed},
     invented, "https://esempio.invalid/storia")
space, claim = claim_of("PDF-evento")
text, url = captured("editorialedomani")
fact = space["fact_profile"](claim)
print("== 4. PDF-evento: la frase principale su cui il selettore conta le parole non contiene «bollo»:",
      "bollo" not in fact["nucleo"].lower(), "| «bollo» è solo nel contesto:", any("bollo" in c for c in fact["contesto"]))
