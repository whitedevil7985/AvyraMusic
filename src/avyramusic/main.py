"""AvyraMusic application entry point."""
from .core.runtime import bot, players, log
from .config import LOGGER_ID
from pyrogram.enums import ParseMode
from datetime import datetime, timezone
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
            account.id,
        )
        if LOGGER_ID:
            started_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
            try:
                bot.send_message(
                    LOGGER_ID,
                    f"🟢 <b>AVYRAMUSIC BOT STARTED</b>\\n"
                    f"🤖 Account: {username}\\n"
                    f"🆔 Bot ID: <code>{account.id}</code>\\n"
                    f"🕒 Time: <code>{started_at}</code>",
                    parse_mode=ParseMode.HTML,
                )
                for player in players.players:
                    assistant = player.client.get_me()
                    assistant_name = f"@{assistant.username}" if assistant.username else assistant.first_name
                    bot.send_message(
                        LOGGER_ID,
                        f"🟢 <b>ASSISTANT STARTED</b>\\n"
                        f"👤 Session: <code>{player.client.name}</code>\\n"
                        f"Account: {assistant_name}\\n"
                        f"🆔 User ID: <code>{assistant.id}</code>\\n"
                        f"🕒 Time: <code>{started_at}</code>",
                        parse_mode=ParseMode.HTML,
                    )
            except Exception:
                log.exception("Could not send startup notification(s) to LOGGER_ID=%s", LOGGER_ID)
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
