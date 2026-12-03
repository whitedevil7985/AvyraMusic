"""Runtime diagnostics and owner restart control."""
from __future__ import annotations

import os
import platform
import resource
import shutil
import sys
import threading

from pyrogram import filters

from ._common import *


def _owner_or_sudo(user_id: int) -> bool:
    return user_id == OWNER_ID or has_access("sudo", user_id)


def _disk_report() -> str:
    usage = shutil.disk_usage("/")
    total = usage.total / (1024 ** 3)
    used = usage.used / (1024 ** 3)
    free = usage.free / (1024 ** 3)
    percent = (usage.used / usage.total * 100) if usage.total else 0
    return f"💽 Disk: <b>{used:.1f} / {total:.1f} GB</b> used ({percent:.1f}%)\nFree: <b>{free:.1f} GB</b>"


@bot.on_message(filters.command(["sysinfo", "system"]) & (filters.private | filters.group))
def system_info_cmd(_, message):
    if not message.from_user or not _owner_or_sudo(message.from_user.id):
        return send_reply(message, "This command is owner/sudo-only.")
    try:
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        rss_mb = rss / 1024 if sys.platform != "darwin" else rss / (1024 ** 2)
    except Exception:
        rss_mb = 0
    try:
        load = ", ".join(f"{value:.2f}" for value in os.getloadavg())
    except (AttributeError, OSError):
        load = "Unavailable"
    uptime = int(time.monotonic() - _BOOT_TIME)
    send_reply(
        message,
        "<b>🖥 AvyraMusic System Status</b>\n"
        f"OS: <code>{html.escape(platform.platform())}</code>\n"
        f"Python: <code>{platform.python_version()}</code>\n"
        f"Process memory: <b>{rss_mb:.1f} MB</b>\n"
        f"Load average: <code>{load}</code>\n"
        f"Process uptime: <code>{format_timestamp(uptime)}</code>\n"
        f"Assistants: <b>{len(players.players)}</b>\n"
        f"Active voice chats: <b>{sum(len(item.active_chats) for item in players.players)}</b>\n"
        + _disk_report(),
        parse_mode="html",
    )


@bot.on_message(filters.command("disk") & (filters.private | filters.group))
def disk_cmd(_, message):
    if not message.from_user or not _owner_or_sudo(message.from_user.id):
        return send_reply(message, "This command is owner/sudo-only.")
    send_reply(message, "<b>📦 Storage</b>\n" + _disk_report(), parse_mode="html")


@bot.on_message(filters.command("restart") & (filters.private | filters.group))
def restart_cmd(_, message):
    if not message.from_user or message.from_user.id != OWNER_ID:
        return send_reply(message, "This command is owner-only.")
    send_reply(message, "♻️ <b>Restarting AvyraMusic worker…</b>", parse_mode="html")
    def _restart():
        os.execv(sys.executable, [sys.executable, "-m", "avyramusic"])
    threading.Timer(1.5, _restart).start()
