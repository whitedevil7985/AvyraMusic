from __future__ import annotations

import os
import logging
import mimetypes
import re
import random
import tempfile
from pathlib import Path
from dataclasses import replace
from urllib.parse import parse_qs, urlparse

import requests
from yt_dlp import YoutubeDL

from ..config import YOUTUBE_COOKIES, MUSIC_API_URL, ANANYA_API_URL, ANANYA_API_KEY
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


def resolve_autoplay_track(current: Track, history: list[str] | None = None) -> tuple[Track, str]:
    """Pick and resolve one unseen YouTube mix recommendation, following FallenAPI's flow."""
    seed_id = _youtube_video_id(current.webpage_url or current.url)
    if not seed_id:
        seed = _search_youtube_video(current.title)
        seed_id = seed.get("id") if seed else None
    if not seed_id:
        raise ValueError("Current track has no YouTube recommendation seed")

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
            # Autoplay should resolve a stream URL, not download a complete
            # MP3 through the optional media API. That full-file download made
            # manual Skip wait far too long.
            track = _provider_track(item["url"], 0, "AvyraMusic Autoplay")
            if track is None:
                fast_options = dict(YDL_BASE)
                fast_options.update({
                    "socket_timeout": 7,
                    "retries": 1,
                    "extractor_retries": 1,
                })
                with YoutubeDL(fast_options) as ydl:
                    info = ydl.extract_info(item["url"], download=False)
                    if info and "entries" in info:
                        info = next((entry for entry in info["entries"] if entry), None)
                    if not info:
                        raise ValueError("YouTube returned no playable autoplay result")
                    stream_url = info.get("url")
                    if not stream_url:
                        formats = info.get("requested_formats") or []
                        audio_formats = [fmt for fmt in formats if fmt.get("acodec") not in (None, "none")]
                        stream_url = audio_formats[0].get("url") if audio_formats else None
                    if not stream_url:
                        raise ValueError("No audio stream URL in autoplay result")
                    track = Track(
                        title=item["title"],
                        url=stream_url,
                        duration=int(item["duration"]),
                        requester_id=0,
                        requester_name="AvyraMusic Autoplay",
                        webpage_url=item["url"],
                        headers=info.get("http_headers") if isinstance(info.get("http_headers"), dict) else None,
                    )
            track = replace(
                track,
                title=item["title"],
                duration=int(item["duration"]),
                webpage_url=item["url"],
                requester_name="AvyraMusic Autoplay",
            )
            return track, item["id"]
        except Exception as exc:
            last_error = exc
            log.warning("Autoplay candidate failed (%s): %s", item["id"], type(exc).__name__)
    raise RuntimeError(f"No playable autoplay recommendation was found: {last_error or 'empty mix'}")
