"""AvyraMusic application entry point."""
from .core.runtime import bot, players, log
from .plugins import general, music, playback, admin, owner  # noqa: F401

def main() -> None:
    if not players.available:
        log.warning("No assistant sessions configured (SESSION, SESSION1, ...); voice playback is disabled")
    else:
        players.start()
        log.info("Started %s assistant account(s)", len(players.players))
    bot.start()
    log.info("AvyraMusic bot started")
    from pytgcalls import idle
    idle()
    bot.stop()
    players.stop()

if __name__ == "__main__":
    main()
