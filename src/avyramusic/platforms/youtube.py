from __future__ import annotations

import os
import logging
import mimetypes
import re
import tempfile
from pathlib import Path
from urllib.parse import urlparse

import requests
from yt_dlp import YoutubeDL

from ..config import YOUTUBE_COOKIES, MUSIC_API_URL
from ..core.queue import Track

log = logging.getLogger("avyramusic.downloader")

YDL_BASE = {
    "format": "bestaudio/best",
    "quiet": True,
    "no_warnings": True,
    "noplaylist": True,
    "default_search": "ytsearch",
    "source_address": "0.0.0.0",
    "socket_timeout": 12,
    "retries": 2,
    "extractor_retries": 1,
}
if YOUTUBE_COOKIES and os.path.isfile(YOUTUBE_COOKIES):
    YDL_BASE["cookiefile"] = YOUTUBE_COOKIES


def _provider_track(query: str, requester_id: int, requester_name: str) -> Track | None:
    if not MUSIC_API_URL:
        return None
    try:
        response = requests.get(MUSIC_API_URL, params={"q": query, "query": query}, timeout=(3, 10))
        response.raise_for_status()
        data = response.json()
        if isinstance(data, list):
            data = data[0] if data else {}
        if not isinstance(data, dict):
            return None
        stream_url = data.get("url") or data.get("stream_url") or data.get("audio")
        if not isinstance(stream_url, str) or urlparse(stream_url).scheme not in ("http", "https"):
            return None
        return Track(
            title=str(data.get("title") or query or "Unknown title"),
            url=stream_url,
            duration=int(data.get("duration") or 0),
            requester_id=requester_id,
            requester_name=requester_name,
            webpage_url=str(data.get("webpage_url") or data.get("source") or query),
        )
    except (requests.RequestException, ValueError, TypeError, KeyError):
        log.exception("Configured music API failed; trying yt-dlp")
        return None



def resolve_telegram_audio(client, message, requester_id: int, requester_name: str) -> Track:
    """Download replied Telegram audio to a temporary file for local playback."""
    media = message.audio or message.voice or message.document
    if media is None:
        raise ValueError("Reply to an audio, voice, or audio document.")
    mime_type = getattr(media, "mime_type", None) or ""
    if message.document and not mime_type.startswith("audio/"):
        raise ValueError("The replied document is not an audio file.")
    size = int(getattr(media, "file_size", 0) or 0)
    if size > 20 * 1024 * 1024:
        raise ValueError("Telegram bot audio downloads are limited to 20 MiB.")
    suffix = Path(getattr(media, "file_name", None) or "").suffix.lower()
    if not re.fullmatch(r"\.[a-z0-9]{1,8}", suffix or ""):
        suffix = mimetypes.guess_extension(mime_type) or ".audio"
    directory = tempfile.mkdtemp(prefix="avyramusic-")
    target = os.path.join(directory, "telegram-track" + suffix)
    try:
        downloaded = client.download_media(message, file_name=target)
        if not downloaded or not os.path.isfile(downloaded):
            raise RuntimeError("Telegram did not return a downloaded audio file.")
        return Track(
            title=getattr(media, "file_name", None) or "Telegram audio",
            url=downloaded,
            duration=int(getattr(media, "duration", 0) or 0),
            requester_id=requester_id,
            requester_name=requester_name,
            webpage_url="telegram://replied-media",
            cleanup_path=downloaded,
        )
    except Exception:
        try:
            if os.path.exists(target):
                os.remove(target)
            os.rmdir(directory)
        except OSError:
            pass
        raise


def resolve_track(query: str, requester_id: int, requester_name: str) -> Track:
    """Resolve via yt-dlp first, then use the optional HTTP provider as fallback."""
    try:
        with YoutubeDL(dict(YDL_BASE)) as ydl:
            info = ydl.extract_info(query, download=False)
            if info and "entries" in info:
                info = next((entry for entry in info["entries"] if entry), None)
            if not info:
                raise ValueError("No playable result was found.")
            formats = info.get("requested_formats") or []
            stream_url = info.get("url") or (formats[0].get("url") if formats else None)
            if not stream_url:
                raise ValueError("The source did not return an audio stream.")
            return Track(
                title=info.get("title") or "Unknown title",
                url=stream_url,
                duration=int(info.get("duration") or 0),
                requester_id=requester_id,
                requester_name=requester_name,
                webpage_url=info.get("webpage_url") or query,
                headers=info.get("http_headers") if isinstance(info.get("http_headers"), dict) else None,
            )
    except Exception as exc:
        log.warning("yt-dlp resolution failed: %s", exc)
        provider_track = _provider_track(query, requester_id, requester_name)
        if provider_track:
            return provider_track
        raise

def resolve_video_track(query: str, requester_id: int, requester_name: str) -> Track:
    """Resolve a video-capable URL (up to 720p) for PyTgCalls."""
    options = dict(YDL_BASE)
    options["format"] = "best[height<=720][ext=mp4]/best[height<=720]/best"
    with YoutubeDL(options) as ydl:
        info = ydl.extract_info(query, download=False)
        if info and "entries" in info:
            info = next((entry for entry in info["entries"] if entry), None)
        if not info:
            raise ValueError("No playable video result was found.")
        stream_url = info.get("url")
        if not stream_url:
            formats = info.get("requested_formats") or []
            stream_url = formats[0].get("url") if formats else None
        if not stream_url:
            raise ValueError("The source did not return a video stream.")
        return Track(
            title=info.get("title") or "Unknown video",
            url=stream_url,
            duration=int(info.get("duration") or 0),
            requester_id=requester_id,
            requester_name=requester_name,
            webpage_url=info.get("webpage_url") or query,
            is_video=True,
            headers=info.get("http_headers") if isinstance(info.get("http_headers"), dict) else None,
        )
