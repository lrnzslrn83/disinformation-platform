"""Carica le celle del notebook di una versione congelata (v6 o v7) su una cartella, in memoria e senza rete."""
import contextlib, io, json, re, sys, urllib.request
from pathlib import Path

EVAL = Path(__file__).resolve().parent.parent
REPO = EVAL.parents[2]

def blocked(*args, **kwargs):
    raise AssertionError("rete non consentita")

def load(version, session, network=False):
    if not network:
        urllib.request.urlopen = blocked
    root = EVAL / "congelato" / version
    sys.path.insert(0, str(root))
    cells = json.loads((root / "fact_checking_senato.ipynb").read_text(encoding="utf-8"))["cells"]
    space = {"__name__": "__main__"}
    for index in (0, 2, 4, 6, 8, 10):
        source = "".join(cells[index]["source"])
        if index == 0:
            for key, value in (("SESSION_DIRECTORY", f"Path({Path(session).resolve().as_posix()!r})"), ("SEARCH_ENABLED", "False")):
                source, count = re.subn(rf"^{key} = .*$", lambda m: f"{key} = {value}", source, flags=re.M)
                assert count == 1
        if index == 2:
            source = source.replace("sys.path.insert(0, str(REPOSITORY_ROOT))", "pass")
        with contextlib.redirect_stdout(io.StringIO()):
            exec(compile(source, f"{version}_cella{index}", "exec"), space)
    import workers
    assert Path(workers.__file__).resolve().parent.parent == root.resolve()
    assert not space["ENABLE_LLM_EXTRACTION"] and not space["ENABLE_LLM_VERDICT"] and not space["SEARCH_ENABLED"]
    return space
