"""Owner statistics and broadcast commands."""
from ._common import *
import time
from ..database.storage import get_chats
from ..config import START_IMAGE

@bot.on_message(filters.command("stats"))
def stats_cmd(client, message):
    if not message.from_user or (
        message.from_user.id != OWNER_ID and not has_access("sudo", message.from_user.id)
    ):
        return send_reply(message, "This command is owner/sudo-only.")

    data = storage_stats()
    active = sum(len(player.active_chats) for player in players.players)
    account = client.get_me()
    bot_name = html.escape(account.first_name or "Music Bot")
    bot_title = (
        f'<a href="https://t.me/{account.username}">{bot_name}</a>'
        if account.username else f"<b>{bot_name}</b>"
    )
    caption = (
        f"<u><b>{bot_title} Stats</b></u>\n\n"
        f"🎧 <b>Assistants:</b> <code>{len(players.players)}</code>\n"
        f"🎵 <b>Active voice chats:</b> <code>{active}</code>\n\n"
        f"🚫 <b>Blocked users:</b> <code>{data.get('banned', 0)}</code>\n"
        f"🛡 <b>Sudo users:</b> <code>{data['sudo']}</code>\n"
        f"🔐 <b>Authorized users:</b> <code>{data['auth']}</code>\n\n"
        f"👥 <b>Served chats:</b> <code>{data.get('chats', len(get_chats()))}</code>\n"
        f"👤 <b>Served users:</b> <code>{data['users']}</code>"
    )
    try:
        client.send_photo(
            chat_id=message.chat.id,
            photo=START_IMAGE,
            caption=caption,
            parse_mode=ParseMode.HTML,
        )
    except Exception as exc:
        log.warning("Stats photo could not be sent; falling back to text: %s", exc)
        send_reply(message, caption, parse_mode=ParseMode.HTML)

@bot.on_message(filters.command("broadcast") & filters.private)
def broadcast_cmd(_, message):
    if not message.from_user or message.from_user.id != OWNER_ID:
        return send_reply(message, "This command is owner-only.")

    args = message.text.split(None, 2)
    targets = "both"
    body = ""
    if len(args) > 1 and args[1].lower() in ("user", "users", "group", "groups", "both"):
        targets = args[1].lower()
        body = args[2] if len(args) > 2 else ""
    else:
        body = message.text.split(None, 1)[1] if len(args) > 1 else ""

    source = message.reply_to_message if not body else None
    if not body and source is None:
        return send_reply(
            message,
            "Usage: /broadcast [users|groups|both] message\nOr reply to a message/media with /broadcast [users|groups|both].",
        )

    send_users = targets in ("user", "users", "both")
    send_groups = targets in ("group", "groups", "both")
    user_ids = get_users() if send_users else []
    group_ids = get_chats() if send_groups else []
    status = send_reply(
        message,
        f"📢 Starting broadcast…\n👤 Users: <b>{len(user_ids)}</b>\n👥 Groups: <b>{len(group_ids)}</b>",
        parse_mode="html",
    )

    sent_users = sent_groups = failed = 0
    for chat_id, is_group in [(item, False) for item in user_ids] + [(item, True) for item in group_ids]:
        try:
            if source is not None:
                bot.copy_message(
                    chat_id=chat_id,
                    from_chat_id=source.chat.id,
                    message_id=source.id,
                )
            else:
                bot.send_message(chat_id, body)
            if is_group:
                sent_groups += 1
            else:
                sent_users += 1
            time.sleep(0.05)
        except Exception as exc:
            wait = getattr(exc, "value", None)
            if wait is not None:
                time.sleep(min(int(wait), 30))
                try:
                    if source is not None:
                        bot.copy_message(chat_id=chat_id, from_chat_id=source.chat.id, message_id=source.id)
                    else:
                        bot.send_message(chat_id, body, disable_web_page_preview=True)
                    if is_group:
                        sent_groups += 1
                    else:
                        sent_users += 1
                    continue
                except Exception as retry_exc:
                    log.info("Broadcast retry to %s failed: %s", chat_id, retry_exc)
            failed += 1
            log.info("Broadcast to %s failed: %s", chat_id, exc)

    edit_status(
        message,
        status,
        f"📢 <b>Broadcast finished</b>\n✅ Users: <b>{sent_users}</b>\n✅ Groups: <b>{sent_groups}</b>\n❌ Failed: <b>{failed}</b>",
        parse_mode="html",
    )

@bot.on_message(filters.command("ac"))
def active_chats_cmd(_, message):
    if not message.from_user or (
        message.from_user.id != OWNER_ID and not has_access("sudo", message.from_user.id)
    ):
        return send_reply(message, "This command is owner/sudo-only.")

    active_ids = players.active_chat_ids()
    if not active_ids:
        return send_reply(message, "<b>🎧 Active Voice Chats</b>\n\nNo active voice chats right now.", parse_mode="html")

    lines = [
        "<b>🎧 AvyraMusic — Active Voice Chats</b>",
        f"Total active: <b>{len(active_ids)}</b>",
        "",
    ]
    for index, chat_id in enumerate(active_ids[:40], 1):
        try:
            chat = bot.get_chat(chat_id)
            title = html.escape(chat.title or str(chat_id))
            username = getattr(chat, "username", None)
            link = f"https://t.me/{username}" if username else None
            label = f'<a href="{link}">{title}</a>' if link else title
            lines.append(f"{index}. {label} — <code>{chat_id}</code>")
        except Exception as exc:
            log.warning("Could not resolve active chat %s for /ac: %s", chat_id, exc)
            lines.append(f"{index}. <code>{chat_id}</code>")

    if len(active_ids) > 40:
        lines.append(f"\n…and {len(active_ids) - 40} more active chat(s).")
    send_reply(message, "\n".join(lines), parse_mode="html")


@bot.on_message(filters.command(["activevc", "activevoice", "activev"]))
def active_voice_chats_cmd(_, message):
    if not message.from_user or (
        message.from_user.id != OWNER_ID and not has_access("sudo", message.from_user.id)
    ):
        return send_reply(message, "This command is owner/sudo-only.")
    active_ids = sorted({chat_id for player in players.players for chat_id in player.active_chats})
    if not active_ids:
        return send_reply(message, "🎧 No active voice chats right now.")
    lines = ["<b>🎧 AvyraMusic — Active Voice Chats</b>"]
    for index, chat_id in enumerate(active_ids[:40], 1):
        try:
            chat = bot.get_chat(chat_id)
            title = html.escape(chat.title or str(chat_id))
            lines.append(f"{index}. <b>{title}</b> · <code>{chat_id}</code>")
        except Exception:
            lines.append(f"{index}. <code>{chat_id}</code>")
    if len(active_ids) > 40:
        lines.append(f"…and {len(active_ids) - 40} more")
    send_reply(message, "\n".join(lines), parse_mode="html")
