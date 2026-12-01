"""Owner statistics and broadcast commands."""
from ._common import *

@bot.on_message(filters.command("stats"))
def stats_cmd(_, message):
    data = storage_stats()
    active = sum(len(player.active_chats) for player in players.players)
    send_reply(message, 
        "<b>📊 AvyraMusic Stats</b>\n"
        f"Assistants: <code>{len(players.players)}</code>\n"
        f"Active voice chats: <code>{active}</code>\n"
        f"Sudo users: <code>{data['sudo']}</code>\n"
        f"Authorized users: <code>{data['auth']}</code>\n"
        f"Stored settings: <code>{data['settings']}</code>\n"
        f"Registered users: <code>{data['users']}</code>",
        parse_mode="html",
    )

@bot.on_message(filters.command("broadcast") & filters.private)
def broadcast_cmd(_, message):
    if not message.from_user or message.from_user.id != OWNER_ID:
        return send_reply(message, "This command is owner-only.")
    body = " ".join(message.command[1:]).strip()
    source = message.reply_to_message if not body else None
    if not body and source is None:
        return send_reply(message, "Usage: /broadcast your message (or reply to any message/media).")
    users = get_users()
    status = send_reply(message, f"📢 Broadcasting to {len(users)} registered users…")
    sent = failed = 0
    for user_id in users:
        try:
            if source is not None:
                bot.copy_message(chat_id=user_id, from_chat_id=source.chat.id, message_id=source.id)
            else:
                bot.send_message(user_id, body, disable_web_page_preview=True)
            sent += 1
        except Exception as exc:
            failed += 1
            log.info("Broadcast to %s failed: %s", user_id, exc)
    edit_status(message, status, f"📢 Broadcast finished.\n✅ Sent: {sent}\n❌ Failed: {failed}")

@bot.on_message(filters.command("ac"))
def active_chats_cmd(_, message):
    if not message.from_user or (
        message.from_user.id != OWNER_ID and not has_access("sudo", message.from_user.id)
    ):
        return send_reply(message, "This command is owner/sudo-only.")

    active_ids = sorted({
        chat_id
        for player in players.players
        for chat_id in player.active_chats
    })
    if not active_ids:
        return send_reply(message, "<b>🎧 Active Voice Chats</b>\\n\\nNo active voice chats right now.", parse_mode="html")

    lines = ["<b>🎧 AvyraMusic — Active Chats</b>", f"Total: <b>{len(active_ids)}</b>\\n"]
    for index, chat_id in enumerate(active_ids[:30], 1):
        try:
            chat = bot.get_chat(chat_id)
            title = html.escape(chat.title or str(chat_id))
            lines.append(f"{index}. <b>{title}</b> — <code>{chat_id}</code>")
        except Exception:
            lines.append(f"{index}. <code>{chat_id}</code>")

    if len(active_ids) > 30:
        lines.append(f"\\n…and {len(active_ids) - 30} more active chat(s).")
    send_reply(message, "\\n".join(lines), parse_mode="html")

