from __future__ import annotations

import os
import logging
import mimetypes
import re
import random
import tempfile
import threading
import time
from pathlib import Path
from dataclasses import replace
from urllib.parse import parse_qs, urlparse

import requests
from yt_dlp import YoutubeDL

from ..config import YOUTUBE_COOKIES, MUSIC_API_URL, ANANYA_API_URL, ANANYA_API_KEY
from . import multiplatform
from ..core.queue import Track

log = logging.getLogger("avyramusic.downloader")

# Avoid repeating slow requests while Ananya is returning server errors.
_ANANYA_COOLDOWN_SECONDS = 45
_ananya_cooldown_until = 0.0
_ananya_cooldown_reason = ""
_ananya_cooldown_lock = threading.Lock()


def _mark_ananya_unavailable(reason: str, seconds: int = _ANANYA_COOLDOWN_SECONDS) -> None:
    global _ananya_cooldown_until, _ananya_cooldown_reason
    with _ananya_cooldown_lock:
        _ananya_cooldown_until = time.monotonic() + max(1, seconds)
        _ananya_cooldown_reason = reason


def _ananya_unavailable_reason() -> str:
    with _ananya_cooldown_lock:
        remaining = _ananya_cooldown_until - time.monotonic()
        if remaining <= 0:
            return ""
        return f"{_ananya_cooldown_reason}; retry in {int(remaining + 0.999)}s"



# Reuse downloaded media by YouTube ID, like FallenAPI. Heroku's filesystem is
# ephemeral, so this cache survives worker restarts only while the dyno disk does.
_ANANYA_CACHE_DIR = Path(
    os.getenv("ANANYA_CACHE_DIR", os.path.join(tempfile.gettempdir(), "avyramusic-ananya-cache"))
).expanduser()
_ANANYA_CACHE_TTL_SECONDS = 7 * 24 * 60 * 60
_ananya_download_locks: dict[str, threading.Lock] = {}
_ananya_download_locks_guard = threading.Lock()


def _ananya_cache_lock(key: str) -> threading.Lock:
    with _ananya_download_locks_guard:
        return _ananya_download_locks.setdefault(key, threading.Lock())


def _cached_ananya_track(path: Path, title: str, query: str, duration: int,
                         requester_id: int, requester_name: str, video: bool) -> Track | None:
    try:
        if not path.is_file() or path.stat().st_size <= 0:
            return None
        os.utime(path, None)
        return Track(
            title=title or query or "Unknown title",
            url=str(path),
            duration=duration,
            requester_id=requester_id,
            requester_name=requester_name,
            webpage_url=query,
            is_video=video,
            source="Ananya API · cache",
        )
    except OSError:
        return None


def _prune_ananya_cache() -> None:
    """Remove only cache files that have not been touched for seven days."""
    cutoff = time.time() - _ANANYA_CACHE_TTL_SECONDS
    try:
        _ANANYA_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        with os.scandir(_ANANYA_CACHE_DIR) as entries:
            for entry in entries:
                if not entry.is_file(follow_symlinks=False) or entry.name.endswith(".part"):
                    continue
                try:
                    if entry.stat(follow_symlinks=False).st_mtime < cutoff:
                        os.remove(entry.path)
                except OSError:
                    pass
    except OSError as exc:
        log.warning("Could not prune Ananya media cache: %s", exc)


def _safe_ananya_error(error: Exception) -> str:
    """Redact credentials embedded in requests exception URLs before logging."""
    message = str(error)
    if ANANYA_API_KEY:
        message = message.replace(ANANYA_API_KEY, "[redacted]")
    return message[:300]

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


def _youtube_metadata(video_url: str) -> tuple[str, int]:
    """Read YouTube title and duration without downloading the media."""
    options = dict(YDL_BASE)
    options.update({"skip_download": True, "extract_flat": False, "quiet": True, "no_warnings": True})
    try:
        with YoutubeDL(options) as ydl:
            info = ydl.extract_info(video_url, download=False)
        return str(info.get("title") or ""), max(0, int(info.get("duration") or 0))
    except Exception as exc:
        log.warning("Could not read YouTube duration metadata (%s)", type(exc).__name__)
        return "", 0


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
            source="MUSIC_API_URL",
        )
    except (requests.RequestException, ValueError, TypeError, KeyError):
        log.exception("Configured music API failed; trying yt-dlp")
        return None




def _resolve_ananya_track(query: str, requester_id: int, requester_name: str, video: bool = False) -> Track:
    """Find metadata, then use Ananya's documented /download endpoint for media."""
    video_id = _youtube_video_id(query)
    if video_id:
        webpage_url = "https://www.youtube.com/watch?v=" + video_id
        title = query
        duration = 0
        try:
            response = requests.get(
                "https://www.youtube.com/oembed",
                params={"url": webpage_url, "format": "json"},
                timeout=(4, 8),
            )
            response.raise_for_status()
            metadata = response.json()
            title = str(metadata.get("title") or title)
        except (requests.RequestException, ValueError, TypeError):
            pass
        metadata_title, metadata_duration = _youtube_metadata(webpage_url)
        title = metadata_title or title
        duration = metadata_duration or duration
        result = {"id": video_id, "title": title, "duration": duration, "webpage_url": webpage_url}
    else:
        result = _search_youtube_video(query)
        if not result:
            raise RuntimeError("No matching YouTube track was found")
    track = _download_ananya_track(
        result["id"], result["webpage_url"], result["title"], result.get("duration", 0),
        requester_id, requester_name, video=video,
    )
    if track is None:
        raise RuntimeError("Ananya /download could not provide this media")
    return track


def resolve_track(query: str, requester_id: int, requester_name: str) -> Track:
    """Prefer Ananya + InnerTube for YouTube search so duration metadata is retained."""
    supported = multiplatform.is_supported_url(query)
    platform = multiplatform.detect_platform(query) if supported else "query"
    if supported and platform != "youtube":
        return multiplatform.resolve_track(query, requester_id, requester_name, video=False)

    # Plain text searches must go through InnerTube first. It returns the
    # duration alongside the video ID; the multi-platform search endpoint may
    # omit duration and its yt-dlp fallback is blocked on some Heroku dyno IPs.
    try:
        track = _resolve_ananya_track(query, requester_id, requester_name)
        if track.duration > 0:
            log.info("YouTube search metadata retained: duration=%ss provider=%s", track.duration, track.source)
        return track
    except Exception as ananya_error:
        log.warning("Ananya/InnerTube resolution failed; trying multi-platform fallback: %s", ananya_error)
        if multiplatform.configured():
            return multiplatform.resolve_track(query, requester_id, requester_name, video=False)
        raise


def resolve_video_track(query: str, requester_id: int, requester_name: str) -> Track:
    """Prefer Ananya + InnerTube for YouTube video search; use multi-platform for other URLs."""
    supported = multiplatform.is_supported_url(query)
    platform = multiplatform.detect_platform(query) if supported else "query"
    if supported and platform != "youtube":
        return multiplatform.resolve_track(query, requester_id, requester_name, video=True)

    try:
        track = _resolve_ananya_track(query, requester_id, requester_name, video=True)
        if track.duration > 0:
            log.info("YouTube video metadata retained: duration=%ss provider=%s", track.duration, track.source)
        return track
    except Exception as ananya_error:
        log.warning("Ananya/InnerTube video resolution failed; trying multi-platform fallback: %s", ananya_error)
        if multiplatform.configured():
            return multiplatform.resolve_track(query, requester_id, requester_name, video=True)
        raise


def resolve_playlist_tracks(
    url: str, requester_id: int, requester_name: str, limit: int = 15
) -> list[Track]:
    """Resolve a provider playlist into playable tracks, skipping unavailable entries."""
    entries = multiplatform.playlist_tracks(url, limit=limit)
    if not entries:
        raise RuntimeError("The multi-platform API returned an empty or unsupported playlist.")
    resolved: list[Track] = []
    failures = 0
    for entry in entries:
        source = entry.get("link") or entry.get("title") or ""
        if not source:
            continue
        try:
            track = resolve_track(source, requester_id, requester_name)
            resolved.append(track)
        except Exception:
            failures += 1
            log.warning("Could not resolve playlist item %s", entry.get("title", source)[:100], exc_info=True)
    if not resolved:
        raise RuntimeError(f"Could not resolve any playlist tracks ({failures} failed).")
    return resolved


def _download_ananya_track(video_id, query, title, duration, requester_id, requester_name, video=False):
    """Download through Ananya once, then reuse a stable local file by video ID."""
    duration = max(0, int(duration or 0))
    if duration <= 0:
        # Search renderers and some provider responses omit lengthSeconds.
        # Resolve it from the canonical YouTube page before building the Track.
        _, metadata_duration = _youtube_metadata(query)
        duration = metadata_duration or 0
    if not video_id:
        return None

    media_type = "video" if video else "audio"
    suffix = ".mp4" if video else ".mp3"
    cache_key = f"{video_id}{suffix}"
    target = _ANANYA_CACHE_DIR / cache_key
    part = _ANANYA_CACHE_DIR / (cache_key + ".part")

    # Serialize identical downloads so two groups requesting the same song
    # cannot race while writing the same cache file.
    with _ananya_cache_lock(cache_key):
        cached = _cached_ananya_track(
            target, title, query, duration, requester_id, requester_name, video
        )
        if cached:
            log.info("Ananya media cache hit: %s", cache_key)
            return cached

        unavailable = _ananya_unavailable_reason()
        if unavailable:
            log.warning("Skipping Ananya download for %s; API is temporarily unavailable (%s)", video_id, unavailable)
            return None

        response = None
        try:
            _ANANYA_CACHE_DIR.mkdir(parents=True, exist_ok=True)
            response = requests.get(
                ANANYA_API_URL + "/download",
                params={"url": video_id, "type": media_type, "api_key": ANANYA_API_KEY},
                timeout=(5, 60),
            )
            if response.status_code >= 500:
                _mark_ananya_unavailable(f"HTTP {response.status_code}")
            response.raise_for_status()
            content_type = (response.headers.get("Content-Type") or "").lower()
            stream_url = None
            if "json" in content_type:
                try:
                    data = response.json()
                except ValueError as exc:
                    raise RuntimeError("Ananya /download returned invalid JSON") from exc
                if data.get("status") != "success":
                    raise RuntimeError(str(data.get("error") or data.get("message") or "Ananya download failed"))
                stream_url = data.get("stream_url")
                if not stream_url:
                    telegram_link = data.get("link")
                    if telegram_link:
                        raise RuntimeError(
                            "Ananya returned a Telegram file link instead of stream_url; "
                            "the API response must expose stream_url for this player"
                        )
                    raise RuntimeError("Ananya response contains neither stream_url nor media")
            else:
                with open(part, "wb") as output:
                    for chunk in response.iter_content(chunk_size=262144):
                        if chunk:
                            output.write(chunk)
            response.close()
            if stream_url:
                with requests.get(stream_url, stream=True, timeout=(5, 90)) as media:
                    media.raise_for_status()
                    with open(part, "wb") as output:
                        for chunk in media.iter_content(chunk_size=262144):
                            if chunk:
                                output.write(chunk)

            if not part.is_file() or part.stat().st_size == 0:
                raise RuntimeError("Ananya returned an empty media file")
            os.replace(part, target)
            _prune_ananya_cache()
            log.info("Ananya media cached: %s", cache_key)
            return Track(
                title=title or query or "Unknown title",
                url=str(target),
                duration=duration,
                requester_id=requester_id,
                requester_name=requester_name,
                webpage_url=query,
                is_video=video,
                source="Ananya API",
            )
        except (requests.RequestException, OSError, RuntimeError) as exc:
            status_code = getattr(response, "status_code", None)
            if status_code and status_code >= 500:
                _mark_ananya_unavailable(f"HTTP {status_code}")
            elif isinstance(exc, requests.Timeout):
                _mark_ananya_unavailable("request timed out", seconds=30)
            log.error("Ananya %s download failed for %s: %s", media_type, video_id, _safe_ananya_error(exc))
            return None
        finally:
            if response is not None:
                try:
                    response.close()
                except Exception:
                    pass
            try:
                if part.exists():
                    part.unlink()
            except OSError:
                pass


DIRECT_STREAM_EXTENSIONS = (".m3u8", ".m3u", ".mpd", ".mp3", ".m4a", ".aac", ".ogg", ".opus", ".wav", ".flac", ".mp4", ".webm")

def is_direct_stream_url(value: str) -> bool:
    parsed = urlparse((value or "").strip())
    return parsed.scheme in ("http", "https") and parsed.path.lower().endswith(DIRECT_STREAM_EXTENSIONS)


def resolve_direct_stream(query: str, requester_id: int, requester_name: str, video: bool = False) -> Track:
    """Build a live/direct media track without running search or downloading it."""
    if not is_direct_stream_url(query):
        raise ValueError("This is not a supported direct audio/video stream URL.")
    parsed = urlparse(query)
    title = (parsed.path.rsplit("/", 1)[-1] or "Live stream").split("?", 1)[0]
    return Track(
        title=title or "Live stream",
        url=query,
        duration=0,
        requester_id=requester_id,
        requester_name=requester_name,
        webpage_url=query,
        is_video=video,
        source="Direct stream URL",
    )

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
_INNERTUBE_KEY = "AIzaSyAO_FJ2SlqU8Q4STEHLGCilw_Y9_11qcW8"
_INNERTUBE_VERSION = "2.20250101.01.00"
_INNERTUBE_PROFILES = (
    ("WEB", "1", _INNERTUBE_VERSION, "https://www.youtube.com", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"),
    ("MWEB", "2", _INNERTUBE_VERSION, "https://m.youtube.com", "Mozilla/5.0 (iPhone; CPU iPhone OS 17_3 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.3 Mobile/15E148 Safari/604.1"),
    ("WEB_REMIX", "67", "1.20250101.01.00", "https://music.youtube.com", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/122.0.0.0 Safari/537.36"),
    ("TVHTML5", "7", "7.20250101.00.00", "https://www.youtube.com", "Mozilla/5.0 (SmartHub; SMART-TV; U; Linux/SmartTV) AppleWebKit/537.42 (KHTML, like Gecko) SmartTV Safari/537.42"),
    ("ANDROID", "3", "19.09.37", "", "com.google.android.youtube/19.09.37 (Linux; U; Android 14; en_US) gzip"),
    ("IOS", "5", "19.09.3", "", "com.google.ios.youtube/19.09.3 (iPhone16,2; U; CPU iOS 17_4_1 like Mac OS X; en_US)"),
    ("ANDROID_MUSIC", "21", "7.03.51", "", "com.google.android.apps.youtube.music/7.03.51 (Linux; U; Android 14) gzip"),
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
        total = 0
        for part in value.strip().split(":"):
            total = total * 60 + int(part)
        return total
    except (TypeError, ValueError):
        return 0


def _extract_innertube_result(data):
    def walk(node):
        if isinstance(node, dict):
            renderer = node.get("videoRenderer")
            if isinstance(renderer, dict):
                video_id = renderer.get("videoId")
                title = _node_text(renderer.get("title"))
                duration_text = _node_text(renderer.get("lengthText"))
                badges = renderer.get("badges") or []
                live = any(
                    isinstance(badge, dict)
                    and (badge.get("metadataBadgeRenderer") or {}).get("style") == "BADGE_STYLE_TYPE_LIVE_NOW"
                    for badge in badges
                )
                if isinstance(video_id, str) and re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id) and title and duration_text and not live:
                    return {"id": video_id, "title": title, "duration": _duration_seconds(duration_text),
                            "webpage_url": "https://www.youtube.com/watch?v=" + video_id}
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


def _search_innertube_video(query: str) -> dict | None:
    for client_name, client_id, version, origin, user_agent in _INNERTUBE_PROFILES[:3]:
        payload = {
            "context": {"client": {
                "clientName": client_name, "clientVersion": version,
                "hl": "en", "gl": "US",
            }},
            "query": query,
            "params": "CAASAhAB",
        }
        headers = {
            "Content-Type": "application/json", "User-Agent": user_agent,
            "Accept": "*/*", "Accept-Language": "en-US,en;q=0.9",
            "X-YouTube-Client-Name": client_id,
            "X-YouTube-Client-Version": version,
        }
        if origin:
            headers.update({"Origin": origin, "Referer": origin + "/", "Sec-Fetch-Mode": "cors",
                            "Sec-Fetch-Site": "same-origin", "Sec-Fetch-Dest": "empty"})
        try:
            response = requests.post(
                "https://www.youtube.com/youtubei/v1/search",
                params={"key": _INNERTUBE_KEY}, json=payload, headers=headers,
                timeout=(3, 7),
            )
            response.raise_for_status()
            result = _extract_innertube_result(response.json())
            if result:
                log.info("YouTube search resolved using InnerTube client %s: %s", client_name, result["id"])
                return result
            log.warning("InnerTube client %s returned no usable results", client_name)
        except (requests.RequestException, ValueError, TypeError) as exc:
            log.warning("InnerTube client %s failed (%s)", client_name, type(exc).__name__)
    return None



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


def _resolve_search_with_apis(query: str, requester_id: int, requester_name: str, video: bool = False) -> Track | None:
    if not ANANYA_API_KEY:
        log.error("No media API key configured; search API can find tracks but cannot download them")
        return None
    result = _search_youtube_video(query)
    if not result:
        return None

    track = _download_ananya_track(
        result["id"], result["webpage_url"], result["title"], result["duration"],
        requester_id, requester_name, video=video,
    )
    if track:
        log.info("Resolved search query through YouTube search + Ananya: video_id=%s", result["id"])
    else:
        log.error("Media APIs could not download search result video_id=%s", result["id"])
    return track


def _extract_mix_recommendations(data):
    """Extract YouTube's RD mix items using FallenAPI's playlistPanelVideoRenderer layout."""
    contents = (
        data.get("contents", {})
        .get("twoColumnWatchNextResults", {})
        .get("playlist", {})
        .get("playlist", {})
        .get("contents", [])
    )
    tracks = []
    if not isinstance(contents, list):
        return tracks
    for entry in contents:
        renderer = entry.get("playlistPanelVideoRenderer") if isinstance(entry, dict) else None
        if not isinstance(renderer, dict):
            continue
        video_id = renderer.get("videoId")
        title_node = renderer.get("title") or {}
        title = title_node.get("simpleText") or "".join(
            run.get("text", "") for run in title_node.get("runs", []) if isinstance(run, dict)
        )
        duration_node = renderer.get("lengthText") or {}
        duration_text = duration_node.get("simpleText") or ""
        try:
            duration = _duration_seconds(duration_text)
        except Exception:
            duration = 0
        if not isinstance(video_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id) or not title:
            continue
        thumbnails = (renderer.get("thumbnail") or {}).get("thumbnails") or []
        thumbnail = thumbnails[-1].get("url", "") if thumbnails and isinstance(thumbnails[-1], dict) else ""
        tracks.append({
            "id": video_id,
            "title": title,
            "duration": duration,
            "url": "https://www.youtube.com/watch?v=" + video_id,
            "thumbnail": thumbnail,
        })
    return tracks


def _youtube_mix_recommendations(video_id: str) -> list[dict]:
    """Fetch the native RD<video_id> recommendation mix, as FallenAPI does."""
    last_error = None
    for client_name, client_id, version, origin, user_agent in _INNERTUBE_PROFILES[:3]:
        payload = {
            "context": {"client": {
                "clientName": client_name,
                "clientVersion": version,
                "hl": "en",
                "gl": "US",
            }},
            "playlistId": "RD" + video_id,
        }
        headers = {
            "Content-Type": "application/json",
            "User-Agent": user_agent,
            "Accept": "*/*",
            "Accept-Language": "en-US,en;q=0.9",
            "X-YouTube-Client-Name": client_id,
            "X-YouTube-Client-Version": version,
        }
        if origin:
            headers.update({
                "Origin": origin,
                "Referer": origin + "/",
                "Sec-Fetch-Mode": "cors",
                "Sec-Fetch-Site": "same-origin",
                "Sec-Fetch-Dest": "empty",
            })
        try:
            response = requests.post(
                "https://www.youtube.com/youtubei/v1/next",
                params={"key": _INNERTUBE_KEY},
                json=payload,
                headers=headers,
                timeout=(4, 10),
            )
            response.raise_for_status()
            tracks = _extract_mix_recommendations(response.json())
            if tracks:
                log.info("Autoplay recommendations loaded using InnerTube client %s", client_name)
                return tracks
            last_error = f"{client_name} returned no mix items"
        except (requests.RequestException, ValueError, TypeError) as exc:
            last_error = f"{client_name}: {type(exc).__name__}"
            log.warning("Autoplay recommendation client %s failed (%s)", client_name, type(exc).__name__)
    raise RuntimeError(last_error or "YouTube returned no autoplay recommendations")


def _download_ytdlp_autoplay(item: dict, identity: str) -> Track | None:
    """Last-resort local download for autoplay when configured media APIs are down."""
    source = str(item.get("url") or item.get("webpage_url") or "").strip()
    video_id = str(item.get("id") or identity or "").strip()
    if not source or not video_id:
        return None

    _ANANYA_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    lock_key = "yt-dlp-" + video_id
    with _ananya_cache_lock(lock_key):
        # Reuse an earlier yt-dlp fallback regardless of its media container.
        for candidate in _ANANYA_CACHE_DIR.glob(video_id + ".*"):
            if candidate.is_file() and not candidate.name.endswith(".part") and candidate.stat().st_size > 0:
                os.utime(candidate, None)
                return Track(
                    title=str(item.get("title") or "Autoplay"),
                    url=str(candidate),
                    duration=int(item.get("duration") or 0),
                    requester_id=0,
                    requester_name="Autoplay",
                    webpage_url=source,
                    source="yt-dlp · cache",
                )

        options = dict(YDL_BASE)
        options.update({
            "format": "bestaudio/best",
            "outtmpl": str(_ANANYA_CACHE_DIR / (video_id + ".%(ext)s")),
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "overwrites": False,
            "continuedl": True,
        })
        try:
            with YoutubeDL(options) as ydl:
                info = ydl.extract_info(source, download=True)
                filename = (
                    (info.get("requested_downloads") or [{}])[0].get("filepath")
                    or info.get("filepath")
                    or ydl.prepare_filename(info)
                )
            path = Path(filename)
            if not path.is_file() or path.stat().st_size <= 0:
                matches = [
                    p for p in _ANANYA_CACHE_DIR.glob(video_id + ".*")
                    if p.is_file() and not p.name.endswith(".part") and p.stat().st_size > 0
                ]
                path = matches[0] if matches else path
            if not path.is_file() or path.stat().st_size <= 0:
                raise RuntimeError("yt-dlp did not produce a playable media file")
            log.info("Autoplay downloaded via yt-dlp fallback: %s", video_id)
            return Track(
                title=str(item.get("title") or info.get("title") or "Autoplay"),
                url=str(path),
                duration=int(item.get("duration") or info.get("duration") or 0),
                requester_id=0,
                requester_name="Autoplay",
                webpage_url=source,
                source="yt-dlp",
            )
        except Exception as exc:
            log.warning("yt-dlp autoplay fallback failed for %s (%s)", video_id, type(exc).__name__)
            return None


def _resolve_autoplay_fallback(item: dict, identity: str) -> Track | None:
    """Resolve a YouTube recommendation through configured providers when Ananya is down."""
    source = str(item.get("url") or item.get("webpage_url") or "").strip()
    title = str(item.get("title") or "Autoplay")
    duration = int(item.get("duration") or 0)

    # The AloneMusic-compatible provider is independent of Ananya and can
    # return a direct stream URL for the same YouTube recommendation.
    if source and multiplatform.configured():
        try:
            track = multiplatform.resolve_track(source, 0, "Autoplay", video=False)
            return replace(
                track,
                title=title or track.title,
                duration=duration or track.duration,
                webpage_url=source or track.webpage_url,
                requester_name="Autoplay",
            )
        except Exception as exc:
            log.warning("Multi-platform autoplay fallback failed for %s (%s)", identity, type(exc).__name__)

    # Keep the legacy MUSIC_API_URL adapter as a second independent fallback.
    if source and MUSIC_API_URL:
        track = _provider_track(source, 0, "Autoplay")
        if track:
            return replace(
                track,
                title=title or track.title,
                duration=duration or track.duration,
                webpage_url=source or track.webpage_url,
                requester_name="Autoplay",
            )

    # No API fallback configured or both APIs unavailable: use yt-dlp, which
    # is already a project dependency, and cache the downloaded media locally.
    return _download_ytdlp_autoplay(item, identity)


def resolve_autoplay_track(current: Track, history: list[str] | None = None) -> tuple[Track, str]:
    """Pick and resolve one unseen YouTube mix recommendation, following FallenAPI's flow."""
    seed_id = _youtube_video_id(current.webpage_url or current.url)
    if not seed_id and multiplatform.configured():
        mix_source = current.webpage_url or current.title
        recommendations = multiplatform.mix(mix_source, limit=20)
        seen = set(history or [])
        seen.update({current.title, current.webpage_url, current.url})
        random.shuffle(recommendations)
        last_error = None
        for item in recommendations:
            source = str(item.get("link") or item.get("url") or item.get("webpage_url") or item.get("title") or "").strip()
            title = str(item.get("title") or item.get("name") or source or "Autoplay")
            identity = str(item.get("id") or source or title)
            if not source or identity in seen or source in seen or title in seen:
                continue
            try:
                track = multiplatform.resolve_track(source, 0, "Autoplay", video=False)
                if track.duration <= 0 or track.duration > 3600:
                    continue
                return replace(track, requester_name="Autoplay"), identity
            except Exception as exc:
                last_error = exc
                log.warning("Multi-platform autoplay candidate failed (%s): %s", identity, type(exc).__name__)
        raise RuntimeError("No playable multi-platform autoplay recommendation was found: {}".format(last_error or "empty mix"))
    if not seed_id:
        raise ValueError("Current track has no video ID for Ananya recommendations")

    # Ananya's public bot source exposes /download only, not a search or
    # recommendations route. Discover recommendations with the existing
    # YouTube mix resolver, then download every selected track via Ananya.
    recommendations = _youtube_mix_recommendations(seed_id)
    seen = set(history or [])
    seen.update({seed_id, current.webpage_url, current.url})
    candidates = [
        item for item in recommendations
        if item["id"] not in seen
        and item["url"] not in seen
        and 0 < item["duration"] <= 3600
    ]
    if not candidates:
        # Match FallenAPI: clear exhausted history and make one fresh pass,
        # while still excluding the track that just ended.
        candidates = [
            item for item in recommendations
            if item["id"] != seed_id and item["url"] != current.url
            and 0 < item["duration"] <= 3600
        ]
    random.shuffle(candidates)
    last_error = None
    for item in candidates[:5]:
        try:
            track = _download_ananya_track(
                item["id"], item["url"], item["title"], int(item["duration"]),
                0, "Autoplay",
            )
            if track is None:
                unavailable = _ananya_unavailable_reason()
                fallback = _resolve_autoplay_fallback(item, item["id"])
                if fallback:
                    log.info(
                        "Autoplay used alternate provider %s after Ananya failure",
                        item["id"],
                    )
                    return fallback, item["id"]
                if unavailable:
                    last_error = RuntimeError(
                        f"Ananya unavailable ({unavailable}); alternate providers could not resolve this track"
                    )
                    # Do not hammer Ananya during its cooldown. Continue to the
                    # next recommendation so a healthy alternate provider can play it.
                    continue
                raise RuntimeError("Ananya API could not download this recommendation")
            track = replace(
                track,
                title=item["title"],
                duration=int(item["duration"]),
                webpage_url=item["url"],
                requester_name="Autoplay",
            )
            return track, item["id"]
        except Exception as exc:
            last_error = exc
            log.warning("Autoplay candidate failed (%s): %s", item["id"], type(exc).__name__)
            if _ananya_unavailable_reason():
                fallback = _resolve_autoplay_fallback(item, item["id"])
                if fallback:
                    log.info("Autoplay used alternate provider %s after Ananya outage", item["id"])
                    return fallback, item["id"]
                continue
    raise RuntimeError(f"No playable autoplay recommendation was found: {last_error or 'empty mix'}")
