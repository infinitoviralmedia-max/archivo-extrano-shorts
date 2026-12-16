"""Sube a TikTok con la Content Posting API.

- TIKTOK_MODE=inbox  -> el video llega como borrador a tu app de TikTok (tú le das Publicar). Funciona sin auditoría.
- TIKTOK_MODE=direct -> publica directo. Hasta que TikTok audite tu app, solo permite privacy SELF_ONLY.

El refresh token se guarda CIFRADO en tiktok_token.enc (clave derivada de TIKTOK_CLIENT_SECRET),
porque TikTok lo rota y el repo es público.
"""
import base64
import hashlib
import json
import os
import sys
from pathlib import Path

import requests

from .. import config

API = "https://open.tiktokapis.com/v2"
TOKEN_FILE = config.ROOT / "tiktok_token.enc"
REDIRECT_URI = os.getenv("TIKTOK_REDIRECT_URI",
                         "https://infinitoviralmedia-max.github.io/archivo-extrano-shorts/callback.html")


def _fernet():
    from cryptography.fernet import Fernet
    secret = os.getenv("TIKTOK_CLIENT_SECRET", "")
    if not secret:
        raise RuntimeError("Falta TIKTOK_CLIENT_SECRET")
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(("archivo-extrano:" + secret).encode()).digest()))


def _save(tokens: dict):
    TOKEN_FILE.write_bytes(_fernet().encrypt(json.dumps(tokens).encode()))


def _load() -> dict:
    if not TOKEN_FILE.exists():
        return {}
    return json.loads(_fernet().decrypt(TOKEN_FILE.read_bytes()))


def _oauth(data: dict) -> dict:
    data = {"client_key": os.getenv("TIKTOK_CLIENT_KEY", ""), "client_secret": os.getenv("TIKTOK_CLIENT_SECRET", ""), **data}
    r = requests.post(f"{API}/oauth/token/", data=data,
                      headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=30)
    j = r.json()
    if "access_token" not in j:
        raise RuntimeError(f"TikTok OAuth: {j.get('error')} {j.get('error_description')}")
    return j


def exchange_code(code: str):
    """Canjea el código del callback por tokens y los guarda cifrados."""
    from urllib.parse import unquote
    code = code.strip()
    print(f"código: largo={len(code)} inicio={code[:4]}… fin=…{code[-4:]} espacios={' ' in code}")
    last = None
    for c in dict.fromkeys([code, unquote(code), code.replace(" ", "+")]):
        try:
            j = _oauth({"grant_type": "authorization_code", "code": c, "redirect_uri": REDIRECT_URI})
            break
        except RuntimeError as e:
            last = e
            print(f"  intento falló: {e}")
    else:
        raise last
    _save(j)
    print(f"TikTok conectado: open_id …{j.get('open_id', '')[-4:]}, scopes={j.get('scope')}")


def _token() -> str:
    data = _load()
    refresh = data.get("refresh_token") or os.getenv("TIKTOK_REFRESH_TOKEN")
    if not refresh:
        raise RuntimeError("TikTok no conectado: ejecuta el workflow en modo tiktok-auth")
    j = _oauth({"grant_type": "refresh_token", "refresh_token": refresh})
    _save(j)  # TikTok puede rotar el refresh token
    return j["access_token"]


def upload(video: Path, script: dict) -> str:
    tok = _token()
    size = video.stat().st_size
    source = {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": size, "total_chunk_count": 1}
    headers = {"Authorization": f"Bearer {tok}", "Content-Type": "application/json; charset=UTF-8"}
    if config.TIKTOK_MODE == "direct":
        body = {"post_info": {"title": f"{script['title']} {' '.join(script['hashtags'])}"[:2200],
                              "privacy_level": config.TIKTOK_PRIVACY, "disable_comment": False,
                              "disable_duet": False, "disable_stitch": False, "is_aigc": False},
                "source_info": source}
        url = f"{API}/post/publish/video/init/"
    else:
        body, url = {"source_info": source}, f"{API}/post/publish/inbox/video/init/"
    r = requests.post(url, headers=headers, json=body, timeout=60)
    j = r.json()
    if j.get("error", {}).get("code") not in (None, "ok"):
        raise RuntimeError(f"TikTok init: {j['error']}")
    up = j["data"]["upload_url"]
    with open(video, "rb") as f:
        r2 = requests.put(up, data=f.read(), timeout=600, headers={
            "Content-Type": "video/mp4", "Content-Range": f"bytes 0-{size - 1}/{size}"})
    if r2.status_code >= 300:
        raise RuntimeError(f"TikTok upload {r2.status_code}: {r2.text[:300]}")
    return f"tiktok publish_id {j['data']['publish_id']} ({config.TIKTOK_MODE})"


def check_status(n: int = 5):
    """Consulta el estado de las últimas subidas a TikTok registradas en history.json."""
    tok = _token()
    hist = json.loads((config.ROOT / "history.json").read_text(encoding="utf-8"))
    ids = [(x["title"], x["published"]["tt"].split()[2]) for x in hist
           if str(x.get("published", {}).get("tt", "")).startswith("tiktok publish_id")][-n:]
    for title, pid in ids:
        r = requests.post(f"{API}/post/publish/status/fetch/", json={"publish_id": pid},
                          headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json; charset=UTF-8"},
                          timeout=30).json()
        print(f"{title[:60]} -> {r.get('data')} {r.get('error', {}).get('code')}")


if __name__ == "__main__":  # python -m pipeline.publish.tiktok CODE | status
    if sys.argv[1] == "status":
        check_status()
    else:
        exchange_code(sys.argv[1])
