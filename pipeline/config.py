"""Configuración central. Todo se lee de variables de entorno (archivo .env)."""
import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except ImportError:
    pass

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "output"
CACHE_DIR = ROOT / "cache"
ASSETS_DIR = ROOT / "assets"
HISTORY_FILE = ROOT / "history.json"

# --- Canal ---
CHANNEL_NAME = os.getenv("CHANNEL_NAME", "Archivo Extraño")
NICHE = os.getenv("NICHE", "curiosidades, misterios sin resolver, historia oscura y fenómenos inexplicables")
LANGUAGE = os.getenv("LANGUAGE", "español latinoamericano neutro")

# --- Claude (guiones) ---
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")

# --- Voz (edge-tts, gratis) ---
TTS_VOICE = os.getenv("TTS_VOICE", "es-MX-JorgeNeural")   # alternativas: es-ES-AlvaroNeural, es-CO-GonzaloNeural, es-MX-DaliaNeural
TTS_RATE = os.getenv("TTS_RATE", "+12%")                  # un poco más rápido retiene mejor en shorts
TTS_PITCH = os.getenv("TTS_PITCH", "-4Hz")

# --- Clips de stock ---
PEXELS_API_KEY = os.getenv("PEXELS_API_KEY", "")
PIXABAY_API_KEY = os.getenv("PIXABAY_API_KEY", "")

# --- Video ---
WIDTH, HEIGHT, FPS = 1080, 1920, 30
MAX_SECONDS = 59
FONT_FILE = os.getenv("FONT_FILE", str(ASSETS_DIR / "font.ttf"))
FONT_NAME = os.getenv("FONT_NAME", "DejaVu Sans")
MUSIC_DIR = ASSETS_DIR / "music"          # pon aquí mp3 libres de derechos; se elige uno al azar
MUSIC_VOLUME = float(os.getenv("MUSIC_VOLUME", "0.12"))

# --- Publicación ---
# YouTube
YT_CLIENT_SECRETS = os.getenv("YT_CLIENT_SECRETS", str(ROOT / "secrets" / "youtube_client_secret.json"))
YT_TOKEN_FILE = os.getenv("YT_TOKEN_FILE", str(ROOT / "secrets" / "youtube_token.json"))
YT_PRIVACY = os.getenv("YT_PRIVACY", "public")            # public | unlisted | private
# Meta (Instagram + Facebook)
META_GRAPH_VERSION = os.getenv("META_GRAPH_VERSION", "v24.0")
META_PAGE_ID = os.getenv("META_PAGE_ID", "")
META_PAGE_TOKEN = os.getenv("META_PAGE_TOKEN", "")        # token de página de larga duración
IG_USER_ID = os.getenv("IG_USER_ID", "")                  # id de la cuenta IG Business/Creator
# TikTok
TIKTOK_ACCESS_TOKEN = os.getenv("TIKTOK_ACCESS_TOKEN", "")
TIKTOK_MODE = os.getenv("TIKTOK_MODE", "inbox")           # inbox = borrador en la app | direct = publicar
TIKTOK_PRIVACY = os.getenv("TIKTOK_PRIVACY", "SELF_ONLY") # PUBLIC_TO_EVERYONE solo con app auditada

for d in (OUT_DIR, CACHE_DIR, ASSETS_DIR, MUSIC_DIR):
    d.mkdir(parents=True, exist_ok=True)
