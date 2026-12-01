import os
from dotenv import load_dotenv

load_dotenv()

def _int(name: str, default: int = 0) -> int:
    value = os.getenv(name, "").strip()
    return int(value) if value else default

API_ID = _int("API_ID")
API_HASH = os.getenv("API_HASH", "").strip()
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
OWNER_ID = _int("OWNER_ID")
MONGO_DB_URI = os.getenv("MONGO_DB_URI", "").strip()
DB_NAME = os.getenv("DB_NAME", "noxmusic").strip()
STRING_SESSIONS = [s.strip() for s in os.getenv("STRING_SESSIONS", "").split(",") if s.strip()]
MUSIC_API_URL = os.getenv("MUSIC_API_URL", "").strip()
YOUTUBE_COOKIES = os.getenv("YOUTUBE_COOKIES", "").strip()
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

if not API_ID or not API_HASH or not BOT_TOKEN:
    raise RuntimeError("API_ID, API_HASH and BOT_TOKEN are required. Check your environment variables.")
