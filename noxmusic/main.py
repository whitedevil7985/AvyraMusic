from __future__ import annotations
import logging
import shlex
import sys
from pyrogram import Client, filters
from pyrogram.enums import ChatMemberStatus
from pytgcalls import PyTgCalls, idle
from . import __version__
from .config import API_ID, API_HASH, BOT_TOKEN, OWNER_ID, STRING_SESSIONS, LOG_LEVEL
from .downloader import resolve_track
from .queue import queues, Track

logging.basicConfig(level=getattr(logging, LOG_LEVEL, logging.INFO), format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
log = logging.getLogger("noxmusic")

bot = Client("noxmusic_bot", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)
# One assistant is started in this first milestone. Multi-assistant selection is isolated
# as a follow-up module; do not share a queue between separate bot identities.
assistant = Client("noxmusic_assistant", api_id=API_ID, api_hash=API_HASH, session_string=STRING_SESSIONS[0]) if STRING_SESSIONS else None
calls = PyTgCalls(assistant) if assistant else None


def mention(user) -> str:
    name = (user.first_name or "Listener").replace("<", "&lt;").replace(">", "&gt;")
    return f"[{name}](tg://user?id={user.id})"


def is_admin(client: Client, chat_id: int, user_id: int) -> bool:
    if user_id == OWNER_ID:
        return True
    try:
        member = client.get_chat_member(chat_id, user_id)
        return member.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
    except Exception:
        return False


def invoke_call(method_names: tuple[str, ...], chat_id: int):
    if calls is None:
        raise RuntimeError("No assistant session configured. Add STRING_SESSIONS to the environment.")
    for name in method_names:
        method = getattr(calls, name, None)
        if callable(method):
            return method(chat_id)
    raise RuntimeError(f"This PyTgCalls version does not expose any of: {', '.join(method_names)}")


def start_track(chat_id: int, track: Track) -> None:
    if calls is None:
        raise RuntimeError("No assistant session configured. Add STRING_SESSIONS to the environment.")
    calls.play(chat_id, track.url)


@bot.on_message(filters.command("start") & filters.private)
def start_cmd(_, message):
    message.reply_text(
        "<b>🎧 NoxMusic</b>\n\nYour group voice-chat music companion.\n\n"
        "Add me and an assistant account to your group, start a voice chat, then use <code>/play song name</code>.\n\n"
        f"<i>Version {__version__}</i>",
        parse_mode="html",
    )


@bot.on_message(filters.command("ping"))
def ping_cmd(_, message):
    message.reply_text("<b>⚡ NoxMusic is online</b>", parse_mode="html")


@bot.on_message(filters.command(["play", "fplay"]) & filters.group)
def play_cmd(_, message):
    if len(message.command) < 2 and not message.reply_to_message:
        return message.reply_text("Usage: <code>/play song name or URL</code>", parse_mode="html")
    if calls is None:
        return message.reply_text("Assistant session missing. Configure <code>STRING_SESSIONS</code> first.", parse_mode="html")
    query = " ".join(message.command[1:]).strip()
    if not query and message.reply_to_message:
        media = message.reply_to_message.audio or message.reply_to_message.document or message.reply_to_message.video
        if media:
            return message.reply_text("Telegram media streaming is being added in the next playback milestone.")
    status = message.reply_text("<b>🔎 Finding your track…</b>", parse_mode="html")
    try:
        track = resolve_track(query, message.from_user.id, message.from_user.first_name or "Listener")
        chat_id = message.chat.id
        with queues.lock(chat_id):
            current, pending = queues.snapshot(chat_id)
            if current is None:
                try:
                    start_track(chat_id, track)
                    # Set current only after the call adapter accepts the stream.
                    queues.set_current(chat_id, track)
                    status.edit_text(f"<b>▶️ Now Playing</b>\n{track.title}\n\nRequested by {mention(message.from_user)}", parse_mode="html")
                except Exception as exc:
                    status.edit_text(f"Couldn't start voice chat: <code>{str(exc)[:300]}</code>", parse_mode="html")
            else:
                position = queues.add(chat_id, track)
                status.edit_text(f"<b>➕ Added to queue</b>\n{track.title}\nPosition: <b>{position}</b>", parse_mode="html")
    except Exception as exc:
        log.exception("Track resolution failed")
        status.edit_text(f"Couldn't find that track: <code>{str(exc)[:250]}</code>", parse_mode="html")


@bot.on_message(filters.command("queue") & filters.group)
def queue_cmd(_, message):
    current, pending = queues.snapshot(message.chat.id)
    if not current and not pending:
        return message.reply_text("The queue is empty.")
    lines = ["<b>🎶 NoxMusic Queue</b>"]
    if current:
        lines.append(f"\n<b>▶️ Now:</b> {current.title}")
    for index, track in enumerate(pending[:10], 1):
        lines.append(f"\n<code>{index}.</code> {track.title}")
    if len(pending) > 10:
        lines.append(f"\n…and {len(pending) - 10} more")
    message.reply_text("".join(lines), parse_mode="html")


@bot.on_message(filters.command("skip") & filters.group)
def skip_cmd(_, message):
    if not is_admin(bot, message.chat.id, message.from_user.id):
        return message.reply_text("Only group admins can skip tracks.")
    chat_id = message.chat.id
    with queues.lock(chat_id):
        next_track = queues.peek_next(chat_id)
        try:
            if next_track:
                start_track(chat_id, next_track)
                queues.promote_next(chat_id)
                safe_title = next_track.title.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                message.reply_text(f"⏭️ Skipped. Now playing: <b>{safe_title}</b>", parse_mode="html")
            else:
                invoke_call(("leave_call", "stop", "stop_stream"), chat_id)
                message.reply_text("⏹️ Queue finished. Left the voice chat.")
        except Exception as exc:
            message.reply_text(f"Skip failed: <code>{str(exc)[:250]}</code>", parse_mode="html")


@bot.on_message(filters.command("pause") & filters.group)
def pause_cmd(_, message):
    if not is_admin(bot, message.chat.id, message.from_user.id):
        return message.reply_text("Only group admins can pause playback.")
    try:
        invoke_call(("pause", "pause_stream"), message.chat.id)
        message.reply_text("⏸️ Playback paused.")
    except Exception as exc:
        message.reply_text(f"Pause failed: <code>{str(exc)[:250]}</code>", parse_mode="html")


@bot.on_message(filters.command("resume") & filters.group)
def resume_cmd(_, message):
    if not is_admin(bot, message.chat.id, message.from_user.id):
        return message.reply_text("Only group admins can resume playback.")
    try:
        invoke_call(("resume", "resume_stream"), message.chat.id)
        message.reply_text("▶️ Playback resumed.")
    except Exception as exc:
        message.reply_text(f"Resume failed: <code>{str(exc)[:250]}</code>", parse_mode="html")


@bot.on_message(filters.command(["stop", "end"]) & filters.group)
def stop_cmd(_, message):
    if not is_admin(bot, message.chat.id, message.from_user.id):
        return message.reply_text("Only group admins can stop playback.")
    chat_id = message.chat.id
    try:
        invoke_call(("leave_call", "stop", "stop_stream"), chat_id)
        queues.clear(chat_id)
        message.reply_text("⏹️ Playback stopped and queue cleared.")
    except Exception as exc:
        message.reply_text(f"Stop failed: <code>{str(exc)[:250]}</code>", parse_mode="html")


def main() -> None:
    if assistant is None or calls is None:
        log.warning("STRING_SESSIONS is empty; bot commands will run but voice playback is disabled")
    else:
        assistant.start()
        calls.start()
        log.info("Assistant and voice-call client started")
    bot.start()
    log.info("NoxMusic bot started")
    idle()
    bot.stop()
    if calls:
        calls.stop()
    if assistant:
        assistant.stop()


if __name__ == "__main__":
    main()
