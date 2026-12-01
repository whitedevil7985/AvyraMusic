"""Start, help and basic utility commands."""
from ._common import *
from .. import __version__

@bot.on_message(filters.command("start") & filters.private)
def start_cmd(_, message):
    if message.from_user:
        register_user(message.from_user.id)
    send_reply(message, 
        "<b>🎧 AvyraMusic</b>\n\nYour group voice-chat music companion.\n\n"
        "Add me and an assistant account to your group, start a voice chat, then use <code>/play song name</code>.\n\n"
        f"<i>Version {__version__}</i>",
        parse_mode="html",
    )


@bot.on_message(filters.command(["help", "commands"]))
def help_cmd(_, message):
    send_reply(message, 
        "<b>🎧 AvyraMusic Commands</b>\n\n"
        "<b>Music</b>\n"
        "/play &lt;query&gt; — play or queue audio\n"
        "/fplay &lt;query&gt; — force play and clear queue\n"
        "/vplay &lt;query&gt; — play video\n"
        "/fvplay &lt;query&gt; — force video playback\n"
        "/queue, /skip, /remove, /move, /clear\n\n"
        "<b>Playback</b>\n"
        "/pause, /resume, /stop, /loop on|off\n"
        "/seek 90 or 1:30, /seekback 10, /time, /speed 1.25\n"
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
    send_reply(message, f"<b>⚡ AvyraMusic is online</b> · assistants: <b>{len(players.players)}</b>", parse_mode="html")
