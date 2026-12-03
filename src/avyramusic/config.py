import os
import tempfile
from dotenv import load_dotenv

from .utils.env import load_assistant_sessions

load_dotenv()

def _int(name: str, default: int = 0) -> int:
    value = os.getenv(name, "").strip()
    return int(value) if value else default

API_ID = _int("API_ID")
API_HASH = os.getenv("API_HASH", "").strip()
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
OWNER_ID = _int("OWNER_ID")
OWNER_USERNAME = os.getenv("OWNER_USERNAME", "Noxairex").strip().lstrip("@")
LOGGER_ID = _int("LOGGER_ID")
MONGO_DB_URI = os.getenv("MONGO_DB_URI", "").strip()
DB_NAME = os.getenv("DB_NAME", "avyramusic").strip()
ASSISTANT_SESSIONS = load_assistant_sessions()
MUSIC_API_URL = os.getenv("MUSIC_API_URL", "").strip()
# Optional AloneMusic-compatible API for Spotify, Apple Music, Saavn, SoundCloud, etc.
MULTIPLATFORM_API_URL = (os.getenv("MULTIPLATFORM_API_URL", "") or os.getenv("API_URL", "") or os.getenv("ALONE_API_URL", "") or os.getenv("RITESH_API_URL", "")).strip().rstrip("/")
MULTIPLATFORM_API_KEY = (os.getenv("MULTIPLATFORM_API_KEY", "") or os.getenv("API_KEY", "") or os.getenv("ALONE_API_KEY", "") or os.getenv("RITESH_API_KEY", "")).strip()
ANANYA_API_URL = os.getenv("ANANYA_API_URL", "https://ananyaxmusic-h-2fcc6ccbfb4f.herokuapp.com").strip().rstrip("/")
ANANYA_API_KEY = os.getenv("ANANYA_API_KEY", "").strip()
YOUTUBE_COOKIES = os.getenv("YOUTUBE_COOKIES", "").strip()
YOUTUBE_COOKIES_CONTENT = os.getenv("YOUTUBE_COOKIES_CONTENT", "").strip()
if YOUTUBE_COOKIES_CONTENT:
    # Heroku has an ephemeral filesystem, so allow a private Netscape cookie
    # export to be supplied directly as a Config Var.
    cookie_file = tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", prefix="avyra-youtube-", suffix=".cookies", delete=False
    )
    cookie_file.write(YOUTUBE_COOKIES_CONTENT.replace("\\n", "\n"))
    cookie_file.flush()
    cookie_file.close()
    YOUTUBE_COOKIES = cookie_file.name
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
START_IMAGE = os.getenv("START_IMAGE", "").strip() or "https://files.catbox.moe/qri2mb.jpg"
UPDATES_CHANNEL = os.getenv("UPDATES_CHANNEL", "https://t.me/AvyraUpdates").strip()
SUPPORT_GROUP = os.getenv("SUPPORT_GROUP", "https://t.me/AvyraNetwork").strip()

if not API_ID or not API_HASH or not BOT_TOKEN:
    raise RuntimeError("API_ID, API_HASH and BOT_TOKEN are required. Check your environment variables.")
