from __future__ import annotations

import os
import logging
from urllib.parse import urlparse

import requests
from yt_dlp import YoutubeDL

from .config import YOUTUBE_COOKIES, MUSIC_API_URL
from .queue import Track

log = logging.getLogger("noxmusic.downloader")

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
            )
    except Exception as exc:
        log.warning("yt-dlp resolution failed: %s", exc)
        provider_track = _provider_track(query, requester_id, requester_name)
        if provider_track:
            return provider_track
        raise
