from __future__ import annotations

import html
import logging

from pyrogram import Client, filters
from pyrogram.enums import ChatMemberStatus, ParseMode
from pytgcalls import idle

from .. import __version__
from ..config import API_ID, API_HASH, BOT_TOKEN, OWNER_ID, ASSISTANT_SESSIONS, LOG_LEVEL, LOGGER_ID
from ..platforms.youtube import resolve_track, resolve_video_track, resolve_telegram_audio
import os
from .playback import PlaybackManager
from .queue import queues, Track
from ..database.storage import add_access, remove_access, has_access, get_setting, set_setting, stats as storage_stats, register_user, get_users
from ..utils.i18n import translate
from ..utils.time import parse_timestamp, format_timestamp

logging.basicConfig(level=getattr(logging, LOG_LEVEL, logging.INFO), format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
log = logging.getLogger("avyramusic")

bot = Client("avyramusic_bot", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)
players = PlaybackManager(API_ID, API_HASH, ASSISTANT_SESSIONS)


def _normalize_parse_mode(kwargs):
    """Kurigram expects ParseMode enum values, not legacy lowercase strings."""
    mode = kwargs.get("parse_mode")
    if isinstance(mode, str):
        normalized = mode.strip().lower()
        if normalized == "html":
            kwargs["parse_mode"] = ParseMode.HTML
        elif normalized == "markdown":
            kwargs["parse_mode"] = ParseMode.MARKDOWN
        elif normalized == "markdownv2":
            kwargs["parse_mode"] = ParseMode.MARKDOWN
    return kwargs


def send_reply(message, text, *args, **kwargs):
    """Send a response in the language configured for this group."""
    _normalize_parse_mode(kwargs)
    return message.reply_text(translate(message.chat.id, text, get_setting(f"language:{message.chat.id}", "en")), *args, **kwargs)


def edit_status(message, status, text, *args, **kwargs):
    _normalize_parse_mode(kwargs)
    return status.edit_text(translate(message.chat.id, text, get_setting(f"language:{message.chat.id}", "en")), *args, **kwargs)


def mention(user) -> str:
    name = html.escape(user.first_name or "Listener")
    return f'<a href="tg://user?id={user.id}">{name}</a>'


def is_admin(client: Client, chat_id: int, user_id: int) -> bool:
    if user_id == OWNER_ID or has_access("sudo", user_id) or has_access("auth", user_id):
        return True
    if not get_setting(f"adminmode:{chat_id}", True):
        return True
    try:
        member = client.get_chat_member(chat_id, user_id)
        return member.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
    except Exception:
        return False


def start_track(chat_id: int, track: Track) -> None:
    players.play(chat_id, track)


def notify_track_started(chat_id: int, track: Track, chat_title: str | None = None) -> None:
    """Send a best-effort playback event to the configured Telegram logger."""
    if not LOGGER_ID:
        return
    try:
        if not chat_title:
            chat = bot.get_chat(chat_id)
            chat_title = getattr(chat, "title", None) or str(chat_id)
        assistant = players.assistant_label(chat_id) or "Unknown assistant"
        media_type = "VIDEO" if track.is_video else "AUDIO"
        requester = html.escape(track.requester_name or "Unknown")
        message = (
            "<b>🎵 AvyraMusic · Song Started</b>\\n"
            f"<b>Group:</b> {html.escape(chat_title)}\\n"
            f"<b>Group ID:</b> <code>{chat_id}</code>\\n"
            f"<b>Track:</b> {html.escape(track.title)}\\n"
            f"<b>Type:</b> {media_type}\\n"
            f"<b>Requested by:</b> {requester} (<code>{track.requester_id}</code>)\\n"
            f"<b>Assistant:</b> {html.escape(assistant)}"
        )
        bot.send_message(LOGGER_ID, message, parse_mode=ParseMode.HTML)
    except Exception:
        log.exception("Could not send playback event to LOGGER_ID for chat %s", chat_id)


def cleanup_track(track: Track | None) -> None:
    if not track or not track.cleanup_path:
        return
    try:
        os.remove(track.cleanup_path)
        os.rmdir(os.path.dirname(track.cleanup_path))
    except FileNotFoundError:
        pass
    except OSError:
        log.warning("Could not clean temporary media file: %s", track.cleanup_path)


def handle_stream_end(chat_id: int) -> None:
    """Advance a chat queue after PyTgCalls reports that its stream ended."""
    with queues.lock(chat_id):
        current = queues.current(chat_id)
        if current and get_setting(f"loop:{chat_id}", False):
            try:
                start_track(chat_id, current)
                return
            except Exception:
                log.exception("Loop replay failed in chat %s", chat_id)
        cleanup_track(current)
        while True:
            next_track = queues.promote_next(chat_id)
            if next_track is None:
                try:
                    players.leave(chat_id)
                except Exception:
                    log.exception("Could not leave ended voice chat %s", chat_id)
                queues.set_current(chat_id, None)
                return
            try:
                start_track(chat_id, next_track)
                notify_track_started(chat_id, next_track)
                log.info("Auto-playing %s in %s", next_track.title, chat_id)
                return
            except Exception:
                cleanup_track(next_track)
                log.exception("Queued track failed in chat %s: %s", chat_id, next_track.title)


players.set_end_callback(handle_stream_end)
