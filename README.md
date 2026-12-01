# NoxMusic

Python Telegram group voice-chat music bot for Heroku and VPS.

NoxMusic is an independent implementation inspired by the feature set and workflows of YukkiMusic. It is not a line-for-line port.

## Current implementation

- YouTube audio search and URL resolution through yt-dlp.
- Video-capable YouTube playback through `/vplay` and `/fvplay` using PyTgCalls `MediaStream` (must be runtime-tested in a real group call).
- Optional HTTP music-provider fallback using `MUSIC_API_URL`.
- Group playback with per-chat queue isolation.
- Automatic next-track advancement on PyTgCalls stream-end events.
- Multiple assistant sessions with least-active selection and retry/failover.
- Queue commands: `/play`, `/fplay` (admin-only force play; replaces current playback and clears pending queue), `/vplay`, `/fvplay`, `/queue`, `/skip`, `/remove`, `/move`, `/clear`.
- Utility commands: `/help`, `/id`, `/ping`, `/stats`.
- Replied Telegram audio/voice/audio-document playback with temporary-file cleanup.
- Owner-only `/broadcast` to users who have previously started the bot; supports text and copying a replied message or media.
- `/lang en|hi` switches the group response language between English and Hindi for the translated command responses.
- Playback commands: `/pause`, `/resume`, `/stop`, `/end`, `/loop`, `/seek`, `/seekback`, `/time`, `/speed`, `/volume`, `/mute`, `/unmute`.
- Owner controls: `/addsudo`, `/delsudo`, `/addauth`, `/delauth`, `/maintenance`.
- Group controls: `/adminmode`, `/playmode`.
- MongoDB-backed sudo/auth lists, settings and registered private users, with process-local fallback if MongoDB is not configured or unavailable.
- GitHub Actions test workflow, Dockerfile and Heroku Procfile.

## Project structure

```text
NoxMusic/
├── .github/workflows/       # CI checks
├── src/noxmusic/            # Python application package
│   ├── __init__.py
│   ├── __main__.py           # python -m noxmusic entry point
│   ├── main.py               # Telegram handlers and startup
│   ├── config.py             # Environment configuration
│   ├── downloader.py         # Track and media resolution
│   ├── i18n.py               # Response translations
│   ├── playback.py           # PyTgCalls assistant manager
│   ├── queue.py              # Per-chat track queues
│   ├── storage.py             # MongoDB and fallback storage
│   └── timeutils.py           # Playback time helpers
├── tests/                    # Automated tests
├── .env.example              # Environment template
├── Dockerfile                # VPS/container image
├── Procfile                  # Heroku worker process
├── pyproject.toml            # Python build and test configuration
├── setup.py                  # Package installation metadata
└── requirements.txt          # Runtime dependencies
```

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

This repository is still under active development. Telegram video streaming behavior and real Heroku/VPS runtime verification still require a live group voice-chat test. Seek and seek-back restart the current source at the requested timestamp using FFmpeg; speed control supports audio tracks from 0.5x to 2x. Video-track speed changes are not supported. PyTgCalls playback also requires a valid assistant session and a group voice chat that the assistant is allowed to join.

Run `pytest` before deployment. Do not assume a GitHub commit means the bot has been runtime-tested.
