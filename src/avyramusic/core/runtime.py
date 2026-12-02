from __future__ import annotations

import html
import logging
import threading

from pyrogram import Client, filters
from pyrogram.enums import ChatMemberStatus, ParseMode, ButtonStyle
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton, LinkPreviewOptions
from pytgcalls import idle

from .. import __version__
from ..config import API_ID, API_HASH, BOT_TOKEN, OWNER_ID, ASSISTANT_SESSIONS, LOG_LEVEL, LOGGER_ID
from ..platforms.youtube import resolve_track, resolve_video_track, resolve_telegram_audio, resolve_autoplay_track
import os
from .playback import PlaybackManager
from .queue import queues, Track
from ..database.storage import add_access, remove_access, has_access, has_chat_auth, get_setting, set_setting, stats as storage_stats, register_user, get_users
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
    if user_id == OWNER_ID or has_access("sudo", user_id) or has_access("auth", user_id) or has_chat_auth(chat_id, user_id):
        return True
    if not get_setting(f"adminmode:{chat_id}", True):
        return True
    try:
        member = client.get_chat_member(chat_id, user_id)
        return member.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
    except Exception:
        return False


def _invite_assistants_if_needed(chat_id: int) -> int:
    """Join missing assistants through a fresh invite and verify their peer cache."""
    bot_account = bot.get_me()
    bot_member = bot.get_chat_member(chat_id, bot_account.id)
    if bot_member.status not in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER):
        raise RuntimeError("Bot must be an administrator to invite AvyraMusic assistants.")
    privileges = getattr(bot_member, "privileges", None)
    if bot_member.status != ChatMemberStatus.OWNER and not getattr(privileges, "can_invite_users", False):
        raise RuntimeError("Bot admin is missing the 'Invite Users' permission.")

    joined = 0
    for player in players.players:
        account = players._submit(players._invoke(player.client, "get_me"))
        try:
            member = bot.get_chat_member(chat_id, account.id)
            if member.status == ChatMemberStatus.BANNED:
                log.warning("Assistant %s is banned in chat %s; cannot auto-join", player.client.name, chat_id)
                continue
            if member.status not in (ChatMemberStatus.LEFT,):
                log.info(
                    "Assistant %s is already a member of chat %s; refreshing its group peer",
                    player.client.name,
                    chat_id,
                )
                # A bot-side membership result does not populate the assistant's
                # separate Pyrogram peer database. Try resolving it directly.
                try:
                    players._submit(players._invoke(player.client, "get_chat", chat_id))
                    continue
                except Exception:
                    log.warning(
                        "Assistant %s is a member but cannot resolve chat %s; refreshing invite access",
                        player.client.name,
                        chat_id,
                    )
        except Exception as check_error:
            error_text = str(check_error).upper()
            if not any(code in error_text for code in (
                "USER_NOT_PARTICIPANT",
                "PARTICIPANT_ID_INVALID",
                "PEER_ID_INVALID",
            )):
                raise

        # Some Telegram responses invalidate a one-use link before the
        # assistant imports it. Generate a new link and retry rather than
        # reusing the failed hash.
        last_join_error = None
        for attempt in range(1, 4):
            invite = None
            try:
                invite = bot.create_chat_invite_link(chat_id, member_limit=1)
                players._submit(players._invoke(player.client, "join_chat", invite.invite_link))
                # Joining returns the group peer to this account; explicitly
                # resolve it before PyTgCalls attempts channels.GetChannels.
                players._submit(players._invoke(player.client, "get_chat", chat_id))
                joined += 1
                log.info(
                    "Assistant %s (%s) joined/resolved chat %s (attempt %s)",
                    player.client.name,
                    account.id,
                    chat_id,
                    attempt,
                )
                last_join_error = None
                break
            except Exception as join_error:
                last_join_error = join_error
                error_text = str(join_error).upper()
                if "INVITE_HASH_EXPIRED" in error_text and attempt < 3:
                    log.warning(
                        "Telegram expired the temporary invite for %s in chat %s; creating a fresh link (%s/3)",
                        player.client.name,
                        chat_id,
                        attempt + 1,
                    )
                    continue
                break
            finally:
                if invite:
                    try:
                        bot.revoke_chat_invite_link(chat_id, invite.invite_link)
                    except Exception:
                        log.debug(
                            "Could not revoke temporary assistant invite link in chat %s",
                            chat_id,
                            exc_info=True,
                        )

        if last_join_error is not None:
            log.warning(
                "Could not auto-join/resolve assistant %s in chat %s after invite attempts: %s",
                player.client.name,
                chat_id,
                last_join_error,
                exc_info=True,
            )
    return joined

def playback_chat_id(chat_id: int) -> int:
    """Return the voice-chat target configured for a group, if any."""
    target = get_setting(f"channelplay:{chat_id}", None)
    try:
        return int(target) if target else int(chat_id)
    except (TypeError, ValueError):
        return int(chat_id)


def start_track(chat_id: int, track: Track) -> None:
    voice_chat_id = playback_chat_id(chat_id)
    # Refresh local media cache age when playback starts so active tracks are not pruned.
    try:
        if track.url and os.path.isfile(track.url):
            os.utime(track.url, None)
    except OSError:
        pass
    try:
        players.play(voice_chat_id, track)
    except Exception as exc:
        if "CHANNEL_INVALID" not in str(exc).upper():
            raise
        log.warning("Assistant cannot access voice chat %s; attempting self-join via bot invite link", voice_chat_id)
        joined = _invite_assistants_if_needed(voice_chat_id)
        if joined:
            log.info("Auto-joined %s assistant account(s) to voice chat %s; retrying playback", joined, voice_chat_id)
        else:
            log.warning("No assistant joined voice chat %s; retrying playback once to capture the actual Telegram error", voice_chat_id)
        players.play(voice_chat_id, track)

    seconds = max(0, int(track.duration or 0))
    if seconds:
        minutes, secs = divmod(seconds, 60)
        hours, minutes = divmod(minutes, 60)
        duration = f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"
    else:
        duration = "LIVE" if track.source == "Direct stream URL" else "Unavailable"
    log.info(
        "🎵 TRACK STARTED | title=%r | duration=%s | provider=%s | chat_id=%s | type=%s",
        track.title,
        duration,
        track.source or "Unknown",
        chat_id,
        "VIDEO" if track.is_video else "AUDIO",
    )


def notify_track_started(chat_id: int, track: Track, chat_title: str | None = None) -> None:
    """Send a best-effort playback event to the configured Telegram logger."""
    if not LOGGER_ID:
        return
    try:
        if not chat_title:
            chat = bot.get_chat(chat_id)
            chat_title = getattr(chat, "title", None) or str(chat_id)
        assistant = players.assistant_label(playback_chat_id(chat_id)) or "Unknown assistant"
        media_type = "VIDEO" if track.is_video else "AUDIO"
        requester = html.escape(track.requester_name or "Unknown")
        message = (
            "<b>🎵 AvyraMusic · Song Started</b>\n"
            f"<b>Group:</b> {html.escape(chat_title)}\n"
            f"<b>Group ID:</b> <code>{chat_id}</code>\n"
            f"<b>Track:</b> {html.escape(track.title)}\n"
            f"<b>Type:</b> {media_type}\n"
            f"<b>Requested by:</b> {requester} (<code>{track.requester_id}</code>)\n"
            f"<b>Assistant:</b> {html.escape(assistant)}\n"
            f"<b>Source:</b> {html.escape(track.source or 'Unknown')}"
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


_autoplay_workers: set[int] = set()
_autoplay_workers_lock = threading.Lock()


def _autoplay_worker(chat_id: int, finished_track: Track, status_message=None) -> None:
    history_key = f"autoplay_history:{chat_id}"
    try:
        history = get_setting(history_key, [])
        if not isinstance(history, list):
            history = []
        next_track, recommendation_id = resolve_autoplay_track(finished_track, history)
        with queues.lock(chat_id):
            # A user may have disabled autoplay or manually started a track
            # while the recommendation was being fetched.
            if not get_setting(f"autoplay:{chat_id}", False):
                cleanup_track(next_track)
                return
            current, pending = queues.snapshot(chat_id)
            if current is not None or pending:
                cleanup_track(next_track)
                return
            players.leave(playback_chat_id(chat_id))
            start_track(chat_id, next_track)
            queues.set_current(chat_id, next_track)
            set_setting(f"voteskip_votes:{chat_id}", [])
            history.append(recommendation_id)
            set_setting(history_key, history[-50:])
        notify_track_started(chat_id, next_track)
        log.info("Autoplay started %s in chat %s via %s", next_track.title, chat_id, next_track.source or "Unknown")
        # Send a fresh Now Playing card for every autoplay track instead
        # of editing the previous track's card.
        try:
            title = html.escape(next_track.title)
            if next_track.webpage_url:
                title = f'<a href="{html.escape(next_track.webpage_url, quote=True)}">{title}</a>'
            seconds = max(0, int(next_track.duration or 0))
            if seconds:
                minutes, secs = divmod(seconds, 60)
                hours, minutes = divmod(minutes, 60)
                duration = f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"
            else:
                duration = "LIVE" if next_track.source == "Direct stream URL" else "Unavailable"
            autoplay = bool(get_setting(f"autoplay:{chat_id}", False))
            paused = bool(get_setting(f"paused:{chat_id}", False))
            keyboard_rows = [
                [
                    InlineKeyboardButton("⏭ Skip", callback_data="avym:skip", style=ButtonStyle.PRIMARY),
                    InlineKeyboardButton("⏹ Stop", callback_data="avym:stop", style=ButtonStyle.SUCCESS),
                    InlineKeyboardButton("▶️ Resume" if paused else "⏸ Pause", callback_data="avym:resume" if paused else "avym:pause", style=ButtonStyle.SUCCESS if paused else ButtonStyle.PRIMARY),
                ],
                [
                    InlineKeyboardButton("➕ Queue", callback_data="avym:queue", style=ButtonStyle.PRIMARY),
                    InlineKeyboardButton("✖ Close", callback_data="avym:close", style=ButtonStyle.DANGER),
                ],
                [InlineKeyboardButton(f"🎧 AUTOPLAY: {'ON' if autoplay else 'OFF'}", callback_data="avym:autoplay", style=ButtonStyle.SUCCESS if autoplay else ButtonStyle.PRIMARY)],
            ]
            vote_threshold = int(get_setting(f"voteskip_threshold:{chat_id}", 0) or 0)
            if vote_threshold > 0:
                vote_list = get_setting(f"voteskip_votes:{chat_id}", [])
                vote_count = len(vote_list) if isinstance(vote_list, list) else 0
                keyboard_rows.append([
                    InlineKeyboardButton(
                        f"🗳 VOTE SKIP · {vote_count}/{vote_threshold}",
                        callback_data="avym:voteskip",
                    )
                ])
            keyboard = InlineKeyboardMarkup(keyboard_rows)
            if status_message is not None:
                try:
                    status_message.delete()
                except Exception:
                    log.debug("Could not delete autoplay loading message in chat %s", chat_id)
            bot.send_message(
                chat_id,
                "🎵 <b>Started streaming</b>\n\n"
                f"<b>Title:</b> {title}\n\n"
                f"<b>Duration:</b> {duration}\n"
                "<b>Requested by:</b> <b>Autoplay</b>",
                parse_mode=ParseMode.HTML,
                reply_markup=keyboard,
                link_preview_options=LinkPreviewOptions(is_disabled=True),
            )
        except Exception:
            log.exception("Could not send autoplay Now Playing card in chat %s", chat_id)
    except Exception as exc:
        log.exception("Autoplay failed for chat %s", chat_id)
        if status_message is not None:
            try:
                status_message.edit_text("⚠️ <b>Autoplay failed:</b> " + html.escape(str(exc)[:250]), parse_mode=ParseMode.HTML)
            except Exception:
                log.exception("Could not show autoplay failure in chat %s", chat_id)
        with queues.lock(chat_id):
            current, pending = queues.snapshot(chat_id)
            if current is None and not pending:
                try:
                    players.leave(playback_chat_id(chat_id))
                except Exception:
                    log.exception("Could not leave voice chat after autoplay failure: %s", chat_id)
    finally:
        with _autoplay_workers_lock:
            _autoplay_workers.discard(chat_id)


def _start_autoplay(chat_id: int, finished_track: Track, status_message=None) -> bool:
    with _autoplay_workers_lock:
        if chat_id in _autoplay_workers:
            return False
        _autoplay_workers.add(chat_id)
    threading.Thread(
        target=_autoplay_worker,
        args=(chat_id, finished_track, status_message),
        name=f"avyra-autoplay-{chat_id}",
        daemon=True,
    ).start()
    return True


def handle_stream_end(chat_id: int, status_message=None) -> None:
    """Advance queued tracks, then use FallenAPI-style YouTube mix autoplay."""
    source_group_id = get_setting(f"channelplay_source:{chat_id}", None)
    if source_group_id:
        chat_id = int(source_group_id)
    with queues.lock(chat_id):
        current = queues.current(chat_id)
        repeat_mode = str(get_setting(f"repeat:{chat_id}", "off") or "off").lower()
        legacy_loop = bool(get_setting(f"loop:{chat_id}", False))
        if current and (repeat_mode == "track" or legacy_loop):
            try:
                start_track(chat_id, current)
                set_setting(f"voteskip_votes:{chat_id}", [])
                return
            except Exception:
                log.exception("Track repeat failed in chat %s", chat_id)
        if current and repeat_mode == "queue":
            # Put the completed song at the back; queued tracks retain their order.
            queues.add(chat_id, current)
        else:
            cleanup_track(current)
        while True:
            next_track = queues.promote_next(chat_id)
            if next_track is None:
                queues.set_current(chat_id, None)
                if current and get_setting(f"autoplay:{chat_id}", False):
                    if _start_autoplay(chat_id, current, status_message):
                        log.info("Queue empty; starting recommendation autoplay for chat %s", chat_id)
                        return
                try:
                    players.leave(playback_chat_id(chat_id))
                except Exception:
                    log.exception("Could not leave ended voice chat %s", chat_id)
                return
            try:
                start_track(chat_id, next_track)
                set_setting(f"voteskip_votes:{chat_id}", [])
                notify_track_started(chat_id, next_track)
                log.info("Auto-playing %s in %s", next_track.title, chat_id)
                return
            except Exception:
                cleanup_track(next_track)
                log.exception("Queued track failed in chat %s: %s", chat_id, next_track.title)


players.set_end_callback(handle_stream_end)
