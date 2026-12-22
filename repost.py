"""Publica el último video ya generado (descargado en output/) en las redes que falten."""
import json
import sys
from pathlib import Path

from main import PUBLISHERS
from pipeline import config

targets = [t for t in (sys.argv[1] if len(sys.argv) > 1 else "fb,ig,tt").split(",") if t]
mp4 = sorted(Path("output").glob("*.mp4"))[-1]
script = json.loads(mp4.with_suffix(".json").read_text(encoding="utf-8"))
print("Video:", mp4.name, "«", script["title"], "»")

hist = json.loads(config.HISTORY_FILE.read_text(encoding="utf-8"))
entry = next((h for h in reversed(hist) if h["title"] == script["title"]), None)
results = {}
for key in targets:
    label, fn = PUBLISHERS[key]
    try:
        results[key] = fn(mp4.resolve(), script)
        print(f"    ✔ {label}: {results[key]}")
    except Exception as e:
        results[key] = f"ERROR: {e}"
        print(f"    ✘ {label}: {e}")
if entry is not None:
    entry["published"].update(results)
    config.HISTORY_FILE.write_text(json.dumps(hist, ensure_ascii=False, indent=2), encoding="utf-8")
