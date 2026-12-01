"""AvyraMusic application entry point."""
from .core.runtime import bot, players, log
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
