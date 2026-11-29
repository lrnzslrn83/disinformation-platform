"""Apre un URL già restituito dal provider e rimasto oltre il limite, con la funzione del notebook. Nessuna ricerca.

    apri_salvato.py <cartella della seduta> <strategia> <parte dell'URL>
"""
import contextlib
import io
import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parents[4]
session = Path(sys.argv[1]).resolve()
strategy, wanted = sys.argv[2], sys.argv[3]
sys.path.insert(0, str(REPO))
cells = json.loads((REPO / "notebooks/fact_checking_senato.ipynb").read_text(encoding="utf-8"))["cells"]
space = {"__name__": "__main__"}
for index in (0, 2, 4, 6, 8, 10):
    source = "".join(cells[index]["source"])
    if index == 0:
        source = re.sub(r"^SESSION_DIRECTORY = .*$", lambda m: f"SESSION_DIRECTORY = Path({session.as_posix()!r})",
                        source, flags=re.M)
    with contextlib.redirect_stdout(io.StringIO()):
        exec(compile(source, f"cella{index}", "exec"), space)
claims, evidence, attempts = space["load_state"](session)
attempt = next(a for a in attempts if a["strategia"] == strategy)
claim = next(c for c in claims if c["claim_id"] == attempt["claim_id"])
log = json.loads(attempt["risultati"])
entry = next(e for e in log if wanted in e["url"] and e["stato"] == "oltre_limite")
row = space["open_log_entry"](claim, claim["seduta_id"], attempt["attempt_id"], strategy, entry,
                              space["fact_profile"](claim), space["fetch_document"], list(space["session_source_urls"]()))
entry["aperto_dopo_il_limite"] = "lettura dei risultati salvati, senza nuova ricerca"
attempt["risultati"] = json.dumps(log, ensure_ascii=False)
if row:
    attempt["outcome"] = "evidenza_raccolta"
space["apply_attempt"](evidence, attempts, attempt, [row] if row else [])
space["save_state"](session, claims, evidence, attempts)
print(strategy, entry["url"][:120], "->", entry["stato"], "|", entry.get("motivo", "")[:200])
