from __future__ import annotations
import os
from yt_dlp import YoutubeDL
from .config import YOUTUBE_COOKIES
from .queue import Track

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

def resolve_track(query: str, requester_id: int, requester_name: str) -> Track:
    """Resolve a search or URL to a short-lived direct audio stream URL."""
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
