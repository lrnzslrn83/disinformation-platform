"""Anteprima delle query della pipeline (cella invariata fra v6 e v7). Nessuna rete."""
import csv, json, sys
sys.path.insert(0, __file__.rsplit("query.py", 1)[0]); sys.stdout.reconfigure(encoding="utf-8"); sys.dont_write_bytecode = True
csv.field_size_limit(10**8)
import banco
SAMPLE = {"A1": ("clm_dfa398b40181fbcd880d", "archivio/senato/2026-11-11_seduta_475_verifica"),
          "A2": ("clm_3061a198992b8a994c09", "archivio/senato/2026-11-11_seduta_475_verifica"),
          "B1": ("clm_58d5ce1c3f724f78455d", "archivio/senato/2026-11-17_seduta_476"),
          "B2": ("clm_6b26af0c0d067313272a", None),
          "C1": ("clm_b81242733ccbea5165db", "archivio/senato/2026-11-17_seduta_476"),
          "C2": ("clm_062b7d83f535c75782b1", "archivio/senato/2026-11-17_seduta_476")}
def claim_row(claim_id, folder):
    base = banco.EVAL / "sessioni/srt_senato_1h" if folder is None else banco.REPO / "prove" / folder
    with open(base / "fact_checking_senato.csv", encoding="utf-8-sig", newline="") as handle:
        return next(r for r in csv.DictReader(handle) if r["claim_id"] == claim_id)
if __name__ == "__main__":
    space = banco.load(sys.argv[1], banco.EVAL / "sessioni/srt_senato_1h")
    out = {}
    for label, (claim_id, folder) in SAMPLE.items():
        strategies = space["build_search_strategies"](claim_row(claim_id, folder))
        out[label] = {"claim_id": claim_id, "strategie": strategies}
        print(label, json.dumps(strategies[0], ensure_ascii=False), f"(strategie previste: {len(strategies)})")
    (banco.EVAL / f"query_{sys.argv[1]}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
