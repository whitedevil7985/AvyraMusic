"""Start, help and basic utility commands."""
import html
import logging
import os
import time
import shutil
import psutil
log = logging.getLogger('avyramusic.general')
from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton, InputMediaPhoto
from ._common import *
from .. import __version__
from ..config import START_IMAGE, LOGGER_ID, UPDATES_CHANNEL, SUPPORT_GROUP
from ..database.storage import register_chat

START_TEXT = (
    "<b>🎵 AvyraMusic</b>\n"
    "Hey {name}! 👋\n\n"
    "I stream music in your Telegram voice and video chats from YouTube, Spotify, SoundCloud, Apple Music and more.\n\n"
    "<b>Enjoy high-quality audio, fast downloads and smooth playback.</b>\n"
    "Queue, loop, shuffle, seek and control playback speed with ease.\n\n"
    "<i>Tap the buttons below to add me or explore commands.</i>\n\n"
    "<blockquote>🎧 Your music. Your vibe.\nVersion: <code>{version}</code></blockquote>"
)

HELP_TEXT = (
    "<b>📚 AvyraMusic — Help Menu</b>\n\n"
    "Browse commands by category using the buttons below.\n"
    "🌍 <b>Public</b> — commands available to users.\n"
    "🛠 <b>Admin</b> — group playback and settings controls.\n"
    "⚡ <b>Sudo</b> — bot monitoring and management.\n"
    "👑 <b>Owner</b> — restricted bot administration.\n\n"
    "<i>Tip: use /help command for command details. Need help? Contact Support.</i>"
)

HELP_PAGES = {
    "public": (
        "<b>🌍 Public Commands</b>\n\n"
        "<b>🎵 Music & Queue</b>\n"
        "• <code>/play</code> — Play a song or add it to queue\n"
        "• <code>/fplay</code> — Force play\n"
        "• <code>/vplay</code> — Play video\n"
        "• <code>/fvplay</code> — Force video play\n"
        "• <code>/live</code> — Play a direct HLS/live stream URL\n"
        "• <code>/queue</code> — View and manage the queue with buttons\n"
        "• <code>/skip</code> — Skip current track\n"
        "• <code>/remove</code> — Remove a queued track\n"
        "• <code>/move</code> — Move a queued track\n"
        "• <code>/clear</code> — Clear the queue\n"
        "• <code>/shuffle</code> — Shuffle upcoming tracks\n"
        "• <code>/lyrics</code> — Find lyrics\n"
        "• Vote using the <b>🗳 Vote Skip</b> button on Now Playing when enabled\n\n"
        "<b>⏯ Playback</b>\n"
        "• <code>/pause</code> · <code>/resume</code> · <code>/stop</code>\n"
        "• <code>/repeat</code> · <code>/seek</code> · <code>/seekback</code>\n"
        "• <code>/speed</code> · <code>/time</code> · <code>/volume</code>\n"
        "• <code>/mute</code> · <code>/unmute</code>"
    ),
    "admins": (
        "<b>🛠 Admin Commands</b>\n\n"
        "<i>Group administrators can manage playback and group settings.</i>\n\n"
        "• <code>/adminmode</code> — Set who can use music commands\n"
        "• <code>/playmode</code> — Change playback mode\n"
        "• <code>/lang</code> — Change language (en/hi/bn/ur/es/fr)\n"
        "• <code>/settings</code> — Open interactive group settings\n"
        "• <code>/voteskip</code> — Configure member vote-skip\n"
        "• <code>/channelplay</code> — Configure linked-channel playback\n"
        "• <code>/auth</code> / <code>/unauth</code> — Manage authorized users\n"
        "• <code>/authlist</code> — List authorized users"
    ),
    "sudoers": (
        "<b>⚡ Sudo Commands</b>\n\n"
        "<i>Bot-wide tools for trusted sudo users.</i>\n\n"
        "• <code>/ac</code> / <code>/activevc</code> — List active voice chats\n"
        "• <code>/stats</code> — View bot statistics\n"
        "• <code>/gban</code> / <code>/ungban</code> — Global block/unblock\n"
        "• <code>/gbanlist</code> — List globally blocked users\n"
        "• <code>/sysinfo</code> / <code>/disk</code> / <code>/health</code> / <code>/latency</code> — Diagnostics"
    ),
    "owner": (
        "<b>👑 Owner Commands</b>\n\n"
        "<i>Restricted bot administration.</i>\n\n"
        "• <code>/addsudo</code> — Grant sudo access\n"
        "• <code>/delsudo</code> — Revoke sudo access\n"
        "• <code>/broadcast [users|groups|both]</code> — Owner-only message broadcast\n"
        "• <code>/maintenance</code> — Toggle maintenance mode\n"
        "• <code>/restart</code> — Restart the worker"
    ),
}

def _help_keyboard(page=None):
    if page:
        rows = [
            [InlineKeyboardButton("⬅️ Back", callback_data="avyra_help")],
            [InlineKeyboardButton("🏠 Home", callback_data="avyra_home")],
        ]
    else:
        rows = [
            [
                InlineKeyboardButton("🛠 Admins", callback_data="avyra_help:admins"),
                InlineKeyboardButton("🌍 Public", callback_data="avyra_help:public"),
            ],
            [
                InlineKeyboardButton("👑 Owner", callback_data="avyra_help:owner"),
                InlineKeyboardButton("⚡ Sudoers", callback_data="avyra_help:sudoers"),
            ],
            [InlineKeyboardButton("⬅️ Back to Welcome", callback_data="avyra_home")],
            [
                InlineKeyboardButton("📢 Updates Channel", url=UPDATES_CHANNEL),
                InlineKeyboardButton("💬 Support Group", url=SUPPORT_GROUP),
            ],
        ]
    return InlineKeyboardMarkup(rows)

def _start_keyboard(username):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("⚡ Add Me to Your Group", url=f"https://t.me/{username}?startgroup=true")],
        [InlineKeyboardButton("❓ Help & Commands", callback_data="avyra_help")],
        [
            InlineKeyboardButton("📢 Updates Channel", url=UPDATES_CHANNEL),
            InlineKeyboardButton("💬 Support Group", url=SUPPORT_GROUP),
        ],
        [InlineKeyboardButton("👨‍💻 Developer", url="https://t.me/Vyraenix")],
    ])

@bot.on_message(filters.command("start") & filters.private)
def start_cmd(client, message):
    if message.from_user:
        register_user(message.from_user.id)
    name = html.escape(message.from_user.first_name or "Music lover") if message.from_user else "Music lover"
    username = client.get_me().username
    message.reply_photo(
        START_IMAGE,
        caption=START_TEXT.format(name=name, version=__version__),
        parse_mode=ParseMode.HTML,
        reply_markup=_start_keyboard(username),
    )

@bot.on_callback_query(filters.regex("^avyra_help(?::(admins|public|owner|sudoers))?$"))
def start_help_callback(_, query):
    query.answer()
    data = query.data.split(":", 1)
    page = data[1] if len(data) > 1 else None
    text = HELP_PAGES.get(page, HELP_TEXT) if page else HELP_TEXT
    if query.message.photo:
        query.message.edit_caption(text, parse_mode=ParseMode.HTML, reply_markup=_help_keyboard(page))
    else:
        query.message.edit_text(text, parse_mode=ParseMode.HTML, reply_markup=_help_keyboard(page))

@bot.on_callback_query(filters.regex("^avyra_home$"))
def start_home_callback(client, query):
    query.answer()
    user = query.from_user
    name = html.escape(user.first_name or "Music lover")
    username = client.get_me().username
    caption = START_TEXT.format(name=name, version=__version__)
    keyboard = _start_keyboard(username)
    if query.message.photo:
        query.message.edit_media(
            InputMediaPhoto(media=START_IMAGE, caption=caption, parse_mode=ParseMode.HTML),
            reply_markup=keyboard,
        )
    else:
        query.message.edit_text(caption, parse_mode=ParseMode.HTML, reply_markup=keyboard)

@bot.on_message(filters.command(["help", "commands"]))
def help_cmd(_, message):
    send_reply(message, HELP_TEXT, parse_mode=ParseMode.HTML, reply_markup=_help_keyboard())


@bot.on_message(filters.command("id"))
def id_cmd(_, message):
    user_line = f"User ID: <code>{message.from_user.id}</code>" if message.from_user else "User ID unavailable for anonymous admins."
    send_reply(message, f"Chat ID: <code>{message.chat.id}</code>\n{user_line}", parse_mode=ParseMode.HTML)


_PING_BOOT_TIME = time.monotonic()


def _ping_memory_percent():
    """Prefer the dyno/container memory limit over host-wide memory."""
    try:
        current_path = "/sys/fs/cgroup/memory.current"
        limit_path = "/sys/fs/cgroup/memory.max"
        if os.path.exists(current_path) and os.path.exists(limit_path):
            with open(current_path, encoding="utf-8") as stream:
                current = int(stream.read().strip())
            with open(limit_path, encoding="utf-8") as stream:
                limit_text = stream.read().strip()
            if limit_text != "max" and int(limit_text) > 0:
                return current / int(limit_text) * 100
        current_path = "/sys/fs/cgroup/memory/memory.usage_in_bytes"
        limit_path = "/sys/fs/cgroup/memory/memory.limit_in_bytes"
        if os.path.exists(current_path) and os.path.exists(limit_path):
            with open(current_path, encoding="utf-8") as stream:
                current = int(stream.read().strip())
            with open(limit_path, encoding="utf-8") as stream:
                limit = int(stream.read().strip())
            if 0 < limit < (1 << 60):
                return current / limit * 100
    except (OSError, ValueError):
        pass
    return psutil.virtual_memory().percent


def _pytgcalls_ping():
    for player in players.players:
        if not callable(getattr(player.calls, "ping", None)):
            continue
        try:
            result = players._submit(players._invoke(player.calls, "ping"), timeout=5)
            if isinstance(result, (int, float)):
                return f"{float(result):.3f}ms"
            if isinstance(result, dict):
                value = result.get("ping") or result.get("latency")
                if isinstance(value, (int, float)):
                    return f"{float(value):.3f}ms"
        except Exception:
            log.debug("Could not read PyTgCalls ping", exc_info=True)
    return "N/A"


@bot.on_message(filters.command("ping"))
def ping_cmd(_, message):
    started = time.perf_counter()
    try:
        bot.get_me()
        telegram_ping = (time.perf_counter() - started) * 1000
        ping_text = f"<b>{telegram_ping:.3f}ms</b>"
    except Exception:
        ping_text = "<b>Unavailable</b>"

    uptime = int(time.monotonic() - _PING_BOOT_TIME)
    hours, remainder = divmod(uptime, 3600)
    minutes, seconds = divmod(remainder, 60)
    uptime_text = f"{hours}h:{minutes}m:{seconds}s"
    try:
        ram_percent = _ping_memory_percent()
    except Exception:
        ram_percent = 0.0
    try:
        cpu_percent = psutil.cpu_percent(interval=0.2)
    except Exception:
        cpu_percent = 0.0
    try:
        disk = shutil.disk_usage("/")
        disk_percent = disk.used / disk.total * 100 if disk.total else 0.0
    except Exception:
        disk_percent = 0.0

    response = (
        f"● <b>PING :</b> {ping_text}\n\n"
        "<u><b>Avyra Music STATISTICS :</b></u>\n\n"
        f"● <b>UPTIME :</b> <b>{uptime_text}</b>\n"
        f"● <b>RAM USAGE :</b> <b>{ram_percent:.1f}%</b>\n"
        f"● <b>CPU USAGE :</b> <b>{cpu_percent:.1f}%</b>\n"
        f"● <b>DISK USAGE :</b> <b>{disk_percent:.1f}%</b>\n"
        f"● <b>PY-TGCALLS :</b> <b>{_pytgcalls_ping()}</b>"
    )
    keyboard = InlineKeyboardMarkup([[
        InlineKeyboardButton("SUPPORT ↗", url=SUPPORT_GROUP)
    ]])
    send_reply(message, response, parse_mode=ParseMode.HTML, reply_markup=keyboard)



@bot.on_message(filters.command("start") & filters.group)
def start_group_cmd(_, message):
    register_chat(message.chat.id)
    send_reply(
        message,
        "<b>I stream music in your Telegram voice &amp; video chats from YouTube, Spotify, SoundCloud, Apple Music and more — with queue, loop, shuffle, seek and speed control.</b>\n\n"
        "<blockquote>💗 <i>Try a command... if you think you can handle me 😉</i> 💗</blockquote>",
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("Updates Channel ↗", url=UPDATES_CHANNEL),
            InlineKeyboardButton("Support Group ↗", url=SUPPORT_GROUP),
        ]]),
    )


@bot.on_message(filters.new_chat_members)
def bot_added_to_group(_, message):
    me = bot.get_me()
    if not any(member.id == me.id for member in (message.new_chat_members or [])):
        return
    register_chat(message.chat.id)
    log.info("AvyraMusic added to group: %s (%s)", message.chat.title, message.chat.id)
    if LOGGER_ID:
        try:
            title = html.escape(message.chat.title or "Telegram group")
            added_by = message.from_user
            actor = html.escape(added_by.first_name) if added_by else "Unknown"
            bot.send_message(
                LOGGER_ID,
                "🟢 <b>AVYRAMUSIC ADDED TO GROUP</b>\n"
                f"👥 <b>Group:</b> {title}\n"
                f"🆔 <code>{message.chat.id}</code>\n"
                f"👤 <b>Added by:</b> {actor}",
                parse_mode=ParseMode.HTML,
            )
        except Exception:
            log.exception("Could not report new group to LOGGER_ID")
