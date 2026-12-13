"""Sube a TikTok con la Content Posting API.

- TIKTOK_MODE=inbox  -> el video llega como borrador a tu app de TikTok (tú le das Publicar). Funciona sin auditoría.
- TIKTOK_MODE=direct -> publica directo. Hasta que TikTok audite tu app, solo permite privacy SELF_ONLY.
"""
import json
import os
from pathlib import Path

import requests

from .. import config

API = "https://open.tiktokapis.com/v2"
TOKEN_FILE = config.ROOT / "secrets" / "tiktok_token.json"


def _token() -> str:
    """Usa refresh_token si existe (los access tokens de TikTok duran 24 h)."""
    key, secret = os.getenv("TIKTOK_CLIENT_KEY"), os.getenv("TIKTOK_CLIENT_SECRET")
    data = json.loads(TOKEN_FILE.read_text()) if TOKEN_FILE.exists() else {}
    refresh = data.get("refresh_token") or os.getenv("TIKTOK_REFRESH_TOKEN")
    if key and secret and refresh:
        r = requests.post(f"{API}/oauth/token/", data={
            "client_key": key, "client_secret": secret, "grant_type": "refresh_token", "refresh_token": refresh},
            headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=30)
        j = r.json()
        if "access_token" in j:
            TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
            TOKEN_FILE.write_text(json.dumps(j))
            return j["access_token"]
    if config.TIKTOK_ACCESS_TOKEN:
        return config.TIKTOK_ACCESS_TOKEN
    raise RuntimeError("Falta token de TikTok (TIKTOK_ACCESS_TOKEN o refresh token + client key/secret)")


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
        r2 = requests.put(up, data=f, timeout=600, headers={
            "Content-Type": "video/mp4", "Content-Length": str(size), "Content-Range": f"bytes 0-{size - 1}/{size}"})
    if r2.status_code >= 300:
        raise RuntimeError(f"TikTok upload {r2.status_code}: {r2.text[:300]}")
    return f"tiktok publish_id {j['data']['publish_id']} ({config.TIKTOK_MODE})"
