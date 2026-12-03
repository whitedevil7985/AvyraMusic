"""Interactive group settings and community vote-skip controls."""
from __future__ import annotations

from pyrogram import filters
from pyrogram.enums import ChatMemberStatus, ButtonStyle
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from ._common import *


LANGUAGES = {
    "en": "English",
    "hi": "Hindi",
    "bn": "বাংলা",
    "ur": "اردو",
    "es": "Español",
    "fr": "Français",
}


def _is_group_admin(chat_id: int, user_id: int) -> bool:
    if user_id == OWNER_ID or has_access("sudo", user_id):
        return True
    try:
        member = bot.get_chat_member(chat_id, user_id)
        return member.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
    except Exception:
        return False


def _settings_text(chat_id: int) -> str:
    admin_mode = "ON" if get_setting(f"adminmode:{chat_id}", True) else "OFF"
    play_mode = str(get_setting(f"playmode:{chat_id}", "everyone")).upper()
    language = str(get_setting(f"language:{chat_id}", "en")).lower()
    vote_skip = int(get_setting(f"voteskip_threshold:{chat_id}", 0) or 0)
    vote_label = f"{vote_skip} votes" if vote_skip else "OFF"
    return (
        "<b>⚙️ AvyraMusic Group Settings</b>\n\n"
        f"🔐 Admin-only controls: <b>{admin_mode}</b>\n"
        f"🎚 Play mode: <b>{play_mode}</b>\n"
        f"🌐 Language: <b>{LANGUAGES.get(language, 'English')}</b>\n"
        f"🗳 Vote skip: <b>{vote_label}</b>\n\n"
        "<i>Only group administrators can change these settings.</i>"
    )


def _settings_keyboard(chat_id: int) -> InlineKeyboardMarkup:
    admin_mode = "ON" if get_setting(f"adminmode:{chat_id}", True) else "OFF"
    play_mode = str(get_setting(f"playmode:{chat_id}", "everyone")).upper()
    language = str(get_setting(f"language:{chat_id}", "en")).lower()
    vote_skip = int(get_setting(f"voteskip_threshold:{chat_id}", 0) or 0)
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(f"🔐 Admin Mode · {admin_mode}", callback_data="avym:settings:adminmode", style=ButtonStyle.PRIMARY)],
        [InlineKeyboardButton(f"🎚 Play Mode · {play_mode}", callback_data="avym:settings:playmode", style=ButtonStyle.PRIMARY)],
        [InlineKeyboardButton(f"🌐 Language · {LANGUAGES.get(language, 'English')}", callback_data="avym:settings:language", style=ButtonStyle.PRIMARY)],
        [InlineKeyboardButton(f"🗳 Vote Skip · {vote_skip or 'OFF'}", callback_data="avym:settings:voteskip", style=ButtonStyle.SUCCESS)],
        [InlineKeyboardButton("🔄 Refresh", callback_data="avym:settings:refresh", style=ButtonStyle.PRIMARY)],
    ])


@bot.on_message(filters.command("settings") & filters.group)
def settings_cmd(_, message):
    if not message.from_user:
        return send_reply(message, "Open settings from your personal Telegram account.")
    if not _is_group_admin(message.chat.id, message.from_user.id):
        return send_reply(message, "Only group administrators can open group settings.")
    send_reply(
        message,
        _settings_text(message.chat.id),
        parse_mode="html",
        reply_markup=_settings_keyboard(message.chat.id),
    )


@bot.on_callback_query(filters.regex(r"^avym:settings:(adminmode|playmode|language|voteskip|refresh)$"))
def settings_callback(_, query):
    message = query.message
    user = query.from_user
    if not message or not user or not _is_group_admin(message.chat.id, user.id):
        return query.answer("Only group administrators can change these settings.", show_alert=True)
    chat_id = message.chat.id
    action = query.data.rsplit(":", 1)[-1]

    if action == "adminmode":
        set_setting(f"adminmode:{chat_id}", not bool(get_setting(f"adminmode:{chat_id}", True)))
    elif action == "playmode":
        current = str(get_setting(f"playmode:{chat_id}", "everyone")).lower()
        set_setting(f"playmode:{chat_id}", "admin" if current != "admin" else "everyone")
    elif action == "language":
        current = str(get_setting(f"language:{chat_id}", "en")).lower()
        codes = list(LANGUAGES)
        try:
            next_code = codes[(codes.index(current) + 1) % len(codes)]
        except ValueError:
            next_code = "en"
        set_setting(f"language:{chat_id}", next_code)
    elif action == "voteskip":
        current = int(get_setting(f"voteskip_threshold:{chat_id}", 0) or 0)
        thresholds = (0, 3, 5, 7)
        try:
            next_threshold = thresholds[(thresholds.index(current) + 1) % len(thresholds)]
        except ValueError:
            next_threshold = 3
        set_setting(f"voteskip_threshold:{chat_id}", next_threshold)
        set_setting(f"voteskip_votes:{chat_id}", [])

    query.answer("Group settings updated.")
    message.edit_text(
        _settings_text(chat_id),
        parse_mode="html",
        reply_markup=_settings_keyboard(chat_id),
    )


@bot.on_message(filters.command("voteskip") & filters.group)
def voteskip_cmd(_, message):
    if not message.from_user or not _is_group_admin(message.chat.id, message.from_user.id):
        return send_reply(message, "Only group administrators can configure vote skip.")
    raw = message.command[1].lower() if len(message.command) > 1 else "status"
    if raw in ("off", "disable", "0"):
        threshold = 0
    elif raw == "status":
        threshold = int(get_setting(f"voteskip_threshold:{message.chat.id}", 0) or 0)
    else:
        try:
            threshold = int(raw)
        except ValueError:
            return send_reply(message, "Usage: /voteskip 3|5|7|off")
        if not 2 <= threshold <= 10:
            return send_reply(message, "Vote-skip threshold must be between 2 and 10.")
    set_setting(f"voteskip_threshold:{message.chat.id}", threshold)
    set_setting(f"voteskip_votes:{message.chat.id}", [])
    send_reply(
        message,
        f"🗳 Vote skip: <b>{threshold if threshold else 'OFF'}</b>\n"
        + ("Members can vote from the Now Playing card." if threshold else "Vote skip has been disabled."),
        parse_mode="html",
    )
