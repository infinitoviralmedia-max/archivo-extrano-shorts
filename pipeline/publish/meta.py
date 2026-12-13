"""Publica Reels en Instagram y Facebook (Graph API, subida directa del archivo local)."""
import time
from pathlib import Path

import requests

from .. import config

G = f"https://graph.facebook.com/{config.META_GRAPH_VERSION}"
RUP = "https://rupload.facebook.com"


def _caption(script: dict) -> str:
    return f"{script['title']}\n\n{script['description']}\n\n{' '.join(script['hashtags'])}"


def _check(r: requests.Response) -> dict:
    if r.status_code >= 400:
        raise RuntimeError(f"Meta API {r.status_code}: {r.text[:400]}")
    return r.json()


def instagram_reel(video: Path, script: dict) -> str:
    tok, ig = config.META_PAGE_TOKEN, config.IG_USER_ID
    if not (tok and ig):
        raise RuntimeError("Faltan META_PAGE_TOKEN / IG_USER_ID")
    c = _check(requests.post(f"{G}/{ig}/media", data={
        "media_type": "REELS", "upload_type": "resumable", "caption": _caption(script),
        "share_to_feed": "true", "access_token": tok}, timeout=60))
    cid = c["id"]
    size = video.stat().st_size
    with open(video, "rb") as f:
        _check(requests.post(f"{RUP}/ig-api-upload/{config.META_GRAPH_VERSION}/{cid}",
                             headers={"Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(size)},
                             data=f, timeout=600))
    for _ in range(60):  # esperar procesamiento (hasta ~5 min)
        st = _check(requests.get(f"{G}/{cid}", params={"fields": "status_code,status", "access_token": tok}, timeout=30))
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") == "ERROR":
            raise RuntimeError(f"Instagram rechazó el video: {st}")
        time.sleep(5)
    pub = _check(requests.post(f"{G}/{ig}/media_publish", data={"creation_id": cid, "access_token": tok}, timeout=60))
    return f"instagram media id {pub['id']}"


def facebook_reel(video: Path, script: dict) -> str:
    tok, page = config.META_PAGE_TOKEN, config.META_PAGE_ID
    if not (tok and page):
        raise RuntimeError("Faltan META_PAGE_TOKEN / META_PAGE_ID")
    start = _check(requests.post(f"{G}/{page}/video_reels",
                                 data={"upload_phase": "start", "access_token": tok}, timeout=60))
    vid = start["video_id"]
    size = video.stat().st_size
    with open(video, "rb") as f:
        _check(requests.post(f"{RUP}/video-upload/{config.META_GRAPH_VERSION}/{vid}",
                             headers={"Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(size)},
                             data=f, timeout=600))
    _check(requests.post(f"{G}/{page}/video_reels", data={
        "upload_phase": "finish", "video_id": vid, "video_state": "PUBLISHED",
        "description": _caption(script), "access_token": tok}, timeout=60))
    return f"facebook reel {vid}"
