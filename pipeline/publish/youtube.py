"""Sube el short a YouTube con la YouTube Data API v3 (OAuth)."""
from pathlib import Path

from .. import config

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def _creds():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    tok = Path(config.YT_TOKEN_FILE)
    if not tok.exists():
        raise RuntimeError("No hay token de YouTube. Ejecuta una vez: python -m pipeline.publish.youtube_auth")
    creds = Credentials.from_authorized_user_file(str(tok), SCOPES)
    if not creds.valid:
        creds.refresh(Request())
        tok.write_text(creds.to_json())
    return creds


def upload(video: Path, script: dict) -> str:
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    yt = build("youtube", "v3", credentials=_creds(), cache_discovery=False)
    title = script["title"][:90]
    if "#shorts" not in title.lower():
        title = (title[:91] + " #Shorts")[:100]
    body = {
        "snippet": {
            "title": title,
            "description": f"{script['description']}\n\n{' '.join(script['hashtags'])} #shorts",
            "tags": [h.lstrip("#") for h in script["hashtags"]] + ["shorts", "curiosidades", "misterio"],
            "categoryId": "27",  # Educación
            "defaultLanguage": "es",
            "defaultAudioLanguage": "es",
        },
        "status": {"privacyStatus": config.YT_PRIVACY, "selfDeclaredMadeForKids": False},
    }
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(str(video), mimetype="video/mp4", resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    return f"https://youtube.com/shorts/{resp['id']}"
