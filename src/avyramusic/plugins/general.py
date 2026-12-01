"""Start, help and basic utility commands."""
import html
from pyrogram import filters
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from ._common import *
from .. import __version__

START_TEXT = (
    "╭━━━〔 <b>🎧 AVYRAMUSIC</b> 〕━━━╮\n"
    "┃\n"
    "┃  <b>Your music. Your vibe.</b> 🎶\n"
    "┃  Premium group voice-chat experience\n"
    "┃\n"
    "╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
    "Hey {name}! 👋\n"
    "Welcome to <b>AvyraMusic</b> — bring your group's\n"
    "favourite tracks to Telegram voice chats.\n\n"
    "<b>✨ What you can do</b>\n"
    "├ 🎵  Play songs with smart search\n"
    "├ 📋  Manage your music queue\n"
    "├ ⚡  Skip, pause, resume & control playback\n"
    "└ 🤖  Multi-assistant voice streaming\n\n"
    "<i>Add me to your group, start a voice chat,\n"
    "and send</i> <code>/play song name</code> <i>to begin.</i>\n\n"
    "<blockquote>🚀 <b>Made for music lovers.</b>\n"
    "Version: <code>{version}</code></blockquote>"
)

HELP_TEXT = (
    "╭━━━〔 <b>🎛️ AVYRAMUSIC HELP</b> 〕━━━╮\n\n"
    "<b>🎵 Music & Queue</b>\n"
    "• <code>/play</code> — Play a song or add it to queue\n"
    "• <code>/fplay</code> — Force play\n"
    "• <code>/vplay</code> — Play video\n"
    "• <code>/queue</code> — View upcoming tracks\n"
    "• <code>/skip</code> — Skip current track\n"
    "• <code>/remove</code>, <code>/move</code>, <code>/clear</code>\n\n"
    "<b>⏯️ Playback Controls</b>\n"
    "• <code>/pause</code> · <code>/resume</code> · <code>/stop</code>\n"
    "• <code>/loop</code> · <code>/seek</code> · <code>/seekback</code>\n"
    "• <code>/volume</code> · <code>/mute</code> · <code>/unmute</code>\n\n"
    "<b>⚙️ Settings</b>\n"
    "• <code>/playmode</code> · <code>/adminmode</code> · <code>/lang</code>\n\n"
    "<i>Tip: Reply to an audio or voice message with</i> <code>/play</code>."
)

@bot.on_message(filters.command("start") & filters.private)
def start_cmd(client, message):
    if message.from_user:
        register_user(message.from_user.id)
    name = html.escape(message.from_user.first_name or "Music lover") if message.from_user else "Music lover"
    username = client.get_me().username
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("➕ Add to Group", url=f"https://t.me/{username}?startgroup=true")],
        [
            InlineKeyboardButton("📖 Help & Commands", callback_data="avyra_help"),
            InlineKeyboardButton("💻 Source Code", url="https://github.com/whitedevil7985/AvyraMusic"),
        ],
        [InlineKeyboardButton("👨‍💻 Developer", url="https://t.me/Vyraenix")],
    ])
    send_reply(message, START_TEXT.format(name=name, version=__version__), parse_mode="html", reply_markup=keyboard)


@bot.on_callback_query(filters.regex("^avyra_help$"))
def start_help_callback(_, query):
    query.answer()
    query.message.edit_text(
        HELP_TEXT,
        parse_mode="html",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("⬅️ Back to Welcome", callback_data="avyra_home")],
            [InlineKeyboardButton("➕ Add to Group", url=f"https://t.me/{bot.get_me().username}?startgroup=true")],
        ]),
    )


@bot.on_callback_query(filters.regex("^avyra_home$"))
def start_home_callback(client, query):
    query.answer()
    user = query.from_user
    name = html.escape(user.first_name or "Music lover")
    username = client.get_me().username
    query.message.edit_text(
        START_TEXT.format(name=name, version=__version__),
        parse_mode="html",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("➕ Add to Group", url=f"https://t.me/{username}?startgroup=true")],
            [
                InlineKeyboardButton("📖 Help & Commands", callback_data="avyra_help"),
                InlineKeyboardButton("💻 Source Code", url="https://github.com/whitedevil7985/AvyraMusic"),
            ],
            [InlineKeyboardButton("👨‍💻 Developer", url="https://t.me/Vyraenix")],
        ]),
    )


@bot.on_message(filters.command(["help", "commands"]))
def help_cmd(_, message):
    send_reply(message, HELP_TEXT, parse_mode="html")


@bot.on_message(filters.command("id"))
def id_cmd(_, message):
    user_line = f"User ID: <code>{message.from_user.id}</code>" if message.from_user else "User ID unavailable for anonymous admins."
    send_reply(message, f"Chat ID: <code>{message.chat.id}</code>\n{user_line}", parse_mode="html")


@bot.on_message(filters.command("ping"))
def ping_cmd(_, message):
    send_reply(message, f"<b>⚡ AvyraMusic is online</b> · assistants: <b>{len(players.players)}</b>", parse_mode="html")
