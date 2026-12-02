"""Owner/sudo global block and ban controls."""
from __future__ import annotations

import time

from pyrogram import filters, StopPropagation
from pyrogram.errors import FloodWait

from ._common import *
from ..database.storage import (
    add_banned_user, remove_banned_user, get_banned_users, is_banned_user,
    get_chats,
)


def _is_owner_or_sudo(user_id: int) -> bool:
    return user_id == OWNER_ID or has_access("sudo", user_id)


def _target_id(message) -> int | None:
    if message.reply_to_message and message.reply_to_message.from_user:
        return int(message.reply_to_message.from_user.id)
    if len(message.command) < 2:
        return None
    raw = message.command[1].strip()
    try:
        return int(raw)
    except ValueError:
        try:
            user = bot.get_users(raw.lstrip("@"))
            return int(user.id)
        except Exception:
            return None


def _ban_in_served_groups(user_id: int, ban: bool) -> tuple[int, int]:
    succeeded = failed = 0
    for chat_id in get_chats():
        try:
            if ban:
                bot.ban_chat_member(chat_id, user_id)
            else:
                bot.unban_chat_member(chat_id, user_id)
            succeeded += 1
        except FloodWait as exc:
            time.sleep(min(int(getattr(exc, "value", 1)), 30))
            try:
                if ban:
                    bot.ban_chat_member(chat_id, user_id)
                else:
                    bot.unban_chat_member(chat_id, user_id)
                succeeded += 1
            except Exception:
                failed += 1
        except Exception:
            failed += 1
    return succeeded, failed


@bot.on_message(filters.incoming, group=-100)
def global_ban_guard(_, message):
    if message.from_user and is_banned_user(message.from_user.id):
        raise StopPropagation


@bot.on_message(filters.new_chat_members, group=-99)
def enforce_global_bans(_, message):
    for member in message.new_chat_members or []:
        if is_banned_user(member.id):
            try:
                bot.ban_chat_member(message.chat.id, member.id)
            except Exception:
                log.warning("Could not enforce global ban for %s in %s", member.id, message.chat.id)


@bot.on_message(filters.command(["gban", "block"]) & (filters.private | filters.group))
def global_ban_cmd(_, message):
    if not message.from_user or not _is_owner_or_sudo(message.from_user.id):
        return send_reply(message, "This command is owner/sudo-only.")
    target = _target_id(message)
    if not target:
        return send_reply(message, "Reply to a user or use /gban user_id.")
    if target in (OWNER_ID, bot.get_me().id) or has_access("sudo", target):
        return send_reply(message, "This user is protected and cannot be globally banned.")
    if is_banned_user(target):
        return send_reply(message, f"User <code>{target}</code> is already blocked.", parse_mode="html")
    add_banned_user(target)
    banned, failed = _ban_in_served_groups(target, True)
    send_reply(
        message,
        f"🚫 <b>Global block applied</b>\nUser: <code>{target}</code>\n"
        f"Groups banned: <b>{banned}</b>\nFailed: <b>{failed}</b>",
        parse_mode="html",
    )


@bot.on_message(filters.command(["ungban", "unblock"]) & (filters.private | filters.group))
def global_unban_cmd(_, message):
    if not message.from_user or not _is_owner_or_sudo(message.from_user.id):
        return send_reply(message, "This command is owner/sudo-only.")
    target = _target_id(message)
    if not target:
        return send_reply(message, "Reply to a user or use /ungban user_id.")
    if not is_banned_user(target):
        return send_reply(message, f"User <code>{target}</code> is not globally blocked.", parse_mode="html")
    remove_banned_user(target)
    unbanned, failed = _ban_in_served_groups(target, False)
    send_reply(
        message,
        f"✅ <b>Global block removed</b>\nUser: <code>{target}</code>\n"
        f"Groups unbanned: <b>{unbanned}</b>\nFailed: <b>{failed}</b>",
        parse_mode="html",
    )


@bot.on_message(filters.command(["gbanlist", "blocked", "blockedusers"]) & (filters.private | filters.group))
def global_ban_list_cmd(_, message):
    if not message.from_user or not _is_owner_or_sudo(message.from_user.id):
        return send_reply(message, "This command is owner/sudo-only.")
    users = get_banned_users()
    if not users:
        return send_reply(message, "✅ No globally blocked users.")
    lines = ["<b>🚫 Globally Blocked Users</b>"]
    lines.extend(f"{index}. <code>{user_id}</code>" for index, user_id in enumerate(users[:80], 1))
    send_reply(message, "\n".join(lines), parse_mode="html")
