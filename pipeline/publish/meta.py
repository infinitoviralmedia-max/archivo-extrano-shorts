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
_PUBLIC_URL = None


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


def _is_mp4_url(url: str) -> bool:
    """Comprueba que el enlace entrega el MP4 real (no una página HTML)."""
    try:
        r = requests.get(url, headers={"Range": "bytes=0-31"}, timeout=30, allow_redirects=True)
        ok = r.status_code in (200, 206) and b"ftyp" in r.content[:32]
        print(f"    · verificación {url.split('/')[2]}: {r.status_code} {r.headers.get('content-type')} mp4={ok}")
        return ok
    except Exception as e:
        print(f"    · verificación {url.split('/')[2]} falló: {e}")
        return False


def _upload_litterbox(f):
    r = requests.post("https://litterbox.catbox.moe/resources/internals/api.php",
                      data={"reqtype": "fileupload", "time": "12h"}, files={"fileToUpload": f}, timeout=(15, 180))
    return r.text.strip() if r.ok and r.text.strip().startswith("http") else None


def _upload_catbox(f):
    r = requests.post("https://catbox.moe/user/api.php", data={"reqtype": "fileupload"},
                      files={"fileToUpload": f}, timeout=(15, 180))
    return r.text.strip() if r.ok and r.text.strip().startswith("http") else None


def _upload_uguu(f):
    r = requests.post("https://uguu.se/upload", files={"files[]": f}, timeout=(15, 180))
    return r.json()["files"][0]["url"] if r.ok else None


def _upload_tmpfiles(f):
    r = requests.post("https://tmpfiles.org/api/v1/upload", files={"file": f}, timeout=(15, 180))
    u = r.json().get("data", {}).get("url", "") if r.ok else ""
    return u.replace("http://", "https://").replace("tmpfiles.org/", "tmpfiles.org/dl/", 1) if u else None


HOSTS = [("litterbox", _upload_litterbox), ("uguu", _upload_uguu), ("catbox", _upload_catbox), ("tmpfiles", _upload_tmpfiles)]


def _github_pages_url(video: Path) -> str | None:
    """Publica el MP4 en la rama gh-pages del repo (GitHub Pages) y espera a que esté disponible."""
    repo = os.getenv("GITHUB_REPOSITORY")
    if not repo:
        return None
    import subprocess, shutil, tempfile
    owner, name = repo.split("/")
    root = Path(os.getenv("GITHUB_WORKSPACE", "."))
    header = subprocess.run(["git", "-C", str(root), "config", "--get", "http.https://github.com/.extraheader"],
                            capture_output=True, text=True).stdout.strip()
    d = Path(tempfile.mkdtemp())
    (d / "v").mkdir()
    shutil.copy(video, d / "v" / video.name)
    (d / ".nojekyll").write_text("")
    (d / "index.html").write_text("<!doctype html><title>Archivo Extraño</title>")
    for extra in (root / "pages").glob("*.html"):  # callback/terms/privacy deben seguir publicados
        shutil.copy(extra, d / extra.name)
    g = ["git", "-C", str(d), "-c", "user.name=shorts-bot", "-c", "user.email=bot@users.noreply.github.com"]
    if header:
        g += ["-c", f"http.https://github.com/.extraheader={header}"]
    subprocess.run(g + ["init", "-q", "-b", "gh-pages"], check=True)
    subprocess.run(g + ["add", "-A"], check=True)
    subprocess.run(g + ["commit", "-qm", "video"], check=True)
    subprocess.run(g + ["push", "-q", "-f", f"https://github.com/{repo}.git", "gh-pages"], check=True)
    url = f"https://{owner.lower()}.github.io/{name}/v/{video.name}"
    print(f"    · GitHub Pages: esperando {url}")
    for _ in range(30):  # hasta ~10 min mientras Pages publica
        time.sleep(20)
        if _is_mp4_url(url):
            return url
    return None


def _temp_public_url(video: Path) -> str | None:
    """Enlace público directo al MP4: primero GitHub Pages, luego hostings temporales."""
    try:
        u = _github_pages_url(video)
        if u:
            return u
    except Exception as e:
        print(f"    · GitHub Pages falló: {str(e)[:200]}")
    for name, fn in HOSTS:
        try:
            with open(video, "rb") as fh:
                url = fn((video.name, fh, "video/mp4"))
            print(f"    · hosting {name}: {url or 'sin URL'}")
            if url and _is_mp4_url(url):
                return url
        except Exception as e:
            print(f"    · hosting {name} falló: {str(e)[:150]}")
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
    global _PUBLIC_URL
    src = _PUBLIC_URL or _temp_public_url(video)
    _PUBLIC_URL = src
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
