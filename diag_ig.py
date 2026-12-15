"""Diagnóstico de Instagram: crea contenedores Reels con variantes del video y reporta el estado.
NO publica nada (nunca llama a media_publish)."""
import subprocess
import sys
import time
from pathlib import Path

import requests

from pipeline import config
from pipeline.publish import meta

G = meta.G


def encode(src: Path, dst: Path, args: list[str]):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), *args, str(dst)], check=True)


def check(url: str, tok: str, label: str):
    r = requests.post(f"{G}/{config.IG_USER_ID}/media", data={
        "media_type": "REELS", "video_url": url, "access_token": tok}, timeout=60).json()
    if "id" not in r:
        print(f"[{label}] crear contenedor falló: {r}")
        return
    cid = r["id"]
    time.sleep(20)
    for _ in range(20):
        st = requests.get(f"{G}/{cid}", params={"fields": "status_code,status", "access_token": tok}, timeout=30).json()
        if st.get("status_code") in ("FINISHED", "ERROR"):
            print(f"[{label}] {st.get('status_code')}: {st.get('status')}")
            return
        time.sleep(15)
    print(f"[{label}] sigue procesando: {st}")


def main():
    base = Path(sys.argv[1])
    page_tok = meta._page_token()
    tok = config.META_PAGE_TOKEN if meta._IS_USER_TOKEN else page_tok
    work = base.parent
    variants = {
        "actual": None,
        "baseline_44k_5M": ["-c:v", "libx264", "-profile:v", "main", "-level", "4.0", "-pix_fmt", "yuv420p",
                            "-b:v", "5M", "-maxrate", "5M", "-bufsize", "10M", "-r", "30", "-g", "60",
                            "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2", "-movflags", "+faststart"],
        "720p_30s": ["-t", "30", "-vf", "scale=720:1280", "-c:v", "libx264", "-profile:v", "main", "-pix_fmt", "yuv420p",
                     "-b:v", "3M", "-r", "30", "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2",
                     "-movflags", "+faststart"],
    }
    for name, fn in meta.HOSTS:
        with open(base, "rb") as fh:
            try:
                url = fn((base.name, fh, "video/mp4"))
            except Exception as e:
                print(f"[{name}] subida falló: {e}"); continue
        print(f"[{name}] url={url}")
        if url and meta._is_mp4_url(url):
            check(url, tok, f"host-{name}")
    return
    for label, args in variants.items():
        f = base if args is None else work / f"diag_{label}.mp4"
        if args is not None:
            encode(base, f, args)
        url = meta._temp_public_url(f)
        print(f"[{label}] {f.stat().st_size // 1024} KB -> {url.split('/')[2] if url else 'SIN URL'}")
        if url:
            hd = requests.head(url, allow_redirects=True, timeout=30)
            print(f"[{label}] HEAD {hd.status_code} {hd.headers.get('content-type')} {hd.headers.get('content-length')}")
            check(url, tok, label)


if __name__ == "__main__":
    main()
