import json, sys
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8")
EVAL = Path(__file__).resolve().parent.parent
items = json.loads((EVAL / f"ordine_{sys.argv[1]}.json").read_text(encoding="utf-8"))
for position in range(int(sys.argv[2]), min(int(sys.argv[3]), len(items))):
    r = items[position]
    core = " ".join((r.get("frase_nucleo") or r.get("citazione") or "").split())
    print(f"[{position}] {r['claim_id'][-6:]} {r['_pool']} | {core[:330]}")
    if sys.argv[1] == "srt":
        print(f"      CONTESTO: {' '.join(r.get('contesto', '').split())[:600]}")
