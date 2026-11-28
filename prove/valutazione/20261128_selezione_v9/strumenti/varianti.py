"""Crea le varianti «una sola modifica» dal codice del repository, spegnendo l'altra regola.

    varianti.py <cartella di destinazione, per esempio congelato/prima_prova>
"""
import shutil
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent
REPO = OUT.parents[2]
target = OUT / sys.argv[1]
for name, off in (("solo_emendamenti", "USE_REBUILT_REFERENCE"), ("solo_ripresa", "USE_ITEM_PASSAGES"), ("v9", "")):
    root = target / name
    shutil.rmtree(root, ignore_errors=True)
    shutil.copytree(REPO / "workers", root / "workers", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy2(REPO / "notebooks/fact_checking_senato.ipynb", root / "fact_checking_senato.ipynb")
    if off:
        module = root / "workers/selezione_fonti.py"
        text = module.read_bytes().decode("utf-8")
        assert text.count(f"{off} = True") == 1
        module.write_bytes(text.replace(f"{off} = True", f"{off} = False").encode("utf-8"))
print("varianti in", target)
