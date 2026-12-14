"""Publica Reels en Instagram y Facebook (Graph API, subida directa del archivo local)."""
import os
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


_TOKEN = None
_IS_USER_TOKEN = False


def _page_token() -> str:
    """Devuelve un token de Página aunque META_PAGE_TOKEN sea un token de usuario."""
    global _TOKEN, _IS_USER_TOKEN
    if _TOKEN:
        return _TOKEN
    tok, page = config.META_PAGE_TOKEN, config.META_PAGE_ID
    me = requests.get(f"{G}/me", params={"fields": "id,name", "access_token": tok}, timeout=30).json()
    if me.get("id") == page:
        print("    · Meta: META_PAGE_TOKEN es token de Página")
        _TOKEN = tok
    else:
        print(f"    · Meta: META_PAGE_TOKEN es token de USUARIO ({me.get('error', {}).get('message', 'ok')}); obteniendo token de Página")
        _IS_USER_TOKEN = "id" in me
        r = requests.get(f"{G}/{page}", params={"fields": "access_token", "access_token": tok}, timeout=30).json()
        if "access_token" not in r:
            raise RuntimeError(f"No se pudo obtener token de Página: {r}")
        _TOKEN = r["access_token"]
    return _TOKEN


LAST_FB_VIDEO_ID = None


def _ig_wait_and_publish(ig: str, cid: str, tok: str) -> str:
    time.sleep(20)
    for _ in range(30):  # esperar procesamiento (hasta ~8 min, consulta cada 15 s)
        st = _check(requests.get(f"{G}/{cid}", params={"fields": "status_code,status", "access_token": tok}, timeout=30))
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") == "ERROR":
            raise RuntimeError(f"Instagram rechazó el video: {st}")
        time.sleep(15)
    pub = _check(requests.post(f"{G}/{ig}/media_publish", data={"creation_id": cid, "access_token": tok}, timeout=60))
    return f"instagram media id {pub['id']}"


def _temp_public_url(video: Path) -> str | None:
    """Sube el MP4 a un hosting temporal público (expira en 1 h) para que Instagram lo descargue."""
    hosts = [
        ("https://litterbox.catbox.moe/resources/internals/api.php", {"reqtype": "fileupload", "time": "1h"}, "fileToUpload"),
        ("https://tmpfiles.org/api/v1/upload", {}, "file"),
    ]
    for url, data, field in hosts:
        try:
            with open(video, "rb") as f:
                r = requests.post(url, data=data, files={field: (video.name, f, "video/mp4")}, timeout=(15, 120))
            if r.status_code >= 300:
                continue
            txt = r.text.strip()
            if txt.startswith("http"):
                return txt
            j = r.json()  # tmpfiles: {"data": {"url": "https://tmpfiles.org/123/x.mp4"}}
            u = j.get("data", {}).get("url", "")
            if u:
                return u.replace("tmpfiles.org/", "tmpfiles.org/dl/", 1)
        except Exception as e:
            print(f"    · hosting temporal {url.split('/')[2]} falló: {e}")
    return None


def _fb_source_url(tok: str) -> str | None:
    """URL pública (CDN) del Reel recién publicado en Facebook."""
    if not LAST_FB_VIDEO_ID:
        return None
    for _ in range(24):  # hasta ~2 min mientras Facebook procesa
        r = requests.get(f"{G}/{LAST_FB_VIDEO_ID}", params={"fields": "source", "access_token": tok}, timeout=30).json()
        if r.get("source"):
            return r["source"]
        time.sleep(5)
    return None


def instagram_reel(video: Path, script: dict) -> str:
    last = None
    for intento in range(2):
        try:
            return _instagram_once(video, script)
        except Exception as e:
            last = e
            print(f"    · Instagram intento {intento + 1} falló: {str(e)[:200]}")
            time.sleep(30)
    raise RuntimeError(f"Instagram falló tras 2 intentos: {last}")


def _instagram_once(video: Path, script: dict) -> str:
    if not (config.META_PAGE_TOKEN and config.IG_USER_ID):
        raise RuntimeError("Faltan META_PAGE_TOKEN / IG_USER_ID")
    page_tok, ig = _page_token(), config.IG_USER_ID
    tok = config.META_PAGE_TOKEN if _IS_USER_TOKEN else page_tok  # Instagram acepta el token de usuario
    base = {"media_type": "REELS", "caption": _caption(script), "share_to_feed": "true", "access_token": tok}

    # 1) Subida directa del archivo (resumable) — desactivada por defecto: Meta la rechaza en esta cuenta
    try:
        if not os.getenv("IG_TRY_RESUMABLE"):
            raise RuntimeError("omitida")
        c = _check(requests.post(f"{G}/{ig}/media", data={**base, "upload_type": "resumable"}, timeout=60))
        cid = c["id"]
        uri = c.get("uri") or f"{RUP}/ig-api-upload/{config.META_GRAPH_VERSION}/{cid}"
        size = video.stat().st_size
        with open(video, "rb") as f:
            _check(requests.post(uri, headers={"Authorization": f"OAuth {tok}", "offset": "0",
                                               "file_size": str(size)}, data=f.read(), timeout=600))
        return _ig_wait_and_publish(ig, cid, tok)
    except Exception as e:
        print(f"    · Instagram: subida directa falló ({str(e)[:160]}); probando con enlace público")

    # 2) Alternativa: enlace público temporal (Instagram lo descarga)
    src = _temp_public_url(video)
    if src:
        print(f"    · Instagram: usando enlace temporal {src.split('/')[2]}")
    else:
        src = _fb_source_url(page_tok)
    if not src:
        raise RuntimeError("No se pudo obtener un enlace público del video para Instagram")
    c = _check(requests.post(f"{G}/{ig}/media", data={**base, "video_url": src}, timeout=60))
    return _ig_wait_and_publish(ig, c["id"], tok)


def facebook_reel(video: Path, script: dict) -> str:
    if not (config.META_PAGE_TOKEN and config.META_PAGE_ID):
        raise RuntimeError("Faltan META_PAGE_TOKEN / META_PAGE_ID")
    tok, page = _page_token(), config.META_PAGE_ID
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
    global LAST_FB_VIDEO_ID
    LAST_FB_VIDEO_ID = vid
    return f"facebook reel {vid}"
