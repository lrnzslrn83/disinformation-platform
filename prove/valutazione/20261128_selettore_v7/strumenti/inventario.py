"""Claim mai usati: niente ricerca salvata, né ID o testo in codice, test, report, trascrizioni di lavoro."""
import csv, glob, hashlib, json, re, sys, unicodedata
from pathlib import Path

csv.field_size_limit(10**8); sys.stdout.reconfigure(encoding="utf-8")
HERE = Path(__file__).resolve().parent.parent
REPO = Path(__file__).resolve().parents[4]
POOLS = {
    "pdf_475": "prove/archivio/senato/2026-11-11_seduta_475_verifica",
    "pdf_476": "prove/archivio/senato/2026-11-17_seduta_476",
    "srt_113310": "prove/live/senatoweb_runs/20261127_113310",
    "srt_webtv": "prove/live/senatoweb_runs/webtv_20261128_1853",
}

def norm(text):
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z0-9]+", text))

def rows(path):
    with open(path, encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))

def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)

# 1. Claim con una ricerca o un'evidenza salvata, in qualunque cartella e backup.
searched = set()
for pattern in ("tentativi_senato.csv", "evidenze_senato.csv"):
    for path in glob.glob(str(REPO / "prove/**" / pattern), recursive=True):
        searched |= {r["claim_id"] for r in rows(path)}

# 2. Corpus di ciò che è stato letto o usato.
chunks = []
for path in Path.home() / ".claude/projects".rglob("*"):
    if path.is_file() and path.suffix in {".jsonl", ".json", ".md", ".txt"}:
        text = path.read_text(encoding="utf-8", errors="replace")
        if path.suffix == ".jsonl":
            for line in text.splitlines():
                try:
                    chunks.extend(strings(json.loads(line)))
                except ValueError:
                    chunks.append(line)
        else:
            chunks.append(text)
for base in ("tests", "workers", "notebooks", "prove/valutazione", "kibana"):
    for path in (REPO / base).rglob("*"):
        if path.is_file() and path.suffix in {".py", ".ipynb", ".md", ".txt", ".json", ".ndjson"} \
                and "documenti" not in path.as_posix().split(base, 1)[1]:
            chunks.append(path.read_text(encoding="utf-8", errors="replace"))
for path in (REPO / "prove/valutazione").rglob("giudizi.csv"):
    chunks.append(path.read_text(encoding="utf-8-sig", errors="replace"))
raw = "\n".join(chunks)
ids_seen = set(re.findall(r"clm_[0-9a-f]{20}", raw))
suffixes = set(re.findall(r"(?<![0-9a-z_])[0-9a-f]{6}(?![0-9a-z_])", raw))
corpus = norm(raw.replace("\n", " "))

def shingles(text):
    text = norm(text)
    if len(text) <= 50:
        return [text] if len(text) >= 20 else []
    return [text[i:i + 50] for i in (0, (len(text) - 50) // 2, len(text) - 50)]

data, used_texts = {}, []
for pool, folder in POOLS.items():
    data[pool] = rows(REPO / folder / "fact_checking_senato.csv")
all_rows = [r for items in data.values() for r in items]
def core(r):
    return r.get("frase_nucleo") or r.get("citazione") or ""

used_core = {norm(core(r)) for r in all_rows if r["claim_id"] in searched}
eligible, reasons = [], {}
for pool, items in data.items():
    for r in items:
        cid = r["claim_id"]
        if cid in searched:
            why = "ricerca salvata"
        elif cid in ids_seen or cid[-6:] in suffixes:
            why = "ID già comparso"
        elif norm(core(r)) in used_core:
            why = "stessa frase di un claim cercato"
        elif any(s in corpus for s in shingles(core(r))):
            why = "testo già comparso"
        elif r.get("presente_nell_ultima_estrazione", "").lower() in {"false", "no", "0"}:
            why = "non più estratto"
        else:
            eligible.append({**r, "_pool": pool})
            continue
        reasons[(pool, why)] = reasons.get((pool, why), 0) + 1
for pool in POOLS:
    print(pool, "claim", len(data[pool]), "| mai usati", sum(e["_pool"] == pool for e in eligible),
          "| esclusi", {w: n for (p, w), n in reasons.items() if p == pool})
(HERE / "idonei.json").write_text(json.dumps(eligible, ensure_ascii=False), encoding="utf-8")
