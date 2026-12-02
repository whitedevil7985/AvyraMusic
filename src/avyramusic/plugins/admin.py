"""Owner and group administration/settings commands."""
from ._common import *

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
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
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
    if value in ("en", "english"):
        set_setting(f"language:{message.chat.id}", "en")
    elif value in ("hi", "hindi"):
        set_setting(f"language:{message.chat.id}", "hi")
    elif value != "status":
        return send_reply(message, "Usage: /lang en|hi")
    current = get_setting(f"language:{message.chat.id}", "en")
    send_reply(message, f"🌐 Group language: <b>{'Hindi' if current == 'hi' else 'English'}</b>", parse_mode="html")
