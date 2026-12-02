"""Inline command shortcuts. Enable inline mode with @BotFather /setinline."""
from pyrogram import filters
from pyrogram.types import InlineQueryResultArticle, InputTextMessageContent

from ._common import bot


def _article(result_id: str, title: str, description: str, command: str):
    return InlineQueryResultArticle(
        id=result_id,
        title=title,
        description=description,
        input_message_content=InputTextMessageContent(message_text=command),
    )


@bot.on_inline_query()
def inline_commands(_, query):
    term = (query.query or "").strip()
    if not term:
        results = [
            _article("queue", "🎶 Show queue", "Display the current group's music queue.", "/queue"),
            _article("pause", "⏸ Pause", "Pause current playback.", "/pause"),
            _article("resume", "▶️ Resume", "Resume current playback.", "/resume"),
            _article("skip", "⏭ Skip", "Skip the current track.", "/skip"),
            _article("stop", "⏹ Stop", "Stop playback and clear the queue.", "/stop"),
            _article("settings", "⚙️ Group settings", "Open AvyraMusic group settings.", "/settings"),
        ]
    elif term.lower() in {"pause", "resume", "skip", "stop", "queue", "settings"}:
        command = "/stop" if term.lower() == "stop" else "/" + term.lower()
        results = [_article(term.lower(), command, "Send this AvyraMusic group command.", command)]
    else:
        safe_term = term[:300]
        results = [
            _article("play", f"🎵 Play: {safe_term}", "Request audio playback in the selected group.", f"/play {safe_term}"),
            _article("video", f"🎬 Video: {safe_term}", "Request video playback in the selected group.", f"/vplay {safe_term}"),
            _article("lyrics", f"🎤 Lyrics: {safe_term}", "Look up lyrics for this title.", f"/lyrics {safe_term}"),
        ]
    query.answer(results, cache_time=1, is_personal=True)
