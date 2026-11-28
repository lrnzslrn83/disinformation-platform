import sys
sys.path.insert(0, __file__.rsplit("estrai.py", 1)[0]); sys.stdout.reconfigure(encoding="utf-8"); sys.dont_write_bytecode = True
import banco
space = banco.load("v7", banco.EVAL / "sessioni/srt_senato_1h")
result = space["run_analysis"]()
print(result["status"], "| chiamate provider", result["chiamate_provider_in_questa_esecuzione"])
