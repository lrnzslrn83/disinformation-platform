"""Elenca, nell'ordine dichiarato, i primi candidati di ogni casella (nessuna ricerca, sola lettura)."""
import csv
import hashlib
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
csv.field_size_limit(10**8)
ROOT = Path("prove")
FOLDERS = {
    "pdf": ["archivio/senato/2026-11-11_seduta_475_verifica", "archivio/senato/2026-11-17_seduta_476"],
    "srt": ["live/senatoweb_runs/20261127_113310", "live/senatoweb_runs/webtv_20261128_1853"],
}
NUMBER = {"dato_quantitativo", "statistica", "risorsa_finanziaria"}
EVENT = {"fatto_generico", "atto_parlamentare", "scadenza"}


def pool(source, slot):
    rows = []
    for folder in FOLDERS[source]:
        with (ROOT / folder / "fact_checking_senato.csv").open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                if (row.get("presente_nell_ultima_estrazione") or "true").lower() == "false":
                    continue
                decision = bool(row.get("tipo_decisione"))
                kind = row.get("claim_type", "")
                if (decision if slot == "decisione" else not decision and kind in (NUMBER if slot == "numero" else EVENT)):
                    rows.append({**row, "_cartella": folder})
    key = lambda r: hashlib.sha256(f"qualita-senato-1|{r['seduta_id']}|{r['claim_id']}".encode()).hexdigest()
    return sorted(rows, key=key)


if __name__ == "__main__":
    source, slot, first, last = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    rows = pool(source, slot)
    print(f"== casella {source}-{slot}: bacino {len(rows)}")
    for position, row in enumerate(rows[first - 1 : last], start=first):
        where = f"pag {row.get('pagine')}" if source == "pdf" else f"{row.get('timestamp_inizio')}"
        speaker = row.get("oratore") or row.get("parlante") or ""
        print(f"\n[{position}] {row['claim_id']} | {row['_cartella'].split('/')[-1]} | {row.get('claim_type')} {row.get('tipo_decisione', '')} | {where} | {speaker}")
        print("  CITAZIONE:", row["citazione"][:600])
        if row.get("frase_nucleo") and row["frase_nucleo"] != row["citazione"]:
            print("  NUCLEO:", row["frase_nucleo"][:300])
        print("  CONTESTO:", row.get("contesto", "")[:700])
