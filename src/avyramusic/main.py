"""AvyraMusic application entry point."""
from .core.runtime import bot, players, log
from .config import LOGGER_ID
from pyrogram.enums import ParseMode
from datetime import datetime, timezone
import html
from .plugins import general, music, playback, admin, owner  # noqa: F401

def main() -> None:
    if not players.available:
        log.warning("No assistant sessions configured (SESSION, SESSION1, ...); voice playback is disabled")
    else:
        players.start()
        log.info("Started %s assistant account(s)", len(players.players))
    try:
        bot.start()
        account = bot.get_me()
        username = f"@{account.username}" if account.username else account.first_name
        log.info(
            "AvyraMusic bot started successfully: %s | bot_id=%s",
            username,
            account.id        if LOGGER_ID:
            started_at = datetime.now(timezone.utc).strftime("%d %b %Y • %H:%M:%S UTC")
            try:
                safe_username = html.escape(username)
                bot.send_message(
                    LOGGER_ID,
                    "╭━━━━━━━━━━━━━━━━━━━━╮\\n"
                    "   <b>AVYRA MUSIC</b>  <i>• SYSTEM ONLINE</i>\\n"
                    "╰━━━━━━━━━━━━━━━━━━━━╯\\n\\n"
                    "🟢 <b>BOT STARTED SUCCESSFULLY</b>\\n"
                    "━━━━━━━━━━━━━━━━━━━━\\n"
                    f"🤖 <b>Account</b>  {safe_username}\\n"
                    f"🆔 <b>Bot ID</b>  <code>{account.id}</code>\\n"
                    f"👥 <b>Assistants</b>  <code>{len(players.players)}</code> active\\n"
                    f"🕒 <b>Started</b>  <code>{started_at}</code>\\n"
                    "━━━━━━━━━━━━━━━━━━━━\\n"
                    "<i>All systems are ready. Enjoy the music! 🎶</i>",
                    parse_mode=ParseMode.HTML,
                )
                for player in players.players:
                    assistant = player.client.get_me()
                    assistant_name = f"@{assistant.username}" if assistant.username else assistant.first_name
                    safe_assistant_name = html.escape(assistant_name)
                    safe_session = html.escape(str(player.client.name))
                    bot.send_message(
                        LOGGER_ID,
                        "╭━━━━━━━━━━━━━━━━━━━━╮\\n"
                        "   <b>AVYRA MUSIC</b>  <i>• VOICE NODE</i>\\n"
                        "╰━━━━━━━━━━━━━━━━━━━━╯\\n\\n"
                        "🟢 <b>ASSISTANT CONNECTED</b>\\n"
                        "━━━━━━━━━━━━━━━━━━━━\\n"
                        f"🎧 <b>Account</b>  {safe_assistant_name}\\n"
                        f"🧩 <b>Session</b>  <code>{safe_session}</code>\\n"
                        f"🆔 <b>User ID</b>  <code>{assistant.id}</code>\\n"
                        f"🕒 <b>Connected</b>  <code>{started_at}</code>\\n"
                        "━━━━━━━━━━━━━━━━━━━━\\n"
                        "<i>Voice assistant is ready to stream. 🎵</i>",
                        parse_mode=ParseMode.HTML,
                    )
            except Exception:
                log.exception("Could not send startup notification(s) to LOGGER_ID=%s", LOGGER_ID)
 LOGGER_ID)
        else:
            log.info("LOGGER_ID is not configured; Telegram startup notifications are disabled")
        from pytgcalls import idle
        idle()
    except Exception:
        log.exception("AvyraMusic bot startup/runtime failed")
        raise
    finally:
        try:
            bot.stop()
        except Exception:
            log.exception("Failed to stop AvyraMusic bot cleanly")
        players.stop()

if __name__ == "__main__":
    main()
