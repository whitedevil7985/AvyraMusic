# NoxMusic

Python Telegram group voice-chat music bot for Heroku and VPS.

NoxMusic is an independent implementation inspired by the feature set and workflows of YukkiMusic. It is not a line-for-line port.

## Current implementation

- YouTube search and URL resolution through yt-dlp.
- Optional HTTP music-provider fallback using `MUSIC_API_URL`.
- Group playback with per-chat queue isolation.
- Automatic next-track advancement on PyTgCalls stream-end events.
- Multiple assistant sessions with least-active selection and retry/failover.
- Queue commands: `/play`, `/fplay`, `/queue`, `/skip`, `/remove`, `/move`, `/clear`.
- Playback commands: `/pause`, `/resume`, `/stop`, `/end`, `/loop`, `/volume`, `/mute`, `/unmute`.
- Owner controls: `/addsudo`, `/delsudo`, `/addauth`, `/delauth`, `/maintenance`.
- Group controls: `/adminmode`, `/playmode`.
- MongoDB-backed sudo/auth lists and settings, with process-local fallback if MongoDB is not configured or unavailable.
- GitHub Actions test workflow, Dockerfile and Heroku Procfile.

## Setup

Requirements:
- Python 3.11+
- Telegram API ID and API hash
- Bot token
- At least one Pyrogram user session in `STRING_SESSIONS`
- FFmpeg and a working Telegram group voice chat
- MongoDB recommended for persistent settings and access lists

Copy `.env.example` to `.env` and set:

| Variable | Purpose |
|---|---|
| `API_ID`, `API_HASH` | Telegram application credentials |
| `BOT_TOKEN` | Bot account token |
| `OWNER_ID` | Numeric Telegram owner ID |
| `STRING_SESSIONS` | Comma-separated assistant user sessions |
| `MONGO_DB_URI`, `DB_NAME` | Optional persistent storage |
| `MUSIC_API_URL` | Optional fallback API returning JSON with a direct `url` field |
| `YOUTUBE_COOKIES` | Optional path to a YouTube cookies file |
| `LOG_LEVEL` | Logging level |

Never commit real bot tokens, API hashes, cookies or session strings.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m noxmusic
```

## Deployment

- **Heroku:** deploy the repository and enable the `worker` process from the Procfile.
- **VPS:** use the included Dockerfile. Ensure the host has network access to Telegram and FFmpeg is available.

## Important limitations

This repository is still under active development. Telegram replied-media streaming, video playback, seek/speed controls, broadcast, language packs, full YukkiMusic command parity and real Heroku/VPS runtime verification are not complete yet. PyTgCalls playback also requires a valid assistant session and a group voice chat that the assistant is allowed to join.

Run `pytest` before deployment. Do not assume a GitHub commit means the bot has been runtime-tested.
