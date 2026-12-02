"""Optional AloneMusic-compatible multi-platform API client.

The adapter intentionally keeps API credentials in environment variables and
returns direct stream URLs; Telegram assistant accounts remain responsible only
for voice-chat playback.
"""
from __future__ import annotations

import logging
import re
from typing import Any
from urllib.parse import parse_qs, quote, urlparse

import requests
import yt_dlp

from ..config import MULTIPLATFORM_API_URL, MULTIPLATFORM_API_KEY
from ..core.queue import Track

log = logging.getLogger("avyramusic.multiplatform")

PLATFORM_PATTERNS = {
    "spotify": r"(?:open\.|music\.)?spotify\.com|spotify:",
    "apple_music": r"(?:music|itunes)\.apple\.com",
    "jiosaavn": r"(?:jiosaavn|saavn)\.com",
    "youtube": r"(?:youtube\.com|youtu\.be)",
    "soundcloud": r"soundcloud\.com",
    "instagram": r"(?:instagram\.com|instagr\.am)",
    "tiktok": r"(?:tiktok\.com|douyin\.com)",
    "twitter": r"(?:twitter\.com|x\.com)",
    "facebook": r"(?:facebook\.com|fb\.watch)",
    "deezer": r"deezer\.com",
    "gaana": r"gaana\.com",
    "resso": r"resso\.(?:com|link)",
    "bilibili": r"(?:bilibili\.com|b23\.tv)",
    "pinterest": r"pinterest\.com|pin\.it",
    "terabox": r"(?:terabox|1024tera)",
    "dailymotion": r"(?:dailymotion\.com|dai\.ly)",
    "tidal": r"tidal\.com",
    "reddit": r"reddit\.com",
    "snapchat": r"snapchat\.com",
    "twitch": r"twitch\.tv",
    "kick": r"kick\.com",
    "threads": r"threads\.net",
    "tumblr": r"tumblr\.com",
    "vimeo": r"vimeo\.com",
    "audiomack": r"audiomack\.com",
    "bandcamp": r"bandcamp\.com",
    "boomplay": r"boomplay\.com",
    "mixcloud": r"mixcloud\.com",
    "anghami": r"anghami\.com",
    "vk": r"vk\.com",
    "rumble": r"rumble\.com",
    "streamable": r"streamable\.com",
    "okru": r"ok\.ru",
    "coub": r"coub\.com",
}


def configured() -> bool:
    return bool(MULTIPLATFORM_API_URL)


def detect_platform(value: str) -> str:
    value = (value or "").strip()
    for name, pattern in PLATFORM_PATTERNS.items():
        if re.search(pattern, value, re.I):
            return name
    return "generic"


def is_supported_url(value: str) -> bool:
    parsed = urlparse((value or "").strip())
    return (
        value.strip().lower().startswith("spotify:")
        or (
            parsed.scheme in ("http", "https")
            and bool(parsed.netloc)
            and detect_platform(value) != "generic"
        )
    )


def _params(extra: dict[str, Any] | None = None) -> dict[str, Any]:
    result = dict(extra or {})
    if MULTIPLATFORM_API_KEY:
        result["api_key"] = MULTIPLATFORM_API_KEY
    return result


def _request(path: str, params: dict[str, Any], timeout: tuple[int, int] = (5, 18)) -> Any:
    if not configured():
        raise RuntimeError("Set MULTIPLATFORM_API_URL to enable multi-platform links.")
    response = requests.get(
        MULTIPLATFORM_API_URL + path,
        params=_params(params),
        timeout=timeout,
        headers={"User-Agent": "AvyraMusic/1.0"},
    )
    response.raise_for_status()
    try:
        return response.json()
    except ValueError:
        return None


def _mapping(data: Any) -> dict[str, Any]:
    if isinstance(data, dict):
        nested = data.get("data")
        if isinstance(nested, dict):
            data = {**data, **nested}
        result = data.get("result") or data.get("tracks") or data.get("items")
        if isinstance(result, list):
            first = next((item for item in result if isinstance(item, dict)), None)
            if first:
                return {**data, **first}
        elif isinstance(result, dict):
            return {**data, **result}
        return data
    if isinstance(data, list):
        return next((item for item in data if isinstance(item, dict)), {})
    return {}


def _duration_seconds(value: Any) -> int:
    if isinstance(value, (int, float)):
        return max(0, int(value))
    if not isinstance(value, str) or not value.strip():
        return 0
    try:
        total = 0
        for part in value.strip().split(":"):
            total = total * 60 + int(part)
        return max(0, total)
    except ValueError:
        return 0



def _youtube_duration(source: str) -> int:
    """Recover duration from a YouTube URL or a plain song search without downloading media."""
    source = str(source or "").strip()
    if not source:
        return 0
    is_youtube_url = detect_platform(source) == "youtube"
    # A plain /play song query is not a URL. Search YouTube for the matching
    # result so the Multi-platform API's missing duration cannot become zero.
    target = source if is_youtube_url else f"ytsearch1:{source}"
    options = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "extract_flat": False,
        "socket_timeout": 12,
        "noplaylist": True,
    }
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(target, download=False)
        if isinstance(info, dict):
            entries = info.get("entries")
            if isinstance(entries, list):
                info = next((entry for entry in entries if isinstance(entry, dict)), {})
            if isinstance(info, dict):
                duration = _duration_seconds(
                    info.get("duration") or info.get("duration_string")
                    or info.get("lengthSeconds") or info.get("length")
                )
                if duration > 0:
                    log.info(
                        "Recovered track duration from YouTube metadata: %ss (search=%s)",
                        duration,
                        not is_youtube_url,
                    )
                    return duration
    except Exception as exc:
        log.warning(
            "Could not fetch YouTube duration metadata for %r (%s)",
            source[:100],
            type(exc).__name__,
        )
    return 0

def _same_provider_origin(candidate: str) -> bool:
    """Only attach the provider API key to URLs on the configured API origin."""
    try:
        target = urlparse(candidate)
        base = urlparse(MULTIPLATFORM_API_URL)
        if target.username or target.password or not target.hostname or not base.hostname:
            return False

        target_scheme = target.scheme.lower()
        base_scheme = base.scheme.lower()
        if target_scheme != base_scheme or target.hostname.lower() != base.hostname.lower():
            return False

        target_port = target.port or (443 if target_scheme == "https" else 80)
        base_port = base.port or (443 if base_scheme == "https" else 80)
        return target_port == base_port
    except ValueError:
        return False


def stream_url(source: str, media_type: str = "audio", quality: int = 720) -> str:
    source = str(source or "").strip()
    if not source:
        raise ValueError("Multi-platform API did not return a media source.")

    if source.startswith("/"):
        url = MULTIPLATFORM_API_URL + source
        if MULTIPLATFORM_API_KEY and "api_key" not in parse_qs(urlparse(url).query):
            url += ("&" if "?" in url else "?") + "api_key=" + quote(MULTIPLATFORM_API_KEY)
        return url

    parsed = urlparse(source)
    if parsed.scheme in ("http", "https"):
        if _same_provider_origin(source):
            if MULTIPLATFORM_API_KEY and "api_key" not in parse_qs(parsed.query):
                source += ("&" if "?" in source else "?") + "api_key=" + quote(MULTIPLATFORM_API_KEY)
            return source
        if parsed.path.lower().endswith((".mp3", ".m4a", ".mp4", ".ogg", ".wav", ".flac", ".opus", ".m3u8")):
            return source
        return MULTIPLATFORM_API_URL + "/download?" + (
            "query=" + quote(source, safe="")
            + "&dl_type=" + media_type
            + ("&api_key=" + quote(MULTIPLATFORM_API_KEY) if MULTIPLATFORM_API_KEY else f"&quality={quality}")
        )

    if re.fullmatch(r"[A-Za-z0-9_-]{11}", source) and MULTIPLATFORM_API_KEY:
        extension = "mp4" if media_type == "video" else "mp3"
        return f"{MULTIPLATFORM_API_URL}/downloads/{quote(MULTIPLATFORM_API_KEY, safe='')}/{source}.{extension}"

    return MULTIPLATFORM_API_URL + "/download?" + (
        "query=" + quote(source, safe="")
        + "&dl_type=" + media_type
        + ("&api_key=" + quote(MULTIPLATFORM_API_KEY) if MULTIPLATFORM_API_KEY else f"&quality={quality}")
    )


def resolve_track(source: str, requester_id: int, requester_name: str, video: bool = False) -> Track:
    if not configured():
        raise RuntimeError("Multi-platform API is not configured.")
    platform = detect_platform(source)
    data: dict[str, Any] = {}
    errors: list[str] = []
    for endpoint, params in (
        ("/details", {"link": source}),
        ("/api/get", {"url": source}),
        ("/search", {"q": source, "limit": 1}),
    ):
        try:
            data = _mapping(_request(endpoint, params))
            if data.get("title") or data.get("download_url") or data.get("stream_url"):
                break
        except (requests.RequestException, RuntimeError, ValueError) as exc:
            errors.append(type(exc).__name__)
    if not data:
        raise RuntimeError(
            "The multi-platform provider could not resolve this link"
            + (f" ({', '.join(errors)})" if errors else "")
        )

    title = str(data.get("title") or data.get("name") or platform.replace("_", " ").title())
    duration = _duration_seconds(
        data.get("duration_seconds") or data.get("duration") or data.get("duration_string")
        or data.get("lengthSeconds") or data.get("length")
    )
    if duration <= 0 and platform in ("youtube", "generic"):
        metadata_source = (
            data.get("webpage_url") or data.get("link")
            or data.get("youtube_url") or data.get("video_url")
            or source
        )
        duration = _youtube_duration(str(metadata_source))
    webpage = str(data.get("webpage_url") or data.get("link") or data.get("youtube_url") or data.get("video_url") or source)
    raw_media = data.get("stream_url") or data.get("download_url") or data.get("direct_url")
    if not raw_media and isinstance(data.get("formats"), list):
        for item in data["formats"]:
            if isinstance(item, dict):
                raw_media = item.get("direct_url") or item.get("url")
                if raw_media:
                    break
    if not raw_media:
        raw_media = source
    media_type = "video" if video else "audio"
    direct = stream_url(str(raw_media), media_type=media_type)
    return Track(
        title=title,
        url=direct,
        duration=duration,
        requester_id=requester_id,
        requester_name=requester_name,
        webpage_url=webpage,
        is_video=video,
        source="Multi-platform API",
    )


def playlist_tracks(url: str, limit: int = 20) -> list[dict[str, str]]:
    if not configured():
        raise RuntimeError("Set MULTIPLATFORM_API_URL to enable playlist support.")
    data = _mapping(_request("/playlist", {"link": url, "limit": max(1, min(int(limit), 50))}, timeout=(5, 25)))
    items = data.get("tracks") or data.get("result") or []
    tracks: list[dict[str, str]] = []
    if not isinstance(items, list):
        return tracks
    for item in items[: max(1, min(int(limit), 50))]:
        if isinstance(item, str):
            title = item.strip()
            link = ""
        elif isinstance(item, dict):
            title = str(item.get("title") or item.get("name") or "").strip()
            artist = str(item.get("artist") or item.get("uploader") or "").strip()
            link = str(item.get("link") or item.get("url") or item.get("webpage_url") or "").strip()
            if title and artist and artist.lower() not in title.lower():
                title = f"{title} {artist}"
        else:
            continue
        if title or link:
            tracks.append({"title": title or link, "link": link})
    return tracks


def lyrics(query: str) -> dict[str, Any]:
    if not configured():
        raise RuntimeError("Set MULTIPLATFORM_API_URL to enable lyrics.")
    return _mapping(_request("/api/lyrics", {"q": query}, timeout=(4, 12)))


def mix(query: str, limit: int = 15) -> list[dict[str, Any]]:
    if not configured():
        return []
    data = _mapping(_request("/api/mix", {"query": query, "limit": max(1, min(int(limit), 30))}, timeout=(5, 18)))
    result = data.get("tracks") or data.get("result") or data.get("items") or []
    return [item for item in result if isinstance(item, dict)] if isinstance(result, list) else []


def is_playlist_url(value: str) -> bool:
    value = (value or "").strip()
    if not is_supported_url(value):
        return False
    if value.lower().startswith("spotify:"):
        return value.lower().startswith(("spotify:playlist:", "spotify:album:", "spotify:artist:"))
    parsed = urlparse(value)
    query = parse_qs(parsed.query)
    path = parsed.path.lower()
    return (
        "playlist" in path
        or "/album/" in path
        or "/artist/" in path
        or "list" in query
        or ("jiosaavn.com" in (parsed.hostname or "") and any(token in path for token in ("/featured/", "/album/", "/artist/")))
    )
