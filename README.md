<div align="center">

# 🎧 AvyraMusic

### A feature-rich Telegram group voice-chat music bot

**Fast • Modular • Multi-Assistant • Heroku & VPS Ready**

<p>
  <a href="https://github.com/whitedevil7985/AvyraMusic">
    <img src="https://img.shields.io/badge/GitHub-AvyraMusic-181717?style=for-the-badge&logo=github" alt="GitHub">
  </a>
  <a href="https://www.python.org/">
    <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.11+">
  </a>
  <a href="https://www.heroku.com/">
    <img src="https://img.shields.io/badge/Deploy-Heroku-430098?style=for-the-badge&logo=heroku&logoColor=white" alt="Heroku">
  </a>
  <a href="https://www.docker.com/">
    <img src="https://img.shields.io/badge/Deploy-Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white" alt="Docker">
  </a>
</p>

<p>
  <a href="#-features">Features</a> •
  <a href="#-project-structure">Structure</a> •
  <a href="#-configuration">Configuration</a> •
  <a href="#-deployment">Deployment</a> •
  <a href="#-developer--owner">Developer</a>
</p>

</div>

---

## ✨ About

**AvyraMusic** is a modular Python music bot for Telegram group voice chats. It is designed for queue-based playback, multiple assistant accounts, and deployment on **Heroku** or your own **VPS**.

AvyraMusic is an independent project inspired by the feature set and workflows of YukkiMusic. It is not a line-for-line port.

## 🚀 Features

| Feature | Details |
|---|---|
| 🎵 Music playback | YouTube audio via Ananya API; optional multi-platform provider |
| 🎬 Video and live | Video playback plus direct HLS/MPD and supported audio/video stream URLs |
| 🤖 Multi-assistant | Multiple user sessions, load-aware assistant selection and retry/failover |
| 📋 Queue manager | Add, view, remove, move, clear, shuffle, Play Now, per-item queue buttons and repeat modes |
| 🗳 Community controls | Configurable member vote-skip from the Now Playing card |
| 📩 Telegram media | Play replied audio, voice and audio documents |
| 📢 Broadcast | Owner-only broadcast to users, served groups, or both |
| 🌐 Platforms | Optional API adapter for Spotify, Apple Music, JioSaavn, SoundCloud and supported link types |
| 🎤 Lyrics | Optional provider-backed lyrics lookup |
| ⚙️ Group settings | Interactive admin-mode, play-mode, language and vote-skip panel |
| 🌍 Languages | English, Hindi, Bengali, Urdu, Spanish and French common-response packs |
| 🛡️ Moderation | Owner/sudo global block and unblock controls |
| 🧰 Diagnostics | Telegram latency, process/runtime and disk reports; owner restart |
| 💾 Database | MongoDB-backed settings, access and global block lists; memory fallback |

### 🎛️ Commands

<details>
<summary><b>🎶 Music & queue</b></summary>

- `/play` — Search and play a track
- `/fplay` — Force play (admin/authorized)
- `/vplay` and `/fvplay` — Video playback
- `/live https://…m3u8` — Play a direct live/HLS stream URL
- `/queue` — View queue with Play Now and Remove buttons
- `/skip [count]` — Skip current or multiple queued tracks
- `/remove [position]`, `/move [from] [to]`, `/clear`
- `/shuffle` — Shuffle upcoming tracks
- `/lyrics [query]` — Fetch provider-backed lyrics

</details>

<details>
<summary><b>⏯️ Playback controls</b></summary>

`/pause` · `/resume` · `/stop` · `/repeat off|track|queue` · `/seek` · `/seekback` · `/time` · `/speed` · `/volume` · `/mute` · `/unmute`

</details>

<details>
<summary><b>⚙️ Group, owner and sudo</b></summary>

- Group: `/settings`, `/adminmode`, `/playmode`, `/lang en|hi|bn|ur|es|fr`, `/channelplay`, `/voteskip [2-10|off]`, `/auth`, `/unauth`, `/authlist`
- Owner/sudo: `/stats`, `/ac`, `/activevc`, `/gban`, `/ungban`, `/gbanlist`
- Owner/sudo diagnostics: `/sysinfo`, `/disk`, `/health`, `/latency`
- Owner only: `/addsudo`, `/delsudo`, `/broadcast [users|groups|both]`, `/maintenance`, `/restart`

</details>

<details>
<summary><b>⌨️ Inline shortcuts</b></summary>

Enable inline mode for the bot with `@BotFather` using `/setinline`. Then use `@YourBotUsername` in a chat to insert quick music and playback commands. Inline mode is a command shortcut; the bot still needs permission to play in the selected group's voice chat.

</details>

> AvyraMusic intentionally does **not** auto-end a voice chat when nobody is listening and does **not** auto-leave assistants from groups. Stopping playback disconnects the voice call only; assistant group membership is retained.
## 🧩 Project structure

The codebase follows a feature-based Python package layout to keep the bot maintainable and easy to extend.

```text
AvyraMusic/
├── .github/workflows/       # CI checks
├── src/avyramusic/
│   ├── core/                # Runtime, assistant manager and queue engine
│   ├── database/            # MongoDB storage and fallback backend
│   ├── platforms/           # YouTube and media-source resolvers
│   ├── plugins/             # General, music, playback, admin and owner commands
│   ├── utils/               # Translations, time and environment helpers
│   ├── config.py            # Environment configuration
│   ├── main.py              # Application bootstrap and plugin loading
│   └── __main__.py          # python -m avyramusic entry point
├── tests/                   # Automated tests
├── .env.example             # Environment variable template
├── Dockerfile               # Docker image for Heroku and VPS
├── heroku.yml               # Heroku Docker build and worker process
├── app.json                 # Heroku app setup and Config Vars
├── Procfile                 # Buildpack-based Heroku worker fallback
├── pyproject.toml           # Python build and test configuration
├── setup.py                 # Package installation metadata
└── requirements.txt         # Runtime dependencies
```

## ⚙️ Configuration

**Requirements**
- Python 3.11+
- Telegram API ID and API hash
- Telegram bot token
- At least one valid Kurigram user session for voice-chat playback
- FFmpeg and a group voice chat the assistant can join
- MongoDB (recommended for persistent settings and access lists)

Copy `.env.example` to `.env` and configure the variables:

| Variable | Purpose |
|---|---|
| `API_ID`, `API_HASH` | Telegram application credentials |
| `BOT_TOKEN` | Telegram bot token |
| `OWNER_ID` | Owner's numeric Telegram ID |
| `LOGGER_ID` | Optional Telegram group/channel ID for bot and assistant startup notifications |
| `SESSION`, `SESSION1`, `SESSION2`, ... | One assistant user session per variable |
| `MONGO_DB_URI`, `DB_NAME` | Optional MongoDB connection and database |
| `ANANYA_API_URL`, `ANANYA_API_KEY` | Ananya API for YouTube audio/video downloads |
| `MULTIPLATFORM_API_URL`, `MULTIPLATFORM_API_KEY` | Optional AloneMusic-compatible API for supported non-YouTube links, playlists and lyrics |
| `MUSIC_API_URL` | Optional direct-stream provider, tried before yt-dlp |
| `YOUTUBE_COOKIES` | Optional YouTube cookies file path for VPS/local deployments |
| `YOUTUBE_COOKIES_CONTENT` | Optional Netscape-format YouTube cookies content for Heroku Config Vars; keep private and rotate if exposed |
| `LOG_LEVEL` | Logging verbosity |

### 🤖 Multiple assistants — simple ENV setup

Add each assistant account as a separate environment variable:

```env
SESSION=your_first_session
SESSION1=your_second_session
SESSION2=your_third_session
SESSION3=your_fourth_session
```

AvyraMusic automatically reads `SESSION` first, then numbered variables in numeric order. Empty values are ignored, gaps are allowed, and duplicate session strings are skipped. You only need to add as many assistant accounts as you want to use — **no comma-separated session list is needed**.

> [!IMPORTANT]
> Every session must belong to a different Telegram user account. Keep session strings, bot tokens, API hashes and cookies private. Never commit real credentials to GitHub.

## 💻 Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m avyramusic
```

## ☁️ Deployment

### Heroku (Docker)
1. Create a Heroku app and set its stack to **container** (or use the app manifest when provisioning).
2. Deploy the `main` branch; Heroku reads `heroku.yml` and builds the `worker` image from `Dockerfile`.
3. Set the required Config Vars in **Settings → Config Vars**: `API_ID`, `API_HASH`, `BOT_TOKEN`, `OWNER_ID`, and `SESSION`. Set `LOGGER_ID` to your Telegram logger group/channel ID to receive bot and assistant startup notifications.
4. Add more assistant sessions as `SESSION1`, `SESSION2`, `SESSION3`, and so on. Optional MongoDB, Ananya API URL/key, and music API settings can also be added there.
5. Scale the `worker` process to `1` or more as needed. A worker dyno is a paid Heroku resource, so choose a plan that suits your budget.

> **Note:** For Docker deployments, `heroku.yml` controls the build and run process; the `Procfile` remains as a fallback for buildpack-based deployments.

### VPS / Docker
1. Clone the repository on your VPS.
2. Configure the same environment variables.
3. Build and run the included Dockerfile.
4. Make sure FFmpeg is installed and the server can connect to Telegram.

## 🧪 Tests

Run the automated test suite before deploying:

```bash
pip install -r requirements.txt
pip install -e . pytest
python -m compileall -q src/avyramusic tests
PYTHONPATH=src API_ID=123456 API_HASH=0123456789abcdef0123456789abcdef BOT_TOKEN=123456:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghi OWNER_ID=123456789 python -c "import avyramusic.main"
python -m pytest -q
```

## ⚠️ Development status

AvyraMusic is under active development. GitHub CI tests verify code-level behavior, but they do not replace a live Telegram group voice-chat test. In particular, verify audio/video streaming and assistant failover in your own test group before production use. Video speed changes are not supported; seek and seek-back restart the current source at the requested timestamp using FFmpeg.

---

## 👨‍💻 Developer / Owner

<div align="center">

### Made with ❤️ by the AvyraMusic developer

<a href="https://t.me/Vyraenix">
  <img src="https://img.shields.io/badge/Telegram-Contact%20Developer-2CA5E0?style=for-the-badge&logo=telegram&logoColor=white" alt="Contact Developer on Telegram">
</a>

**[Open Telegram Profile →](https://t.me/Vyraenix)**

</div>

---

<div align="center">

**⭐ If you find AvyraMusic useful, consider giving this repository a star!**

<sub>© AvyraMusic • Open-source project</sub>

</div>
