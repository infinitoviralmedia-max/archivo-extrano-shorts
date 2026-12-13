"""Busca y descarga clips verticales de Pexels (gratis, licencia libre) para cada escena."""
import hashlib
import random
import subprocess
from pathlib import Path

import requests

from . import config

API = "https://api.pexels.com/videos/search"


def _pick_file(video: dict):
    files = [f for f in video.get("video_files", []) if f.get("height") and f.get("width")]
    portrait = [f for f in files if f["height"] > f["width"]] or files
    # el más cercano a 1080 de ancho sin pasarse demasiado
    portrait.sort(key=lambda f: abs(f["width"] - 1080))
    return portrait[0] if portrait else None


def fetch_clip(query: str, min_dur: float, used: set) -> Path | None:
    if not config.PEXELS_API_KEY:
        return None
    for q in (query, " ".join(query.split()[:2])):
        r = requests.get(API, headers={"Authorization": config.PEXELS_API_KEY},
                         params={"query": q, "orientation": "portrait", "per_page": 15, "size": "medium"},
                         timeout=30)
        r.raise_for_status()
        vids = [v for v in r.json().get("videos", []) if v["id"] not in used and v["duration"] >= min(min_dur, 4)]
        if not vids:
            continue
        v = random.choice(vids[:6])
        f = _pick_file(v)
        if not f:
            continue
        used.add(v["id"])
        dest = config.CACHE_DIR / f"pexels_{v['id']}_{f['width']}.mp4"
        if not dest.exists():
            with requests.get(f["link"], stream=True, timeout=120) as resp:
                resp.raise_for_status()
                with open(dest, "wb") as out:
                    for chunk in resp.iter_content(1 << 20):
                        out.write(chunk)
        return dest
    return None


def fallback_clip(seed: str, dur: float, workdir: Path) -> Path:
    """Fondo oscuro animado (niebla) cuando no hay clip disponible."""
    h = int(hashlib.md5(seed.encode()).hexdigest()[:6], 16)
    hue = h % 360
    dest = workdir / f"fallback_{h}.mp4"
    vf = (f"geq=lum='60+40*sin(X/90+T*0.6)*cos(Y/140-T*0.4)':cb=128:cr=128,"
          f"hue=h={hue}:s=0.6,gblur=sigma=25,noise=alls=12:allf=t,format=yuv420p")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    f"color=c=black:s=270x480:r={config.FPS}:d={dur + 0.5}", "-vf", vf + f",scale={config.WIDTH}:{config.HEIGHT}",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "26", str(dest)], check=True)
    return dest


def get_clips(scenes, durations, workdir: Path, offline=False) -> list[Path]:
    used, clips = set(), []
    for i, (s, d) in enumerate(zip(scenes, durations)):
        clip = None
        if not offline:
            try:
                clip = fetch_clip(s["search_en"], d, used)
            except Exception as e:
                print(f"  ! Pexels falló en escena {i + 1}: {e}")
        clips.append(clip or fallback_clip(s["search_en"] + str(i), d, workdir))
    return clips
