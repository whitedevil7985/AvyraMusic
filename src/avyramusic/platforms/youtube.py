from __future__ import annotations

import os
import logging
import mimetypes
import re
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import requests
from yt_dlp import YoutubeDL

from ..config import YOUTUBE_COOKIES, MUSIC_API_URL, ANANYA_API_URL, ANANYA_API_KEY, FALLEN_API_URL, FALLEN_API_KEY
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




def _download_ananya_track(video_id, query, title, duration, requester_id, requester_name, video=False):
    """Download MP3/MP4 via Ananya; return None so yt-dlp can take over on failure."""
    if not ANANYA_API_KEY or not video_id:
        return None
    media_type = "video" if video else "audio"
    suffix = ".mp4" if video else ".mp3"
    directory = tempfile.mkdtemp(prefix="avyramusic-ananya-")
    target = os.path.join(directory, video_id + suffix)
    keep_file = False
    try:
        response = requests.get(
            ANANYA_API_URL + "/download",
            params={"url": video_id, "type": media_type, "api_key": ANANYA_API_KEY},
            stream=True,
            timeout=(10, 600 if video else 300),
        )
        try:
            if response.status_code != 200:
                log.warning("Ananya %s API returned HTTP %s; falling back to yt-dlp", media_type, response.status_code)
                return None
            content_type = (response.headers.get("Content-Type") or "").lower()
            if "json" in content_type or "text/html" in content_type:
                log.warning("Ananya %s API returned a non-media response; falling back to yt-dlp", media_type)
                return None
            written = 0
            with open(target, "wb") as output:
                for chunk in response.iter_content(chunk_size=262144):
                    if chunk:
                        output.write(chunk)
                        written += len(chunk)
            if not written:
                log.warning("Ananya %s API returned an empty file; falling back to yt-dlp", media_type)
                return None
        finally:
            response.close()
        keep_file = True
        return Track(
            title=title or query or "Unknown title",
            url=target,
            duration=duration,
            requester_id=requester_id,
            requester_name=requester_name,
            webpage_url=query,
            cleanup_path=target,
            is_video=video,
        )
    except requests.RequestException as exc:
        # Do not log exception text: it may contain the API key query parameter.
        log.warning("Ananya %s API request failed (%s); falling back to yt-dlp", media_type, type(exc).__name__)
        return None
    except OSError:
        log.exception("Could not save Ananya %s media; falling back to yt-dlp", media_type)
        return None
    finally:
        if not keep_file:
            try:
                if os.path.exists(target):
                    os.remove(target)
                os.rmdir(directory)
            except OSError:
                pass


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


def _youtube_video_id(query: str) -> str | None:
    """Extract a video ID from common YouTube URL formats without contacting YouTube."""
    try:
        parsed = urlparse(query.strip())
        host = (parsed.hostname or "").lower()
        if host in {"youtu.be", "www.youtu.be"}:
            candidate = parsed.path.strip("/").split("/")[0]
        elif host.endswith("youtube.com") or host.endswith("youtube-nocookie.com"):
            if parsed.path == "/watch":
                candidate = parse_qs(parsed.query).get("v", [""])[0]
            else:
                parts = [part for part in parsed.path.split("/") if part]
                candidate = parts[1] if len(parts) >= 2 and parts[0] in {"shorts", "embed", "live", "v"} else ""
        else:
            return None
        return candidate if re.fullmatch(r"[A-Za-z0-9_-]{11}", candidate or "") else None
    except (TypeError, ValueError):
        return None


# YouTube InnerTube search flow adapted from the approach used by YukkiMusic.
# This obtains metadata/video IDs; the configured media APIs handle downloading.
_INNERTUBE_KEY = "AIzaSyBOti4mM-6x9WDnZIjIeyEU21OpBXqWBgw"
_INNERTUBE_VERSION = "2.20250101.01.00"
YOUTUBE_SEARCH_INSTANCES = (
    "https://invidious.tiekoetter.com",
    "https://invidious.nerdvpn.de",
    "https://inv.nadeko.net",
)


def _node_text(node) -> str:
    if isinstance(node, str):
        return node
    if isinstance(node, dict):
        if isinstance(node.get("simpleText"), str):
            return node["simpleText"]
        if isinstance(node.get("text"), str):
            return node["text"]
        runs = node.get("runs")
        if isinstance(runs, list):
            return "".join(str(part.get("text") or "") for part in runs if isinstance(part, dict))
    return ""


def _duration_seconds(value: str) -> int:
    try:
        parts = [int(part) for part in value.strip().split(":")]
        total = 0
        for part in parts:
            total = total * 60 + part
        return total
    except (TypeError, ValueError):
        return 0


def _search_innertube_video(query: str) -> dict | None:
    payload = {
        "context": {"client": {
            "clientName": "WEB",
            "clientVersion": _INNERTUBE_VERSION,
            "hl": "en-IN",
            "gl": "IN",
        }},
        "query": query,
        "params": "CAASAhAB",
    }
    try:
        response = requests.post(
            "https://m.youtube.com/youtubei/v1/search",
            params={"key": _INNERTUBE_KEY},
            json=payload,
            headers={
                "Content-Type": "application/json",
                "User-Agent": "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/122.0.0.0 Mobile Safari/537.36",
            },
            timeout=(5, 12),
        )
        response.raise_for_status()
        data = response.json()
    except (requests.RequestException, ValueError) as exc:
        log.warning("YouTube InnerTube search failed (%s)", type(exc).__name__)
        return None

    def walk(node):
        if isinstance(node, dict):
            renderer = node.get("videoRenderer")
            if isinstance(renderer, dict):
                video_id = renderer.get("videoId")
                title = _node_text(renderer.get("title"))
                duration = _node_text(renderer.get("lengthText"))
                badges = renderer.get("badges") or []
                live = any(
                    isinstance(badge, dict)
                    and (badge.get("metadataBadgeRenderer") or {}).get("style") == "BADGE_STYLE_TYPE_LIVE_NOW"
                    for badge in badges
                )
                if (
                    isinstance(video_id, str)
                    and re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id)
                    and title and duration and not live
                ):
                    return {
                        "id": video_id,
                        "title": title,
                        "duration": _duration_seconds(duration),
                        "webpage_url": "https://www.youtube.com/watch?v=" + video_id,
                    }
            for value in node.values():
                found = walk(value)
                if found:
                    return found
        elif isinstance(node, list):
            for value in node:
                found = walk(value)
                if found:
                    return found
        return None

    return walk(data)


def _search_youtube_video(query: str) -> dict | None:
    """Search using InnerTube first, then independent Invidious instances."""
    result = _search_innertube_video(query)
    if result:
        log.info("YouTube search resolved via InnerTube: %s", result["id"])
        return result

    for instance in YOUTUBE_SEARCH_INSTANCES:
        try:
            response = requests.get(
                instance + "/api/v1/search",
                params={"q": query, "type": "video"},
                headers={"User-Agent": "AvyraMusic/1.0"},
                timeout=(4, 9),
            )
            response.raise_for_status()
            results = response.json()
            if not isinstance(results, list):
                continue
            for item in results:
                if not isinstance(item, dict):
                    continue
                video_id = item.get("videoId")
                title = item.get("title")
                if isinstance(video_id, str) and re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id) and title:
                    log.info("YouTube search resolved via alternate instance: %s", video_id)
                    return {
                        "id": video_id,
                        "title": str(title),
                        "duration": int(item.get("lengthSeconds") or 0),
                        "webpage_url": "https://www.youtube.com/watch?v=" + video_id,
                    }
        except (requests.RequestException, ValueError, TypeError) as exc:
            log.warning("YouTube search instance %s failed: %s", instance, type(exc).__name__)
    log.error("All YouTube search providers failed for query: %s", query[:120])
    return None


def _download_fallenapi_track(video_id, query, title, duration, requester_id, requester_name):
    """Download YouTube audio through YukkiMusic-compatible FallenAPI /api/track."""
    if not FALLEN_API_KEY or not video_id:
        return None
    webpage_url = "https://www.youtube.com/watch?v=" + video_id
    directory = tempfile.mkdtemp(prefix="avyramusic-fallenapi-")
    target = os.path.join(directory, video_id + ".mp3")
    keep_file = False
    try:
        api_response = requests.get(
            FALLEN_API_URL + "/api/track",
            params={"api_key": FALLEN_API_KEY, "url": webpage_url},
            headers={"X-API-Key": FALLEN_API_KEY},
            timeout=(8, 30),
        )
        api_response.raise_for_status()
        payload = api_response.json()
        cdn_url = payload.get("cdnurl") if isinstance(payload, dict) else None
        if not isinstance(cdn_url, str) or urlparse(cdn_url).scheme not in ("http", "https"):
            log.warning("FallenAPI returned no valid cdnurl for video %s", video_id)
            return None

        with requests.get(cdn_url, stream=True, timeout=(10, 300)) as media_response:
            media_response.raise_for_status()
            content_type = (media_response.headers.get("Content-Type") or "").lower()
            if "json" in content_type or "text/html" in content_type:
                log.warning("FallenAPI CDN returned non-media content for video %s", video_id)
                return None
            written = 0
            with open(target, "wb") as output:
                for chunk in media_response.iter_content(chunk_size=262144):
                    if chunk:
                        output.write(chunk)
                        written += len(chunk)
        if not written:
            log.warning("FallenAPI returned an empty audio file for video %s", video_id)
            return None
        keep_file = True
        log.info("Downloaded YouTube audio through FallenAPI: video_id=%s", video_id)
        return Track(
            title=title or query or "Unknown title",
            url=target,
            duration=duration,
            requester_id=requester_id,
            requester_name=requester_name,
            webpage_url=webpage_url,
            cleanup_path=target,
        )
    except (requests.RequestException, ValueError, OSError, TypeError) as exc:
        # Avoid logging exception text because API URLs can contain credentials.
        log.warning("FallenAPI download failed for %s (%s)", video_id, type(exc).__name__)
        return None
    finally:
        if not keep_file:
            try:
                if os.path.exists(target):
                    os.remove(target)
                os.rmdir(directory)
            except OSError:
                pass


def _resolve_search_with_apis(query: str, requester_id: int, requester_name: str, video: bool = False) -> Track | None:
    if not (ANANYA_API_KEY or FALLEN_API_KEY):
        log.error("No media API key configured; search API can find tracks but cannot download them")
        return None
    result = _search_youtube_video(query)
    if not result:
        return None

    if not video:
        track = _download_fallenapi_track(
            result["id"], query, result["title"], result["duration"], requester_id, requester_name
        )
        if track:
            return track

    track = _download_ananya_track(
        result["id"], result["webpage_url"], result["title"], result["duration"],
        requester_id, requester_name, video=video,
    )
    if track:
        log.info("Resolved search query through YouTube search + Ananya: video_id=%s", result["id"])
    else:
        log.error("Media APIs could not download search result video_id=%s", result["id"])
    return track


def resolve_track(query: str, requester_id: int, requester_name: str) -> Track:
    """Prefer the configured fast provider, then fall back to yt-dlp."""
    provider_track = _provider_track(query, requester_id, requester_name)
    if provider_track:
        return provider_track

    # For direct YouTube links, try Ananya before yt-dlp metadata extraction.
    # This avoids YouTube's "Sign in to confirm you're not a bot" gate.
    video_id = _youtube_video_id(query)
    if not video_id:
        searched_track = _resolve_search_with_apis(query, requester_id, requester_name)
        if searched_track:
            return searched_track
    if video_id and ANANYA_API_KEY:
        api_track = _download_ananya_track(
            video_id, query, query, 0, requester_id, requester_name
        )
        if api_track:
            log.info("Resolved audio through Ananya API before yt-dlp: video_id=%s", video_id)
            return api_track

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
            title = info.get("title") or "Unknown title"
            duration = int(info.get("duration") or 0)
            api_track = _download_ananya_track(str(info.get("id") or ""), query, title, duration, requester_id, requester_name)
            if api_track:
                return api_track
            return Track(
                title=title,
                url=stream_url,
                duration=duration,
                requester_id=requester_id,
                requester_name=requester_name,
                webpage_url=info.get("webpage_url") or query,
                headers=info.get("http_headers") if isinstance(info.get("http_headers"), dict) else None,
            )
    except Exception as exc:
        log.warning("yt-dlp resolution failed: %s", exc)
        raise

def resolve_video_track(query: str, requester_id: int, requester_name: str) -> Track:
    """Resolve a video-capable URL (up to 720p) for PyTgCalls."""
    video_id = _youtube_video_id(query)
    if not video_id:
        searched_track = _resolve_search_with_apis(query, requester_id, requester_name, video=True)
        if searched_track:
            return searched_track
    if video_id and ANANYA_API_KEY:
        api_track = _download_ananya_track(
            video_id, query, query, 0, requester_id, requester_name, video=True
        )
        if api_track:
            log.info("Resolved video through Ananya API before yt-dlp: video_id=%s", video_id)
            return api_track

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
        title = info.get("title") or "Unknown video"
        duration = int(info.get("duration") or 0)
        api_track = _download_ananya_track(str(info.get("id") or ""), query, title, duration, requester_id, requester_name, video=True)
        if api_track:
            return api_track
        return Track(
            title=title,
            url=stream_url,
            duration=duration,
            requester_id=requester_id,
            requester_name=requester_name,
            webpage_url=info.get("webpage_url") or query,
            is_video=True,
            headers=info.get("http_headers") if isinstance(info.get("http_headers"), dict) else None,
        )
