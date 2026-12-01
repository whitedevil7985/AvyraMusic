# NoxMusic

A Python Telegram group voice-chat music bot for Heroku and VPS.

> Status: active development. This is an independent Python implementation inspired by the feature set and workflows of YukkiMusic, not a line-for-line port.

## Planned modules

- Playback: audio/video play, force play, queue, pause/resume, skip, seek, stop, loop, speed, volume, mute/unmute, remove/move/clear.
- Sources: YouTube search/URL, Telegram media, configurable HTTP provider with fallback.
- Multi-assistant: configured user sessions, health checks, automatic assistant selection, per-chat isolation.
- Access: owner, sudo, authorized users, admin checks, maintenance and broadcast controls.
- UX: Now Playing cards, inline controls, queue display and language/settings.
- Storage: MongoDB-backed settings and access lists; per-chat queue state with safe locks.
- Deploy: Heroku worker and Docker/VPS service.

## Requirements

- Python 3.11+
- Telegram bot token and API ID/hash
- At least one assistant user session for voice-chat streaming
- MongoDB (recommended for persistent settings)
- FFmpeg

## Configuration

Copy `.env.example` to `.env` and fill in the values. Never commit real tokens or session strings.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m noxmusic
```

## Deployment

- Heroku: deploy the repository and run the `worker` process.
- VPS: use the included Dockerfile or systemd unit.

## Development notes

The voice-call adapter is isolated from queue and command logic so the PyTgCalls integration can be tested independently. Provider/network failures must not block Telegram command handlers. Queue operations are per chat and serialized to prevent concurrent skip/play races.

## License

The project license will be finalized with the complete implementation. Third-party dependencies retain their own licenses.
