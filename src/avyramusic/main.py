"""AvyraMusic application entry point."""
import html
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version as package_version

from pyrogram.enums import ParseMode

from .config import LOGGER_ID
from .core.runtime import bot, players, log
from .plugins import general, music, playback, admin, owner, settings, moderation, diagnostics, inline  # noqa: F401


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
            try:
                try:
                    pytgcalls_version = package_version("py-tgcalls")
                except PackageNotFoundError:
                    pytgcalls_version = "unknown"

                # Send the userbot startup notice from each assistant account,
                # matching the separate Userbot/Bot entries in the logger chat.
                for player in players.players:
                    try:
                        players._submit(
                            players._invoke(
                                player.client,
                                "send_message",
                                LOGGER_ID,
                                "Userbot started.",
                            )
                        )
                    except Exception:
                        log.exception(
                            "Could not send userbot startup notice for %s to LOGGER_ID=%s",
                            player.client.name,
                            LOGGER_ID,
                        )

                bot.send_message(
                    LOGGER_ID,
                    "🟢 <b>Bot started</b>\\n"
                    f"<code>PyTgCalls {html.escape(pytgcalls_version)}</code>",
                    parse_mode=ParseMode.HTML,
                )
            except Exception:
                log.exception("Could not send bot startup notification to LOGGER_ID=%s", LOGGER_ID)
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
