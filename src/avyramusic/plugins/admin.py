"""Owner and group administration/settings commands."""
from ._common import *
from pyrogram.enums import ChatType, ChatMemberStatus
from ..database.storage import add_chat_auth, remove_chat_auth, get_chat_auth

def _is_real_group_admin(message) -> bool:
    if not message.from_user:
        return False
    if message.from_user.id == OWNER_ID or has_access("sudo", message.from_user.id):
        return True
    try:
        member = bot.get_chat_member(message.chat.id, message.from_user.id)
        return member.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
    except Exception:
        return False

def _target_user(message) -> int | None:
    if message.reply_to_message and message.reply_to_message.from_user:
        return message.reply_to_message.from_user.id
    if len(message.command) > 1:
        try:
            return int(message.command[1])
        except ValueError:
            return None
    return None


@bot.on_message(filters.command(["addsudo", "delsudo", "addauth", "delauth"]))
def access_cmd(_, message):
    if not message.from_user or message.from_user.id != OWNER_ID:
        return send_reply(message, "This command is owner-only.")
    target = _target_user(message)
    if target is None:
        return send_reply(message, "Reply to a user or provide a numeric user ID.")
    command = message.command[0].lower()
    kind = "sudo" if "sudo" in command else "auth"
    if command.startswith("add"):
        add_access(kind, target)
        send_reply(message, f"✅ Added <code>{target}</code> to {kind} users.", parse_mode="html")
    else:
        remove_access(kind, target)
        send_reply(message, f"✅ Removed <code>{target}</code> from {kind} users.", parse_mode="html")


@bot.on_message(filters.command("maintenance"))
def maintenance_cmd(_, message):
    if not message.from_user or message.from_user.id != OWNER_ID:
        return send_reply(message, "This command is owner-only.")
    value = message.command[1].lower() if len(message.command) > 1 else "status"
    if value in ("on", "enable"):
        set_setting("maintenance", True)
    elif value in ("off", "disable"):
        set_setting("maintenance", False)
    elif value != "status":
        return send_reply(message, "Usage: /maintenance on|off|status")
    state = "ON" if get_setting("maintenance", False) else "OFF"
    send_reply(message, f"🛠 Maintenance mode: <b>{state}</b>", parse_mode="html")


@bot.on_message(filters.command("adminmode") & filters.group)
def adminmode_cmd(_, message):
    if not _is_real_group_admin(message):
        return send_reply(message, "Only group admins can change admin mode.")
    value = message.command[1].lower() if len(message.command) > 1 else "status"
    if value in ("on", "enable"):
        set_setting(f"adminmode:{message.chat.id}", True)
    elif value in ("off", "disable"):
        set_setting(f"adminmode:{message.chat.id}", False)
    elif value != "status":
        return send_reply(message, "Usage: /adminmode on|off|status")
    state = "ON" if get_setting(f"adminmode:{message.chat.id}", True) else "OFF"
    send_reply(message, f"🔐 Admin-only controls: <b>{state}</b>", parse_mode="html")


@bot.on_message(filters.command("playmode") & filters.group)
def playmode_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins or authorized users can change play mode.")
    value = message.command[1].lower() if len(message.command) > 1 else "everyone"
    if value not in ("everyone", "admin"):
        return send_reply(message, "Usage: /playmode everyone|admin")
    set_setting(f"playmode:{message.chat.id}", value)
    send_reply(message, f"🎚 Play mode set to <b>{value}</b>.", parse_mode="html")

@bot.on_message(filters.command("lang") & filters.group)
def lang_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can change the language.")
    value = message.command[1].lower() if len(message.command) > 1 else "status"
    aliases = {
        "english": "en", "hindi": "hi", "bengali": "bn", "bangla": "bn",
        "urdu": "ur", "spanish": "es", "french": "fr",
    }
    supported = {"en", "hi", "bn", "ur", "es", "fr"}
    language = aliases.get(value, value)
    if value != "status":
        if language not in supported:
            return send_reply(message, "Usage: /lang en|hi|bn|ur|es|fr")
        set_setting(f"language:{message.chat.id}", language)
    current = str(get_setting(f"language:{message.chat.id}", "en")).lower()
    names = {"en": "English", "hi": "Hindi", "bn": "বাংলা", "ur": "اردو", "es": "Español", "fr": "Français"}
    send_reply(message, f"🌐 Group language: <b>{names.get(current, 'English')}</b>", parse_mode="html")


def _resolve_auth_target(message) -> tuple[int, str] | None:
    if message.reply_to_message and message.reply_to_message.from_user:
        user = message.reply_to_message.from_user
        return user.id, user.first_name or str(user.id)
    if len(message.command) < 2:
        return None
    raw = message.command[1].strip()
    try:
        try:
            lookup = int(raw)
        except ValueError:
            lookup = raw.lstrip('@')
        user = bot.get_users(lookup)
    except Exception:
        return None
    if isinstance(user, (list, tuple)):
        user = user[0] if user else None
    if not user:
        return None
    return user.id, user.first_name or str(user.id)


@bot.on_message(filters.command("auth") & filters.group)
def group_auth_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can authorize users.")
    target = _resolve_auth_target(message)
    if not target:
        return send_reply(message, "Reply to a user or use /auth @username|user_id.")
    user_id, name = target
    add_chat_auth(message.chat.id, user_id)
    send_reply(message, "✅ Authorized <b>{}</b> (<code>{}</code>) in this group.".format(html.escape(name), user_id), parse_mode="html")


@bot.on_message(filters.command("unauth") & filters.group)
def group_unauth_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can revoke authorized users.")
    target = _resolve_auth_target(message)
    if not target:
        return send_reply(message, "Reply to a user or use /unauth @username|user_id.")
    user_id, name = target
    remove_chat_auth(message.chat.id, user_id)
    send_reply(message, "✅ Removed <b>{}</b> (<code>{}</code>) from this group's authorized list.".format(html.escape(name), user_id), parse_mode="html")


@bot.on_message(filters.command(["authlist", "authusers"]) & filters.group)
def group_auth_list_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can view the authorized list.")
    users = get_chat_auth(message.chat.id)
    if not users:
        return send_reply(message, "No authorized users in this group.")
    lines = ["<b>🔐 Group Authorized Users</b>"]
    for index, user_id in enumerate(users[:50], 1):
        try:
            user = bot.get_users(user_id)
            name = html.escape(user.first_name or "User")
            lines.append("{}. {} — <code>{}</code>".format(index, name, user_id))
        except Exception:
            lines.append("{}. <code>{}</code>".format(index, user_id))
    send_reply(message, "\\n".join(lines), parse_mode="html")


@bot.on_message(filters.command("channelplay") & filters.group)
def channelplay_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can configure channel play.")
    value = message.command[1].strip() if len(message.command) > 1 else ""
    if not value:
        current = playback_chat_id(message.chat.id)
        state = "disabled" if current == message.chat.id else "enabled: {}".format(current)
        return send_reply(message, "Usage: /channelplay linked|@channel|disable\\nCurrent: {}".format(state))
    if value.lower() in ("off", "disable", "none"):
        if queues.current(message.chat.id):
            return send_reply(message, "Stop playback before changing channel-play mode.")
        previous = playback_chat_id(message.chat.id)
        set_setting(f"channelplay:{message.chat.id}", 0)
        if previous != message.chat.id and get_setting(f"channelplay_source:{previous}", None) == message.chat.id:
            set_setting(f"channelplay_source:{previous}", 0)
        return send_reply(message, "✅ Channel play disabled. Music will play in this group.")
    if queues.current(message.chat.id):
        return send_reply(message, "Stop playback before changing channel-play mode.")
    try:
        if value.lower() == "linked":
            group = bot.get_chat(message.chat.id)
            channel = getattr(group, "linked_chat", None)
            if not channel:
                return send_reply(message, "This group does not have a linked channel.")
            channel = bot.get_chat(channel.id)
        else:
            channel = bot.get_chat(value)
        if channel.type != ChatType.CHANNEL:
            return send_reply(message, "Give a Telegram channel or use /channelplay linked.")
        owner = bot.get_chat_member(channel.id, message.from_user.id)
        if owner.status != ChatMemberStatus.OWNER:
            return send_reply(message, "Only the linked channel owner can enable channel play.")
        bot_member = bot.get_chat_member(channel.id, bot.get_me().id)
        if bot_member.status not in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER):
            return send_reply(message, "Add AvyraMusic as an admin in that channel first.")
        privileges = getattr(bot_member, "privileges", None)
        if bot_member.status != ChatMemberStatus.OWNER and (
            not getattr(privileges, "can_invite_users", False)
            or not getattr(privileges, "can_manage_video_chats", False)
        ):
            return send_reply(message, "The bot needs Invite Users and Manage Video Chats permissions in the channel.")
        previous = playback_chat_id(message.chat.id)
        existing_source = get_setting(f"channelplay_source:{channel.id}", None)
        if existing_source and int(existing_source) != message.chat.id:
            return send_reply(message, "That channel is already assigned to another group.")
        if previous != message.chat.id and previous != channel.id:
            set_setting(f"channelplay_source:{previous}", 0)
        set_setting(f"channelplay:{message.chat.id}", channel.id)
        set_setting(f"channelplay_source:{channel.id}", message.chat.id)
        send_reply(message, "✅ Channel play enabled. Voice chat target: <b>{}</b> (<code>{}</code>).".format(html.escape(channel.title or "Channel"), channel.id), parse_mode="html")
    except Exception as exc:
        log.exception("Could not configure channel play for group %s", message.chat.id)
        send_reply(message, "Channel play setup failed: <code>{}</code>".format(html.escape(str(exc)[:200])), parse_mode="html")
