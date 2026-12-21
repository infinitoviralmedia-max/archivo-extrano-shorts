"""Archivo Extraño — generador y publicador automático de shorts.

Ejemplos:
  python main.py                         # 1 short, sin publicar (revisas en output/)
  python main.py --publish yt,ig,fb,tt   # genera y publica en las 4 redes
  python main.py --count 3 --publish yt  # 3 shorts a YouTube
  python main.py --topic "el vuelo 19 del Triángulo de las Bermudas"
  python main.py --offline-test          # prueba de render sin internet ni claves
"""
import argparse
import json
import re
import shutil
import sys
import traceback
import unicodedata
from datetime import datetime

from pipeline import config, render, script_gen, tts, visuals

PUBLISHERS = {
    "yt": ("YouTube", lambda v, s: __import__("pipeline.publish.youtube", fromlist=["x"]).upload(v, s)),
    "ig": ("Instagram", lambda v, s: __import__("pipeline.publish.meta", fromlist=["x"]).instagram_reel(v, s)),
    "fb": ("Facebook", lambda v, s: __import__("pipeline.publish.meta", fromlist=["x"]).facebook_reel(v, s)),
    "tt": ("TikTok", lambda v, s: __import__("pipeline.publish.tiktok", fromlist=["x"]).upload(v, s)),
}


def slug(text: str) -> str:
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-zA-Z0-9]+", "_", t).strip("_").lower()[:50]


def make_one(topic=None, offline=False, publish=(), keep_work=False):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    print("1/5 Guion…")
    if offline:
        script = script_gen.SAMPLE_SCRIPT
    else:
        script = (None if topic else script_gen.next_queued()) or script_gen.generate_script(topic)
    print(f"    «{script['title']}»")
    work = config.CACHE_DIR / f"work_{stamp}"
    work.mkdir(parents=True, exist_ok=True)

    print("2/5 Voz…")
    voice, words, starts = (tts.fake_narration if offline else tts.narrate)(script["scenes"], work)
    total = render.probe_duration(voice)
    limit = config.MAX_SECONDS - 1.0
    if total > limit:  # acelerar la voz para que no se corte el final
        f = total / limit
        fast = work / "voice_fit.mp3"
        import subprocess
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(voice), "-filter:a", f"atempo={f:.4f}",
                        str(fast)], check=True)
        voice = fast
        words = [{**w, "start": w["start"] / f, "end": w["end"] / f} for w in words]
        starts = [t / f for t in starts]
        total = render.probe_duration(voice)
        print(f"    · voz acelerada x{f:.2f} para caber en {config.MAX_SECONDS}s")
    durations = render.scene_durations(starts, total)

    print("3/5 Clips…")
    clips = visuals.get_clips(script["scenes"], durations, work, offline=offline)

    print("4/5 Render…")
    name = f"{stamp}_{slug(script['topic'])}"
    out = config.OUT_DIR / f"{name}.mp4"
    render.render(clips, durations, voice, words, script["hook_text"], work, out)
    (config.OUT_DIR / f"{name}.json").write_text(json.dumps(script, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"    ✔ {out}  ({render.probe_duration(out):.1f} s)")

    results = {}
    if publish:
        print("5/5 Publicando…")
        for key in publish:
            label, fn = PUBLISHERS[key]
            try:
                results[key] = fn(out, script)
                print(f"    ✔ {label}: {results[key]}")
            except Exception as e:
                results[key] = f"ERROR: {e}"
                print(f"    ✘ {label}: {e}")
    if not offline:
        script_gen.save_to_history(script, str(out), results)
        if results:  # aviso con el texto listo para TikTok
            tags = " ".join(script.get("hashtags", [])[:6])
            yt = results.get("yt", "")
            caption = f"{script['title']} {tags}"
            lines = [caption, "", "---", "Texto para TikTok de arriba: cópialo y pégalo al publicar el borrador.", ""]
            if str(yt).startswith("http"):
                lines.append(f"YouTube: {yt}")
            lines.append("Estado: " + ", ".join(f"{k}={'✅' if not str(v).startswith('ERROR') else '❌'}" for k, v in results.items()))
            (config.OUT_DIR / "aviso.md").write_text("\n".join(lines), encoding="utf-8")
            (config.OUT_DIR / "aviso_titulo.txt").write_text(caption[:250], encoding="utf-8")
    if not keep_work:
        shutil.rmtree(work, ignore_errors=True)
    return out, results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--topic", default=None)
    ap.add_argument("--publish", default="", help="lista separada por comas: yt,ig,fb,tt")
    ap.add_argument("--offline-test", action="store_true")
    ap.add_argument("--keep-work", action="store_true")
    a = ap.parse_args()
    order = ["yt", "fb", "ig", "tt"]
    targets = sorted({p.strip() for p in a.publish.split(",") if p.strip()}, key=lambda t: order.index(t) if t in order else 99)
    bad = [t for t in targets if t not in PUBLISHERS]
    if bad:
        sys.exit(f"Destino desconocido: {bad}. Usa yt, ig, fb, tt")
    failures = 0
    for i in range(a.count):
        print(f"\n=== Short {i + 1}/{a.count} ===")
        try:
            _, res = make_one(a.topic if i == 0 else None, a.offline_test, targets, a.keep_work)
            failures += sum(1 for v in res.values() if str(v).startswith("ERROR"))
        except Exception:
            traceback.print_exc()
            failures += 1
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
