"""Playback control commands."""
from ._common import *

@bot.on_message(filters.command("seek") & filters.group)
def seek_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can seek playback.")
    current = queues.current(message.chat.id)
    if not current:
        return send_reply(message, "Nothing is playing right now.")
    if current.duration <= 0:
        return send_reply(message, "Seeking is unavailable for live streams.")
    try:
        if len(message.command) < 2:
            raise ValueError("Usage: /seek 90 or /seek 1:30")
        target = parse_timestamp(message.command[1])
        if target >= current.duration:
            raise ValueError("Seek position must be before the track ends.")
        players.seek(playback_chat_id(message.chat.id), current, target)
        send_reply(message, f"⏩ Seeked to <b>{format_timestamp(target)}</b>.", parse_mode="html")
    except Exception as exc:
        send_reply(message, f"Seek failed: <code>{html.escape(str(exc))}</code>", parse_mode="html")


@bot.on_message(filters.command("seekback") & filters.group)
def seekback_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can seek playback.")
    current = queues.current(message.chat.id)
    if not current:
        return send_reply(message, "Nothing is playing right now.")
    if current.duration <= 0:
        return send_reply(message, "Seek-back is unavailable for live streams.")
    try:
        seconds = parse_timestamp(message.command[1]) if len(message.command) > 1 else 10
        if seconds <= 0:
            raise ValueError("Seek-back duration must be positive.")
        target = max(0, players.current_time(playback_chat_id(message.chat.id)) - seconds)
        players.seek(playback_chat_id(message.chat.id), current, target)
        send_reply(message, f"⏪ Rewound to <b>{format_timestamp(target)}</b>.", parse_mode="html")
    except Exception as exc:
        send_reply(message, f"Seek-back failed: <code>{html.escape(str(exc))}</code>", parse_mode="html")


@bot.on_message(filters.command("speed") & filters.group)
def speed_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can change playback speed.")
    current = queues.current(message.chat.id)
    if not current:
        return send_reply(message, "Nothing is playing right now.")
    try:
        if len(message.command) < 2:
            raise ValueError("Usage: /speed 0.5|0.75|1|1.25|1.5|1.75|2")
        speed = float(message.command[1].lower().replace("x", ""))
        if speed not in (0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0):
            raise ValueError("Choose a speed from 0.5x to 2x.")
        players.set_speed(playback_chat_id(message.chat.id), current, speed)
        send_reply(message, f"⏩ Playback speed set to <b>{speed:g}x</b>.", parse_mode="html")
    except Exception as exc:
        send_reply(message, f"Speed change failed: <code>{html.escape(str(exc))}</code>", parse_mode="html")


@bot.on_message(filters.command("time") & filters.group)
def time_cmd(_, message):
    current = queues.current(message.chat.id)
    if not current:
        return send_reply(message, "Nothing is playing right now.")
    try:
        position = players.current_time(playback_chat_id(message.chat.id))
        duration = format_timestamp(current.duration) if current.duration else "LIVE"
        send_reply(message, f"⏱ <b>{format_timestamp(position)} / {duration}</b> · {html.escape(current.title)}", parse_mode="html")
    except Exception as exc:
        send_reply(message, f"Time lookup failed: <code>{html.escape(str(exc))}</code>", parse_mode="html")


@bot.on_message(filters.command("pause") & filters.group)
def pause_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can pause playback.")
    try:
        players.call_action(playback_chat_id(message.chat.id), "pause")
        send_reply(message, "⏸️ Playback paused.")
    except Exception as exc:
        send_reply(message, f"Pause failed: <code>{html.escape(str(exc)[:250])}</code>", parse_mode="html")


@bot.on_message(filters.command("resume") & filters.group)
def resume_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can resume playback.")
    try:
        players.call_action(playback_chat_id(message.chat.id), "resume")
        send_reply(message, "▶️ Playback resumed.")
    except Exception as exc:
        send_reply(message, f"Resume failed: <code>{html.escape(str(exc)[:250])}</code>", parse_mode="html")


@bot.on_message(filters.command(["stop", "end"]) & filters.group)
def stop_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can stop playback.")
    chat_id = message.chat.id
    try:
        current, pending = queues.snapshot(chat_id)
        players.leave(playback_chat_id(chat_id))
        queues.clear(chat_id)
        cleanup_track(current)
        for item in pending:
            cleanup_track(item)
        send_reply(message, "⏹️ Playback stopped and queue cleared.")
    except Exception as exc:
        send_reply(message, f"Stop failed: <code>{html.escape(str(exc)[:250])}</code>", parse_mode="html")

@bot.on_message(filters.command("volume") & filters.group)
def volume_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can change volume.")
    try:
        volume = int(message.command[1])
        if not 1 <= volume <= 200:
            raise ValueError("Volume must be between 1 and 200")
        players.call_action(playback_chat_id(message.chat.id), "change_volume_call", volume)
        send_reply(message, f"🔊 Volume set to <b>{volume}%</b>.", parse_mode="html")
    except (ValueError, IndexError, RuntimeError) as exc:
        send_reply(message, f"Volume failed: <code>{html.escape(str(exc))}</code>", parse_mode="html")


@bot.on_message(filters.command("mute") & filters.group)
def mute_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can mute playback.")
    try:
        players.call_action(playback_chat_id(message.chat.id), "change_volume_call", 0)
        send_reply(message, "🔇 Playback muted.")
    except Exception as exc:
        send_reply(message, f"Mute failed: <code>{html.escape(str(exc)[:200])}</code>", parse_mode="html")


@bot.on_message(filters.command("unmute") & filters.group)
def unmute_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can unmute playback.")
    try:
        players.call_action(playback_chat_id(message.chat.id), "change_volume_call", 100)
        send_reply(message, "🔊 Playback unmuted.")
    except Exception as exc:
        send_reply(message, f"Unmute failed: <code>{html.escape(str(exc)[:200])}</code>", parse_mode="html")


@bot.on_message(filters.command("shuffle") & filters.group)
def shuffle_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can shuffle the queue.")
    current, pending = queues.snapshot(message.chat.id)
    if len(pending) < 2:
        return send_reply(message, "Add at least two upcoming tracks before shuffling.")
    count = queues.shuffle_pending(message.chat.id)
    send_reply(message, f"🔀 Shuffled <b>{count}</b> upcoming tracks. Current playback is unchanged.", parse_mode="html")


@bot.on_message(filters.command(["repeat", "loop"]) & filters.group)
def repeat_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can change repeat mode.")
    value = message.command[1].lower() if len(message.command) > 1 else "status"
    aliases = {
        "off": "off", "0": "off", "disable": "off", "none": "off",
        "track": "track", "one": "track", "1": "track", "on": "track", "enable": "track",
        "queue": "queue", "all": "queue",
    }
    if value != "status":
        mode = aliases.get(value)
        if mode is None:
            return send_reply(message, "Usage: /repeat off|track|queue")
        set_setting(f"repeat:{message.chat.id}", mode)
        set_setting(f"loop:{message.chat.id}", mode == "track")
    else:
        mode = get_setting(f"repeat:{message.chat.id}", "off")
        if mode == "off" and get_setting(f"loop:{message.chat.id}", False):
            mode = "track"
    labels = {"off": "OFF", "track": "ONE TRACK", "queue": "ENTIRE QUEUE"}
    send_reply(message, f"🔁 Repeat mode: <b>{labels.get(mode, 'OFF')}</b>", parse_mode="html")
