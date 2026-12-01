from __future__ import annotations

import html
import logging

from pyrogram import Client, filters
from pyrogram.enums import ChatMemberStatus
from pytgcalls import idle

from . import __version__
from .config import API_ID, API_HASH, BOT_TOKEN, OWNER_ID, STRING_SESSIONS, LOG_LEVEL
from .downloader import resolve_track, resolve_video_track, resolve_telegram_audio
import os
from .playback import PlaybackManager
from .queue import queues, Track
from .storage import add_access, remove_access, has_access, get_setting, set_setting, stats as storage_stats, register_user, get_users
from .i18n import translate

logging.basicConfig(level=getattr(logging, LOG_LEVEL, logging.INFO), format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
log = logging.getLogger("noxmusic")

bot = Client("noxmusic_bot", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)
players = PlaybackManager(API_ID, API_HASH, STRING_SESSIONS)


def send_reply(message, text, *args, **kwargs):
    """Send a response in the language configured for this group."""
    return message.reply_text(translate(message.chat.id, text, get_setting(f"language:{message.chat.id}", "en")), *args, **kwargs)


def edit_status(message, status, text, *args, **kwargs):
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
                log.info("Auto-playing %s in %s", next_track.title, chat_id)
                return
            except Exception:
                cleanup_track(next_track)
                log.exception("Queued track failed in chat %s: %s", chat_id, next_track.title)


players.set_end_callback(handle_stream_end)


@bot.on_message(filters.command("start") & filters.private)
def start_cmd(_, message):
    if message.from_user:
        register_user(message.from_user.id)
    send_reply(message, 
        "<b>🎧 NoxMusic</b>\n\nYour group voice-chat music companion.\n\n"
        "Add me and an assistant account to your group, start a voice chat, then use <code>/play song name</code>.\n\n"
        f"<i>Version {__version__}</i>",
        parse_mode="html",
    )


@bot.on_message(filters.command(["help", "commands"]))
def help_cmd(_, message):
    send_reply(message, 
        "<b>🎧 NoxMusic Commands</b>\n\n"
        "<b>Music</b>\n"
        "/play &lt;query&gt; — play or queue audio\n"
        "/fplay &lt;query&gt; — force play and clear queue\n"
        "/vplay &lt;query&gt; — play video\n"
        "/fvplay &lt;query&gt; — force video playback\n"
        "/queue, /skip, /remove, /move, /clear\n\n"
        "<b>Playback</b>\n"
        "/pause, /resume, /stop, /loop on|off\n"
        "/volume 1-200, /mute, /unmute\n\n"
        "<b>Settings</b>\n"
        "/playmode everyone|admin, /adminmode on|off, /lang en|hi\n\n"
        "Reply to an audio/voice file with /play to stream it.",
        parse_mode="html",
    )


@bot.on_message(filters.command("id"))
def id_cmd(_, message):
    user_line = f"User ID: <code>{message.from_user.id}</code>" if message.from_user else "User ID unavailable for anonymous admins."
    send_reply(message, f"Chat ID: <code>{message.chat.id}</code>\n{user_line}", parse_mode="html")


@bot.on_message(filters.command("ping"))
def ping_cmd(_, message):
    send_reply(message, f"<b>⚡ NoxMusic is online</b> · assistants: <b>{len(players.players)}</b>", parse_mode="html")


@bot.on_message(filters.command(["play", "fplay", "vplay", "fvplay"]) & filters.group)
def play_cmd(_, message):
    if not message.from_user:
        return send_reply(message, "Anonymous admins cannot request tracks. Send the command from your personal account.")
    if len(message.command) < 2 and not message.reply_to_message:
        return send_reply(message, "Usage: <code>/play song name or URL</code>", parse_mode="html")
    if get_setting("maintenance", False) and message.from_user.id != OWNER_ID:
        return send_reply(message, "🛠 NoxMusic is under maintenance. Please try again later.")
    command_name = message.command[0].lower().split("@", 1)[0]
    if command_name in ("fplay", "fvplay") and not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins and authorized users can force-play.")
    if get_setting(f"playmode:{message.chat.id}", "everyone") == "admin" and not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins and authorized users can play music.")
    if not players.available:
        return send_reply(message, "Assistant session missing. Configure <code>STRING_SESSIONS</code> first.", parse_mode="html")
    query = " ".join(message.command[1:]).strip()
    replied = message.reply_to_message
    if not query and not replied:
        return send_reply(message, "Reply to an audio file or use <code>/play song name</code>.", parse_mode="html")
    status = send_reply(message, "<b>🔎 Finding your track…</b>", parse_mode="html")
    track = None
    try:
        requester_name = message.from_user.first_name or "Listener"
        command = command_name
        if not query and replied:
            track = resolve_telegram_audio(bot, replied, message.from_user.id, requester_name)
        elif command in ("vplay", "fvplay"):
            track = resolve_video_track(query, message.from_user.id, requester_name)
        else:
            track = resolve_track(query, message.from_user.id, requester_name)
        chat_id = message.chat.id
        with queues.lock(chat_id):
            current, pending = queues.snapshot(chat_id)
            force = command_name in ("fplay", "fvplay")
            if current is None or force:
                try:
                    start_track(chat_id, track)
                    if force:
                        queues.clear(chat_id)
                        cleanup_track(current)
                        for queued in pending:
                            cleanup_track(queued)
                    queues.set_current(chat_id, track)
                    edit_status(message, status, 
                        f"<b>▶️ Now Playing</b>\n{html.escape(track.title)}\n\nRequested by {mention(message.from_user)}",
                        parse_mode="html",
                    )
                except Exception as exc:
                    cleanup_track(track)
                    edit_status(message, status, f"Couldn't start voice chat: <code>{html.escape(str(exc)[:300])}</code>", parse_mode="html")
            else:
                position = queues.add(chat_id, track)
                edit_status(message, status, f"<b>➕ Added to queue</b>\n{html.escape(track.title)}\nPosition: <b>{position}</b>", parse_mode="html")
    except Exception as exc:
        cleanup_track(track)
        log.exception("Track resolution failed")
        edit_status(message, status, f"Couldn't find that track: <code>{html.escape(str(exc)[:250])}</code>", parse_mode="html")


@bot.on_message(filters.command("queue") & filters.group)
def queue_cmd(_, message):
    current, pending = queues.snapshot(message.chat.id)
    if not current and not pending:
        return send_reply(message, "The queue is empty.")
    lines = ["<b>🎶 NoxMusic Queue</b>"]
    if current:
        lines.append(f"\n<b>▶️ Now:</b> {html.escape(current.title)}")
    for index, track in enumerate(pending[:10], 1):
        lines.append(f"\n<code>{index}.</code> {html.escape(track.title)}")
    if len(pending) > 10:
        lines.append(f"\n…and {len(pending) - 10} more")
    send_reply(message, "".join(lines), parse_mode="html")


@bot.on_message(filters.command("skip") & filters.group)
def skip_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can skip tracks.")
    chat_id = message.chat.id
    with queues.lock(chat_id):
        next_track = queues.peek_next(chat_id)
        current = queues.current(chat_id)
        try:
            if next_track:
                start_track(chat_id, next_track)
                queues.promote_next(chat_id)
                cleanup_track(current)
                send_reply(message, f"⏭️ Skipped. Now playing: <b>{html.escape(next_track.title)}</b>", parse_mode="html")
            else:
                players.leave(chat_id)
                queues.clear(chat_id)
                cleanup_track(current)
                send_reply(message, "⏹️ Queue finished. Left the voice chat.")
        except Exception as exc:
            send_reply(message, f"Skip failed: <code>{html.escape(str(exc)[:250])}</code>", parse_mode="html")


def parse_timestamp(value: str) -> int:
    parts = value.strip().split(":")
    if not 1 <= len(parts) <= 3 or any(not part.isdigit() for part in parts):
        raise ValueError("Use seconds, MM:SS, or HH:MM:SS.")
    numbers = [int(part) for part in parts]
    if len(numbers) == 1:
        total = numbers[0]
    elif len(numbers) == 2:
        if numbers[1] >= 60:
            raise ValueError("Seconds must be below 60.")
        total = numbers[0] * 60 + numbers[1]
    else:
        if numbers[1] >= 60 or numbers[2] >= 60:
            raise ValueError("Minutes and seconds must be below 60.")
        total = numbers[0] * 3600 + numbers[1] * 60 + numbers[2]
    return total


def format_timestamp(seconds: int) -> str:
    seconds = max(0, int(seconds))
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


@bot.on_message(filters.command("seek") & filters.group)
def seek_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can seek playback.")
    current = queues.current(message.chat.id)
    if not current:
        return send_reply(message, "Nothing is playing right now.")
    if current.duration <= 0:
        return send_reply(message, "Seeking is unavailable for live streams.")
    try:
        if len(message.command) < 2:
            raise ValueError("Usage: /seek 90 or /seek 1:30")
        target = parse_timestamp(message.command[1])
        if target >= current.duration:
            raise ValueError("Seek position must be before the track ends.")
        players.seek(message.chat.id, current, target)
        send_reply(message, f"⏩ Seeked to <b>{format_timestamp(target)}</b>.", parse_mode="html")
    except Exception as exc:
        send_reply(message, f"Seek failed: <code>{html.escape(str(exc))}</code>", parse_mode="html")


@bot.on_message(filters.command("seekback") & filters.group)
def seekback_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can seek playback.")
    current = queues.current(message.chat.id)
    if not current:
        return send_reply(message, "Nothing is playing right now.")
    try:
        seconds = parse_timestamp(message.command[1]) if len(message.command) > 1 else 10
        if seconds <= 0:
            raise ValueError("Seek-back duration must be positive.")
        target = max(0, players.current_time(message.chat.id) - seconds)
        players.seek(message.chat.id, current, target)
        send_reply(message, f"⏪ Rewound to <b>{format_timestamp(target)}</b>.", parse_mode="html")
    except Exception as exc:
        send_reply(message, f"Seek-back failed: <code>{html.escape(str(exc))}</code>", parse_mode="html")


@bot.on_message(filters.command("speed") & filters.group)
def speed_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can change playback speed.")
    current = queues.current(message.chat.id)
    if not current:
        return send_reply(message, "Nothing is playing right now.")
    try:
        if len(message.command) < 2:
            raise ValueError("Usage: /speed 0.5|0.75|1|1.25|1.5|1.75|2")
        speed = float(message.command[1].lower().replace("x", ""))
        if speed not in (0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0):
            raise ValueError("Choose a speed from 0.5x to 2x.")
        players.set_speed(message.chat.id, current, speed)
        send_reply(message, f"⏩ Playback speed set to <b>{speed:g}x</b>.", parse_mode="html")
    except Exception as exc:
        send_reply(message, f"Speed change failed: <code>{html.escape(str(exc))}</code>", parse_mode="html")


@bot.on_message(filters.command("time") & filters.group)
def time_cmd(_, message):
    current = queues.current(message.chat.id)
    if not current:
        return send_reply(message, "Nothing is playing right now.")
    try:
        position = players.current_time(message.chat.id)
        duration = format_timestamp(current.duration) if current.duration else "LIVE"
        send_reply(message, f"⏱ <b>{format_timestamp(position)} / {duration}</b> · {html.escape(current.title)}", parse_mode="html")
    except Exception as exc:
        send_reply(message, f"Time lookup failed: <code>{html.escape(str(exc))}</code>", parse_mode="html")


@bot.on_message(filters.command("pause") & filters.group)
def pause_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can pause playback.")
    try:
        players.call_action(message.chat.id, "pause")
        send_reply(message, "⏸️ Playback paused.")
    except Exception as exc:
        send_reply(message, f"Pause failed: <code>{html.escape(str(exc)[:250])}</code>", parse_mode="html")


@bot.on_message(filters.command("resume") & filters.group)
def resume_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can resume playback.")
    try:
        players.call_action(message.chat.id, "resume")
        send_reply(message, "▶️ Playback resumed.")
    except Exception as exc:
        send_reply(message, f"Resume failed: <code>{html.escape(str(exc)[:250])}</code>", parse_mode="html")


@bot.on_message(filters.command(["stop", "end"]) & filters.group)
def stop_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can stop playback.")
    chat_id = message.chat.id
    try:
        current, pending = queues.snapshot(chat_id)
        players.leave(chat_id)
        queues.clear(chat_id)
        cleanup_track(current)
        for item in pending:
            cleanup_track(item)
        send_reply(message, "⏹️ Playback stopped and queue cleared.")
    except Exception as exc:
        send_reply(message, f"Stop failed: <code>{html.escape(str(exc)[:250])}</code>", parse_mode="html")




@bot.on_message(filters.command("remove") & filters.group)
def remove_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can edit the queue.")
    try:
        position = int(message.command[1]) if len(message.command) > 1 else 0
        track = queues.remove_at(message.chat.id, position)
        cleanup_track(track)
        send_reply(message, f"🗑 Removed: <b>{html.escape(track.title)}</b>", parse_mode="html")
    except (ValueError, IndexError) as exc:
        send_reply(message, f"Remove failed: <code>{html.escape(str(exc))}</code>", parse_mode="html")


@bot.on_message(filters.command("move") & filters.group)
def move_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can edit the queue.")
    try:
        source, target = int(message.command[1]), int(message.command[2])
        queues.move(message.chat.id, source, target)
        send_reply(message, f"↕️ Moved queue item {source} to {target}.")
    except (ValueError, IndexError) as exc:
        send_reply(message, f"Move failed: <code>{html.escape(str(exc))}</code>", parse_mode="html")


@bot.on_message(filters.command("clear") & filters.group)
def clear_queue_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can clear the queue.")
    _, pending = queues.snapshot(message.chat.id)
    count = queues.clear_pending(message.chat.id)
    for track in pending:
        cleanup_track(track)
    send_reply(message, f"🧹 Cleared {count} pending track(s). Current playback continues.")


@bot.on_message(filters.command("loop") & filters.group)
def loop_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can change loop mode.")
    value = message.command[1].lower() if len(message.command) > 1 else "on"
    if value not in ("on", "off"):
        return send_reply(message, "Usage: /loop on|off")
    enabled = value == "on"
    set_setting(f"loop:{message.chat.id}", enabled)
    send_reply(message, f"🔁 Loop mode: <b>{'ON' if enabled else 'OFF'}</b>", parse_mode="html")


@bot.on_message(filters.command("volume") & filters.group)
def volume_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can change volume.")
    try:
        volume = int(message.command[1])
        if not 1 <= volume <= 200:
            raise ValueError("Volume must be between 1 and 200")
        players.call_action(message.chat.id, "change_volume_call", volume)
        send_reply(message, f"🔊 Volume set to <b>{volume}%</b>.", parse_mode="html")
    except (ValueError, IndexError, RuntimeError) as exc:
        send_reply(message, f"Volume failed: <code>{html.escape(str(exc))}</code>", parse_mode="html")


@bot.on_message(filters.command("mute") & filters.group)
def mute_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can mute playback.")
    try:
        players.call_action(message.chat.id, "change_volume_call", 0)
        send_reply(message, "🔇 Playback muted.")
    except Exception as exc:
        send_reply(message, f"Mute failed: <code>{html.escape(str(exc)[:200])}</code>", parse_mode="html")


@bot.on_message(filters.command("unmute") & filters.group)
def unmute_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can unmute playback.")
    try:
        players.call_action(message.chat.id, "change_volume_call", 100)
        send_reply(message, "🔊 Playback unmuted.")
    except Exception as exc:
        send_reply(message, f"Unmute failed: <code>{html.escape(str(exc)[:200])}</code>", parse_mode="html")


def _target_user(message) -> int | None:
    if message.reply_to_message and message.reply_to_message.from_user:
        return message.reply_to_message.from_user.id
    if len(message.command) > 1:
        try:
            return int(message.command[1])
        except ValueError:
            return None
    return None


@bot.on_message(filters.command(["addsudo", "delsudo", "addauth", "delauth"]))
def access_cmd(_, message):
    if not message.from_user or message.from_user.id != OWNER_ID:
        return send_reply(message, "This command is owner-only.")
    target = _target_user(message)
    if target is None:
        return send_reply(message, "Reply to a user or provide a numeric user ID.")
    command = message.command[0].lower()
    kind = "sudo" if "sudo" in command else "auth"
    if command.startswith("add"):
        add_access(kind, target)
        send_reply(message, f"✅ Added <code>{target}</code> to {kind} users.", parse_mode="html")
    else:
        remove_access(kind, target)
        send_reply(message, f"✅ Removed <code>{target}</code> from {kind} users.", parse_mode="html")


@bot.on_message(filters.command("maintenance"))
def maintenance_cmd(_, message):
    if not message.from_user or message.from_user.id != OWNER_ID:
        return send_reply(message, "This command is owner-only.")
    value = message.command[1].lower() if len(message.command) > 1 else "status"
    if value in ("on", "enable"):
        set_setting("maintenance", True)
    elif value in ("off", "disable"):
        set_setting("maintenance", False)
    elif value != "status":
        return send_reply(message, "Usage: /maintenance on|off|status")
    state = "ON" if get_setting("maintenance", False) else "OFF"
    send_reply(message, f"🛠 Maintenance mode: <b>{state}</b>", parse_mode="html")


@bot.on_message(filters.command("adminmode") & filters.group)
def adminmode_cmd(_, message):
    if not message.from_user or message.from_user.id != OWNER_ID:
        return send_reply(message, "This command is owner-only.")
    value = message.command[1].lower() if len(message.command) > 1 else "status"
    if value in ("on", "enable"):
        set_setting(f"adminmode:{message.chat.id}", True)
    elif value in ("off", "disable"):
        set_setting(f"adminmode:{message.chat.id}", False)
    elif value != "status":
        return send_reply(message, "Usage: /adminmode on|off|status")
    state = "ON" if get_setting(f"adminmode:{message.chat.id}", True) else "OFF"
    send_reply(message, f"🔐 Admin-only controls: <b>{state}</b>", parse_mode="html")


@bot.on_message(filters.command("playmode") & filters.group)
def playmode_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins or authorized users can change play mode.")
    value = message.command[1].lower() if len(message.command) > 1 else "everyone"
    if value not in ("everyone", "admin"):
        return send_reply(message, "Usage: /playmode everyone|admin")
    set_setting(f"playmode:{message.chat.id}", value)
    send_reply(message, f"🎚 Play mode set to <b>{value}</b>.", parse_mode="html")


@bot.on_message(filters.command("stats"))
def stats_cmd(_, message):
    data = storage_stats()
    active = sum(len(player.active_chats) for player in players.players)
    send_reply(message, 
        "<b>📊 NoxMusic Stats</b>\n"
        f"Assistants: <code>{len(players.players)}</code>\n"
        f"Active voice chats: <code>{active}</code>\n"
        f"Sudo users: <code>{data['sudo']}</code>\n"
        f"Authorized users: <code>{data['auth']}</code>\n"
        f"Stored settings: <code>{data['settings']}</code>\n"
        f"Registered users: <code>{data['users']}</code>",
        parse_mode="html",
    )


def main() -> None:
    if not players.available:
        log.warning("STRING_SESSIONS is empty; voice playback is disabled")
    else:
        players.start()
        log.info("Started %s assistant account(s)", len(players.players))
    bot.start()
    log.info("NoxMusic bot started")
    idle()
    bot.stop()
    players.stop()


@bot.on_message(filters.command("lang") & filters.group)
def lang_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can change the language.")
    value = message.command[1].lower() if len(message.command) > 1 else "status"
    if value in ("en", "english"):
        set_setting(f"language:{message.chat.id}", "en")
    elif value in ("hi", "hindi"):
        set_setting(f"language:{message.chat.id}", "hi")
    elif value != "status":
        return send_reply(message, "Usage: /lang en|hi")
    current = get_setting(f"language:{message.chat.id}", "en")
    send_reply(message, f"🌐 Group language: <b>{'Hindi' if current == 'hi' else 'English'}</b>", parse_mode="html")


@bot.on_message(filters.command("broadcast") & filters.private)
def broadcast_cmd(_, message):
    if not message.from_user or message.from_user.id != OWNER_ID:
        return send_reply(message, "This command is owner-only.")
    body = " ".join(message.command[1:]).strip()
    source = message.reply_to_message if not body else None
    if not body and source is None:
        return send_reply(message, "Usage: /broadcast your message (or reply to any message/media).")
    users = get_users()
    status = send_reply(message, f"📢 Broadcasting to {len(users)} registered users…")
    sent = failed = 0
    for user_id in users:
        try:
            if source is not None:
                bot.copy_message(chat_id=user_id, from_chat_id=source.chat.id, message_id=source.id)
            else:
                bot.send_message(user_id, body, disable_web_page_preview=True)
            sent += 1
        except Exception as exc:
            failed += 1
            log.info("Broadcast to %s failed: %s", user_id, exc)
    edit_status(message, status, f"📢 Broadcast finished.\n✅ Sent: {sent}\n❌ Failed: {failed}")


if __name__ == "__main__":
    main()
