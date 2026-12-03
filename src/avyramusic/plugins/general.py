"""Start, help and basic utility commands."""
import html
import logging
import os
import time
import shutil
import psutil
log = logging.getLogger('avyramusic.general')
from pyrogram import filters
from pyrogram.enums import ParseMode, ButtonStyle
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton, InputMediaPhoto
from ._common import *
from .. import __version__
from ..config import START_IMAGE, LOGGER_ID, UPDATES_CHANNEL, SUPPORT_GROUP, OWNER_USERNAME
from ..database.storage import register_chat

START_TEXT = (
    "<b>Welcome, {name}!</b>\n\n"
    "{bot} || Music Bot lets you stream high-quality music "
    "and video directly in Telegram voice and video chats.\n"
    "<b>Supported platforms:</b> YouTube, Spotify, Apple Music, "
    "SoundCloud, Deezer, Twitch, and many more.\n"
    "Use the buttons below to add the bot to your group or explore the available commands."
)

HELP_TEXT = (
    "<b>Welcome, {name}!</b>\n\n"
    "{bot} || Music Bot is a fast, reliable, and feature-rich "
    "music bot for Telegram voice and video chats.\n"
    "<b>Supported platforms:</b> YouTube, Spotify, Apple Music, "
    "SoundCloud, Deezer, Twitch, and many more.\n"
    "Select a category below to browse the available commands."
)

HELP_PAGES = {
    "users": (
        "<b>👥 User Commands</b>\n\n"
        "<i>Commands for group members (subject to the group's play mode/admin mode).</i>\n\n"
        "• <code>/play song name or URL</code> — Request a song\n"
        "• <code>/queue</code> — View the current queue\n"
        "• <code>/lyrics song name</code> — Search song lyrics\n"
        "• <code>/id</code> — Show your user ID and chat ID\n"
        "• <code>/help</code> — Open this command menu"
    ),
    "playlist": (
        "<b>🎵 Playlist & Music Commands</b>\n\n"
        "• <code>/play</code> — Play audio or add it to queue\n"
        "• <code>/fplay</code> — Force play (admin/authorized)\n"
        "• <code>/vplay</code> — Play video\n"
        "• <code>/fvplay</code> — Force video play\n"
        "• <code>/live URL</code> — Play a direct stream (privileged)\n"
        "• <code>/queue</code> — View and manage the queue\n"
        "• <code>/skip [count]</code> — Skip track(s)\n"
        "• <code>/remove [number]</code> — Remove a queued track\n"
        "• <code>/move from to</code> — Move a queued track\n"
        "• <code>/clear</code> — Clear upcoming tracks\n"
        "• <code>/shuffle</code> — Shuffle upcoming tracks\n"
        "• <code>/lyrics song</code> — Find lyrics\n\n"
        "<b>⏯ Playback Controls (group admins)</b>\n"
        "• <code>/pause</code> · <code>/resume</code> · <code>/stop</code> (<code>/end</code>)\n"
        "• <code>/seek 1:30</code> · <code>/seekback 10</code> · <code>/speed 1.5</code>\n"
        "• <code>/time</code> · <code>/volume 100</code> · <code>/mute</code> · <code>/unmute</code>\n"
        "• <code>/repeat off|track|queue</code> (<code>/loop</code>)"
    ),
    "autoplay": (
        "<b>🔁 Autoplay</b>\n\n"
        "Use the <b>Autoplay</b> button on the Now Playing panel to turn automatic recommendations on or off.\n"
        "When enabled, AvyraMusic finds and plays a suitable next track after the queue ends.\n"
        "Autoplay is off by default for a fresh playback."
    ),
    "devs": (
        "<b>💻 Developer & Diagnostics</b>\n\n"
        "• <code>/ping</code> — Telegram latency and system usage\n"
        "• <code>/id</code> — Show user and chat IDs\n"
        "• <code>/stats</code> — Bot statistics (owner/sudo)\n"
        "• <code>/health</code> — Runtime health (owner/sudo)\n"
        "• <code>/sysinfo</code> / <code>/system</code> — System information (owner/sudo)\n"
        "• <code>/disk</code> — Disk usage (owner/sudo)\n"
        "• <code>/ac</code> / <code>/activevc</code> — Active voice chats (owner/sudo)"
    ),
    "admins": (
        "<b>🛠 Group Admin Commands</b>\n\n"
        "<i>These commands require group administrator or authorized access.</i>\n\n"
        "• <code>/adminmode on|off|status</code> — Restrict controls to admins\n"
        "• <code>/playmode everyone|admin</code> — Set who can request music\n"
        "• <code>/settings</code> — Open interactive group settings\n"
        "• <code>/lang en|hi|bn|ur|es|fr</code> — Change group language\n"
        "• <code>/voteskip 3|5|7|off</code> — Configure vote skip\n"
        "• <code>/channelplay</code> — Configure linked-channel playback\n"
        "• <code>/auth user_id</code> / <code>/unauth user_id</code> — Authorize/revoke a user\n"
        "• <code>/authlist</code> — List authorized users"
    ),
    "owner": (
        "<b>👑 Owner & Sudo Commands</b>\n\n"
        "<i>Restricted commands. Owner-only commands are marked.</i>\n\n"
        "• <code>/addsudo user_id</code> / <code>/delsudo user_id</code> — Manage sudo (owner-only)\n"
        "• <code>/addauth user_id</code> / <code>/delauth user_id</code> — Manage global authorized users (owner-only)\n"
        "• <code>/broadcast [users|groups|both] message</code> — Broadcast (owner-only, private chat)\n"
        "• <code>/maintenance on|off|status</code> — Maintenance mode (owner-only)\n"
        "• <code>/restart</code> — Restart worker (owner-only)"
    ),
}

def _help_keyboard(page=None):
    if page:
        rows = [
            [InlineKeyboardButton("⬅️ Back", callback_data="avyra_help", style=ButtonStyle.PRIMARY)],
            [
                InlineKeyboardButton("🏠 Home", callback_data="avyra_home", style=ButtonStyle.SUCCESS),
                InlineKeyboardButton("✖️ Close", callback_data="avyra_close", style=ButtonStyle.DANGER),
            ],
        ]
    else:
        rows = [
            [
                InlineKeyboardButton("👥 Users", callback_data="avyra_help:users", style=ButtonStyle.PRIMARY),
                InlineKeyboardButton("🛠 Admins", callback_data="avyra_help:admins", style=ButtonStyle.PRIMARY),
                InlineKeyboardButton("👑 Owner", callback_data="avyra_help:owner", style=ButtonStyle.SUCCESS),
            ],
            [
                InlineKeyboardButton("🎵 Playlist", callback_data="avyra_help:playlist", style=ButtonStyle.PRIMARY),
                InlineKeyboardButton("💻 Devs", callback_data="avyra_help:devs", style=ButtonStyle.PRIMARY),
                InlineKeyboardButton("🔁 Autoplay", callback_data="avyra_help:autoplay", style=ButtonStyle.SUCCESS),
            ],
            [
                InlineKeyboardButton("🏠 Home", callback_data="avyra_home", style=ButtonStyle.SUCCESS),
                InlineKeyboardButton("✖️ Close", callback_data="avyra_close", style=ButtonStyle.DANGER),
            ],
        ]
    return InlineKeyboardMarkup(rows)

def _start_keyboard(username):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("⚡ Add Me to Your Group", url=f"https://t.me/{username}?startgroup=true", style=ButtonStyle.SUCCESS)],
        [InlineKeyboardButton("❓ Help", callback_data="avyra_help", style=ButtonStyle.PRIMARY)],
        [
            InlineKeyboardButton("📢 Updates Channel", url=UPDATES_CHANNEL, style=ButtonStyle.PRIMARY),
            InlineKeyboardButton("💬 Support Group", url=SUPPORT_GROUP, style=ButtonStyle.SUCCESS),
        ],
        [InlineKeyboardButton("👑 Owner", url=f"https://t.me/{OWNER_USERNAME}", style=ButtonStyle.SUCCESS)],
    ])

@bot.on_message(filters.command("start") & filters.private)
def start_cmd(client, message):
    if message.from_user:
        register_user(message.from_user.id)
    name = html.escape(message.from_user.first_name or "Music lover") if message.from_user else "Music lover"
    me = client.get_me()
    username = me.username
    bot_name = html.escape(me.first_name or "Music Bot")
    bot_link = f'<a href="https://t.me/{username}">{bot_name}</a>' if username else f"<b>{bot_name}</b>"
    message.reply_photo(
        START_IMAGE,
        caption=START_TEXT.format(name=name, version=__version__, bot=bot_link),
        parse_mode=ParseMode.HTML,
        reply_markup=_start_keyboard(username),
    )

    # Log every private /start event without interrupting the user's start flow.
    if LOGGER_ID and message.from_user:
        try:
            user = message.from_user
            display_name = html.escape(user.first_name or "Unknown")
            if user.last_name:
                display_name += " " + html.escape(user.last_name)
            user_link = f'<a href="tg://user?id={user.id}">{display_name}</a>'
            username_line = f"@{html.escape(user.username)}" if user.username else "<i>Not set</i>"
            language = html.escape(user.language_code or "Unknown")
            started_at = time.strftime("%d %b %Y • %H:%M:%S UTC", time.gmtime())
            client.send_message(
                LOGGER_ID,
                f"🚀 <b>NEW USER STARTED {bot_link}</b>\\n"
                "━━━━━━━━━━━━━━━━━━\\n"
                f"👤 <b>User:</b> {user_link}\\n"
                f"🔗 <b>Username:</b> {username_line}\\n"
                f"🆔 <b>User ID:</b> <code>{user.id}</code>\\n"
                f"🌐 <b>Language:</b> <code>{language}</code>\\n"
                f"🕒 <b>Started:</b> <code>{started_at}</code>\\n"
                "━━━━━━━━━━━━━━━━━━\\n"
                "🟢 <b>Status:</b> <i>Bot started successfully</i>\\n"
                f"<b>{bot_link} • USER LOGGER</b>",
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True,
            )
        except Exception:
            log.exception("Could not send new-user start notification to LOGGER_ID")

@bot.on_callback_query(filters.regex("^avyra_help(?::(users|admins|owner|playlist|devs|autoplay))?$"))
def start_help_callback(client, query):
    query.answer()
    data = query.data.split(":", 1)
    page = data[1] if len(data) > 1 else None
    me = client.get_me()
    bot_name = html.escape(me.first_name or "Music Bot")
    bot_link = '<a href="https://t.me/' + me.username + '">' + bot_name + '</a>' if me.username else '<b>' + bot_name + '</b>'
    text = HELP_PAGES.get(page, HELP_TEXT.format(name=html.escape(query.from_user.first_name or "Music lover"), bot=bot_link)) if page else HELP_TEXT.format(name=html.escape(query.from_user.first_name or "Music lover"), bot=bot_link)
    if query.message.photo:
        query.message.edit_caption(text, parse_mode=ParseMode.HTML, reply_markup=_help_keyboard(page))
    else:
        query.message.edit_text(text, parse_mode=ParseMode.HTML, reply_markup=_help_keyboard(page))

@bot.on_callback_query(filters.regex("^avyra_close$"))
def close_help_callback(_, query):
    query.answer()
    query.message.delete()


@bot.on_callback_query(filters.regex("^avyra_home$"))
def start_home_callback(client, query):
    query.answer()
    user = query.from_user
    name = html.escape(user.first_name or "Music lover")
    username = client.get_me().username
    me = client.get_me()
    bot_name = html.escape(me.first_name or "Music Bot")
    bot_link = '<a href="https://t.me/' + me.username + '">' + bot_name + '</a>' if me.username else '<b>' + bot_name + '</b>'
    caption = START_TEXT.format(name=name, version=__version__, bot=bot_link)
    keyboard = _start_keyboard(username)
    if query.message.photo:
        query.message.edit_media(
            InputMediaPhoto(media=START_IMAGE, caption=caption, parse_mode=ParseMode.HTML),
            reply_markup=keyboard,
        )
    else:
        query.message.edit_text(caption, parse_mode=ParseMode.HTML, reply_markup=keyboard)

@bot.on_message(filters.command(["help", "commands"]))
def help_cmd(client, message):
    name = html.escape(message.from_user.first_name or "Music lover") if message.from_user else "Music lover"
    me = client.get_me()
    bot_name = html.escape(me.first_name or "Music Bot")
    bot_link = '<a href="https://t.me/' + me.username + '">' + bot_name + '</a>' if me.username else '<b>' + bot_name + '</b>'
    send_reply(message, HELP_TEXT.format(name=name, bot=bot_link), parse_mode=ParseMode.HTML, reply_markup=_help_keyboard())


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
        InlineKeyboardButton("SUPPORT ↗", url=SUPPORT_GROUP, style=ButtonStyle.SUCCESS)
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
            InlineKeyboardButton("Updates Channel ↗", url=UPDATES_CHANNEL, style=ButtonStyle.PRIMARY),
            InlineKeyboardButton("Support Group ↗", url=SUPPORT_GROUP, style=ButtonStyle.SUCCESS),
        ]]),
    )


@bot.on_message(filters.new_chat_members)
def bot_added_to_group(client, message):
    me = client.get_me()
    if not any(member.id == me.id for member in (message.new_chat_members or [])):
        return

    register_chat(message.chat.id)
    log.info("AvyraMusic added to group: %s (%s)", message.chat.title, message.chat.id)

    title = html.escape(message.chat.title or "this group")
    added_by = message.from_user
    actor = html.escape(added_by.first_name) if added_by else "a group admin"
    username = me.username
    bot_name = html.escape(me.first_name or "Music Bot")
    bot_link = f'<a href="https://t.me/{username}">{bot_name}</a>' if username else f"<b>{bot_name}</b>"
    caption = (
        f"Hey {actor} 👋\n\n"
        f"Thanks for adding <b>AVYRAMUSIC</b> to <b>{title}</b>.\n\n"
        "<b>AVYRAMUSIC is now ready to play music!</b> 🎶\n\n"
        "Use <code>/play song name</code> to start streaming in your voice chat. "
        "Send <code>/help</code> to explore all commands."
    )
    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "➕ Add Me",
                url=f"https://t.me/{username}?startgroup=true",
                style=ButtonStyle.PRIMARY,
            ),
            InlineKeyboardButton(
                "💚 Support",
                url=SUPPORT_GROUP,
                style=ButtonStyle.SUCCESS,
            ),
        ],
        [
            InlineKeyboardButton(
                "🌐 Language",
                callback_data="avyra_group_language",
                style=ButtonStyle.PRIMARY,
            ),
        ],
    ])

    try:
        client.send_photo(
            chat_id=message.chat.id,
            photo=START_IMAGE,
            caption=caption,
            parse_mode=ParseMode.HTML,
            reply_markup=keyboard,
        )
    except Exception:
        log.exception("Could not send group welcome photo; trying text fallback")
        try:
            client.send_message(
                chat_id=message.chat.id,
                text=caption,
                parse_mode=ParseMode.HTML,
                reply_markup=keyboard,
            )
        except Exception:
            log.exception("Could not send group welcome message")

    if LOGGER_ID:
        try:
            group_type = (message.chat.type.value if hasattr(message.chat.type, "value") else str(message.chat.type)).replace("_", " ").title()
            group_name = (
                f'<a href="https://t.me/{message.chat.username}">{title}</a>'
                if message.chat.username
                else title
            )
            added_by_line = (
                f'<a href="tg://user?id={added_by.id}">{actor}</a>'
                if added_by
                else actor
            )
            member_count = getattr(message.chat, "members_count", None)
            details = (
                "━━━━━━━━━━━━━━━━━━\n"
                f"👥 <b>Group:</b> {group_name}\n"
                f"🆔 <b>Chat ID:</b> <code>{message.chat.id}</code>\n"
                f"🏷 <b>Type:</b> <code>{html.escape(group_type)}</code>\n"
                f"👤 <b>Added By:</b> {added_by_line}"
            )
            if member_count is not None:
                details += f"\n👨‍👩‍👧‍👦 <b>Members:</b> <code>{member_count}</code>"
            details += (
                "\n━━━━━━━━━━━━━━━━━━\n"
                "🟢 <b>Status:</b> <i>Successfully added</i>\n"
                "🎵 <b>Music services:</b> <i>Ready to use</i>\n"
                "💡 <i>Use /play in the group to start streaming.</i>\n"
                f"<b>{bot_link} • GROUP LOGGER</b>"
            )
            client.send_message(
                LOGGER_ID,
                f"🚀 <b>NEW GROUP ACTIVATED — {bot_link}</b>\n"
                f"✨ <i>{bot_link} has joined a new community</i>\n"
                + details,
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True,
            )
        except Exception:
            log.exception("Could not report new group to LOGGER_ID")


@bot.on_callback_query(filters.regex("^avyra_group_language$"))
def group_language_callback(_, query):
    query.answer(
        "To change this group's language, an admin can use: /lang en, /lang hi, /lang bn, /lang ur, /lang es or /lang fr",
        show_alert=True,
    )
