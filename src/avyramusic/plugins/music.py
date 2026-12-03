"""Track search, playback requests and queue editing commands."""
from ._common import *
from ..core.runtime import notify_track_started, handle_stream_end
from ..platforms import multiplatform
from ..platforms.youtube import resolve_playlist_tracks
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton, LinkPreviewOptions
from pyrogram.enums import ParseMode, ChatMemberStatus, ButtonStyle
from urllib.parse import urlparse


def _can_use_external_streams(chat_id: int, user_id: int) -> bool:
    """Allow untrusted external stream URLs only from trusted users/admins."""
    if (
        user_id == OWNER_ID
        or has_access("sudo", user_id)
        or has_access("auth", user_id)
        or has_chat_auth(chat_id, user_id)
    ):
        return True
    try:
        member = bot.get_chat_member(chat_id, user_id)
        return member.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
    except Exception:
        return False


def _duration_text(seconds, live=False):
    seconds = max(0, int(seconds or 0))
    if not seconds:
        return "LIVE" if live else "Unavailable"
    minutes, secs = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def _track_message(track, heading, requester):
    title = html.escape(track.title)
    if track.webpage_url:
        title = f'<a href="{html.escape(track.webpage_url, quote=True)}">{title}</a>'
    return (
        f"🎵 <b>{heading}</b>\n\n"
        f"<b>Title:</b> {title}\n\n"
        f"<b>Duration:</b> {_duration_text(track.duration, live=(track.source == 'Direct stream URL'))}\n"
        f"<b>Requested by:</b> <b>{html.escape(requester)}</b>"
    )


def _playing_keyboard(chat_id):
    autoplay = bool(get_setting(f"autoplay:{chat_id}", False))
    repeat = str(get_setting(f"repeat:{chat_id}", "off") or "off").upper()
    rows = [
        [
            InlineKeyboardButton("⏭ Skip", callback_data="avym:skip", style=ButtonStyle.PRIMARY),
            InlineKeyboardButton("⏹ Stop", callback_data="avym:stop", style=ButtonStyle.SUCCESS),
            InlineKeyboardButton("▶️ Resume" if get_setting(f"paused:{chat_id}", False) else "⏸ Pause", callback_data="avym:resume" if get_setting(f"paused:{chat_id}", False) else "avym:pause", style=ButtonStyle.SUCCESS if get_setting(f"paused:{chat_id}", False) else ButtonStyle.PRIMARY),
        ],
        [
            InlineKeyboardButton("➕ Queue", callback_data="avym:queue", style=ButtonStyle.PRIMARY),
            InlineKeyboardButton("✖ Close", callback_data="avym:close", style=ButtonStyle.DANGER),
        ],
        [InlineKeyboardButton(f"🎧 AUTOPLAY: {'ON' if autoplay else 'OFF'}", callback_data="avym:autoplay", style=ButtonStyle.SUCCESS if autoplay else ButtonStyle.PRIMARY)],
    ]
    threshold = int(get_setting(f"voteskip_threshold:{chat_id}", 0) or 0)
    if threshold > 0:
        votes = get_setting(f"voteskip_votes:{chat_id}", [])
        count = len(votes) if isinstance(votes, list) else 0
        rows.append([InlineKeyboardButton(f"🗳 Vote Skip · {count}/{threshold}", callback_data="avym:voteskip", style=ButtonStyle.SUCCESS)])
    return InlineKeyboardMarkup(rows)


def _queue_text(chat_id):
    current, pending = queues.snapshot(chat_id)
    lines = ["<b>🎶 AvyraMusic Queue</b>"]
    if current:
        lines.append(f"\n▶️ <b>Now:</b> {html.escape(current.title)}")
    for index, track in enumerate(pending[:10], 1):
        lines.append(f"\n<code>{index}.</code> {html.escape(track.title)}")
    if len(pending) > 10:
        lines.append(f"\n…and {len(pending) - 10} more")
    if not current and not pending:
        lines.append("\nThe queue is empty.")
    return "".join(lines)


def _queue_keyboard(chat_id):
    _, pending = queues.snapshot(chat_id)
    rows = []
    for index, track in enumerate(pending[:8], 1):
        label = (track.title or "Track").strip()
        if len(label) > 24:
            label = label[:21] + "…"
        rows.append([
            InlineKeyboardButton(f"▶ {index}. {label}", callback_data=f"avym:qplay:{index}", style=ButtonStyle.SUCCESS),
            InlineKeyboardButton("✖ Remove", callback_data=f"avym:qremove:{index}", style=ButtonStyle.DANGER),
        ])
    if rows:
        rows.append([InlineKeyboardButton("🔄 Refresh", callback_data="avym:qrefresh", style=ButtonStyle.PRIMARY)])
    rows.append([InlineKeyboardButton("✖ Close", callback_data="avym:close", style=ButtonStyle.DANGER)])
    return InlineKeyboardMarkup(rows)


def _queued_keyboard(position):
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("▶ Play Now", callback_data=f"avym:playnow:{position}", style=ButtonStyle.SUCCESS),
        InlineKeyboardButton("✖ Close", callback_data="avym:close", style=ButtonStyle.DANGER),
    ]])


def _edit_track_status(message, status, track, heading, requester, keyboard):
    edit_status(
        message,
        status,
        _track_message(track, heading, requester),
        parse_mode=ParseMode.HTML,
        reply_markup=keyboard,
        link_preview_options=LinkPreviewOptions(is_disabled=True),
    )


@bot.on_callback_query(filters.regex("^avym:(skip|stop|pause|resume|queue|close|autoplay|repeat|voteskip|playnow(?::[1-9][0-9]*)?)$"))
def track_control_callback(_, query):
    action = query.data.split(":", 1)[1]
    msg = query.message
    chat_id = msg.chat.id
    user = query.from_user
    if action == "close":
        query.answer()
        msg.delete()
        return
    if action == "voteskip":
        threshold = int(get_setting(f"voteskip_threshold:{chat_id}", 0) or 0)
        current = queues.current(chat_id)
        if threshold < 2:
            return query.answer("Vote skip is disabled in this group.", show_alert=True)
        if not current:
            return query.answer("Nothing is playing right now.", show_alert=True)
        if not user:
            return query.answer("Your account could not be identified.", show_alert=True)
        votes = get_setting(f"voteskip_votes:{chat_id}", [])
        votes = votes if isinstance(votes, list) else []
        if user.id in votes:
            return query.answer(f"You have already voted ({len(votes)}/{threshold}).", show_alert=True)
        votes.append(user.id)
        set_setting(f"voteskip_votes:{chat_id}", votes)
        if len(votes) < threshold:
            msg.edit_reply_markup(_playing_keyboard(chat_id))
            return query.answer(f"Vote registered: {len(votes)}/{threshold}")

        set_setting(f"voteskip_votes:{chat_id}", [])
        current, pending = queues.snapshot(chat_id)
        try:
            if pending:
                next_track = pending[0]
                start_track(chat_id, next_track)
                next_track, discarded = queues.promote_at_discarding_previous(chat_id, 1)
                for item in discarded:
                    cleanup_track(item)
                cleanup_track(current)
                notify_track_started(chat_id, next_track)
                msg.edit_text(
                    _track_message(next_track, "Now Playing", next_track.requester_name),
                    parse_mode="html",
                    reply_markup=_playing_keyboard(chat_id),
                    link_preview_options=LinkPreviewOptions(is_disabled=True),
                )
                query.answer("🗳 Vote passed. Track skipped!")
            elif current and get_setting(f"autoplay:{chat_id}", False):
                set_setting(f"repeat:{chat_id}", "off")
                set_setting(f"loop:{chat_id}", False)
                handle_stream_end(chat_id, msg)
                msg.edit_text("🔄 <b>Vote passed — finding the next song…</b>", parse_mode="html")
                query.answer("🗳 Vote passed. Autoplay is finding the next track…")
            else:
                players.leave(playback_chat_id(chat_id))
                queues.clear(chat_id)
                cleanup_track(current)
                msg.edit_text("⏹️ <b>Vote passed — playback stopped.</b>", parse_mode="html")
                query.answer("🗳 Vote passed. Playback stopped.")
        except Exception as exc:
            log.exception("Vote-skip failed in chat %s", chat_id)
            try:
                query.answer(f"Vote passed, but skip failed: {str(exc)[:120]}", show_alert=True)
            except Exception:
                pass
        return
    if not user or not is_admin(bot, chat_id, user.id):
        return query.answer("Only group admins can use these controls.", show_alert=True)
    try:
        if action == "skip":
            next_track = queues.peek_next(chat_id)
            current = queues.current(chat_id)
            if next_track is None:
                if current and get_setting(f"autoplay:{chat_id}", False):
                    # A manual skip must bypass repeat-track/legacy-loop mode.
                    set_setting(f"repeat:{chat_id}", "off")
                    set_setting(f"loop:{chat_id}", False)
                    msg.edit_text(
                        "🔄 <b>Autoplay is finding your next song…</b>",
                        parse_mode="html",
                        reply_markup=_playing_keyboard(chat_id),
                    )
                    query.answer("⏭️ Finding the next song with autoplay…")
                    handle_stream_end(chat_id, msg)
                    return
                players.leave(playback_chat_id(chat_id))
                queues.clear(chat_id)
                cleanup_track(current)
                query.answer("Queue finished.")
                msg.edit_text("⏹️ Playback stopped — queue is empty.")
                return
            start_track(chat_id, next_track)
            queues.promote_next(chat_id)
            set_setting(f"voteskip_votes:{chat_id}", [])
            notify_track_started(chat_id, next_track)
            cleanup_track(current)
            query.answer("Skipped.")
            msg.edit_text(
                _track_message(next_track, "Started streaming", next_track.requester_name),
                parse_mode="html",
                reply_markup=_playing_keyboard(chat_id),
                link_preview_options=LinkPreviewOptions(is_disabled=True),
            )
            return
        if action == "stop":
            current, pending = queues.snapshot(chat_id)
            players.leave(playback_chat_id(chat_id))
            queues.clear(chat_id)
            cleanup_track(current)
            for item in pending:
                cleanup_track(item)
            query.answer("Playback stopped.")
            msg.edit_text("⏹️ <b>Playback stopped and queue cleared.</b>", parse_mode="html")
            return
        if action in ("pause", "resume"):
            paused = action == "pause"
            players.call_action(playback_chat_id(chat_id), "pause" if paused else "resume")
            set_setting(f"paused:{chat_id}", paused)
            query.answer("Paused." if paused else "Resumed.")
            msg.edit_reply_markup(_playing_keyboard(chat_id))
            return
        if action == "queue":
            bot.send_message(
                chat_id,
                _queue_text(chat_id),
                parse_mode="html",
                reply_markup=_queue_keyboard(chat_id),
                link_preview_options=LinkPreviewOptions(is_disabled=True),
            )
            query.answer("Queue opened.")
            return
        if action == "autoplay":
            key = f"autoplay:{chat_id}"
            enabled = not bool(get_setting(key, False))
            set_setting(key, enabled)
            if not enabled:
                set_setting(f"autoplay_history:{chat_id}", [])
            query.answer(f"Autoplay {'enabled' if enabled else 'disabled'}.")
            msg.edit_reply_markup(_playing_keyboard(chat_id))
            return
        if action == "repeat":
            modes = ("off", "track", "queue")
            current_mode = str(get_setting(f"repeat:{chat_id}", "off") or "off").lower()
            if current_mode not in modes:
                current_mode = "track" if get_setting(f"loop:{chat_id}", False) else "off"
            next_mode = modes[(modes.index(current_mode) + 1) % len(modes)]
            set_setting(f"repeat:{chat_id}", next_mode)
            set_setting(f"loop:{chat_id}", next_mode == "track")
            query.answer("Repeat: " + next_mode.upper())
            msg.edit_reply_markup(_playing_keyboard(chat_id))
            return
        if action.startswith("playnow"):
            parts = action.split(":", 1)
            position = int(parts[1]) if len(parts) == 2 else 1
            current, pending = queues.snapshot(chat_id)
            if position < 1 or position > len(pending):
                return query.answer("This queue position is no longer available. Refresh the queue.", show_alert=True)
            next_track = pending[position - 1]
            start_track(chat_id, next_track)
            next_track, discarded_tracks = queues.promote_at_discarding_previous(chat_id, position)
            for discarded in discarded_tracks:
                cleanup_track(discarded)
            notify_track_started(chat_id, next_track)
            cleanup_track(current)
            bot.send_message(
                chat_id,
                _track_message(next_track, "Started streaming", next_track.requester_name),
                parse_mode=ParseMode.HTML,
                reply_markup=_playing_keyboard(chat_id),
                link_preview_options=LinkPreviewOptions(is_disabled=True),
            )
            try:
                msg.delete()
            except Exception:
                log.debug("Could not remove queued-track message after Play Now")
            query.answer("▶️ Playing now.")
            return
    except Exception as exc:
        log.exception("Playback button action failed: %s", action)
        try:
            query.answer(f"Action failed: {str(exc)[:150]}", show_alert=True)
        except Exception:
            pass


@bot.on_message(filters.command(["play", "fplay", "vplay", "fvplay", "live"]) & filters.group)
def play_cmd(_, message):
    if not message.from_user:
        return send_reply(message, "Anonymous admins cannot request tracks. Send the command from your personal account.")
    if len(message.command) < 2 and not message.reply_to_message:
        return send_reply(message, "Usage: <code>/play song name or URL</code>", parse_mode="html")
    if get_setting("maintenance", False) and message.from_user.id != OWNER_ID:
        return send_reply(message, "🛠 AvyraMusic is under maintenance. Please try again later.")
    command_name = message.command[0].lower().split("@", 1)[0]
    if command_name in ("fplay", "fvplay") and not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins and authorized users can force-play.")
    if get_setting(f"playmode:{message.chat.id}", "everyone") == "admin" and not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins and authorized users can play music.")
    if not players.available:
        return send_reply(message, "Assistant session missing. Configure <code>SESSION, SESSION1, SESSION2, ...</code> first.", parse_mode="html")
    query = " ".join(message.command[1:]).strip()
    if (command_name == "live" or is_direct_stream_url(query)) and not _can_use_external_streams(message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins, owner, sudo or authorized users can use direct stream URLs.")
    if command_name == "live" and (not query or not is_direct_stream_url(query)):
        return send_reply(message, "Usage: /live https://example.com/live.m3u8")
    replied = message.reply_to_message
    if not query and not replied:
        return send_reply(message, "Reply to an audio file or use <code>/play song name</code>.", parse_mode="html")
    status = send_reply(message, "[🔍](https://web.telegram.org/k/assets/img/emoji/1f50d.png) <b>Searching and downloading...</b>", parse_mode="html")
    track = None
    try:
        requester_name = message.from_user.first_name or "Listener"
        command = command_name
        if query and urlparse(query).scheme in ("http", "https") and multiplatform.is_playlist_url(query):
            playlist = resolve_playlist_tracks(
                query, message.from_user.id, requester_name, limit=15
            )
            chat_id = message.chat.id
            with queues.lock(chat_id):
                current, pending = queues.snapshot(chat_id)
                force = command_name in ("fplay", "fvplay")
                if current is None or force:
                    first, rest = playlist[0], playlist[1:]
                    try:
                        start_track(chat_id, first)
                    except Exception:
                        for item in playlist:
                            cleanup_track(item)
                        raise
                    if force:
                        queues.clear(chat_id)
                        cleanup_track(current)
                        for item in pending:
                            cleanup_track(item)
                    queues.set_current(chat_id, first)
                    set_setting(f"voteskip_votes:{chat_id}", [])
                    for item in rest:
                        queues.add(chat_id, item)
                    set_setting(f"autoplay:{chat_id}", False)
                    set_setting(f"autoplay_history:{chat_id}", [])
                    notify_track_started(chat_id, first, message.chat.title)
                    _edit_track_status(
                        message, status, first, "Playlist started",
                        requester_name, _playing_keyboard(chat_id),
                    )
                else:
                    for item in playlist:
                        queues.add(chat_id, item)
                    edit_status(
                        message, status,
                        f"📂 Added <b>{len(playlist)}</b> playlist tracks to the queue.",
                        parse_mode="html",
                    )
            return
        if not query and replied:
            track = resolve_telegram_audio(bot, replied, message.from_user.id, requester_name)
        elif query and is_direct_stream_url(query):
            track = resolve_direct_stream(
                query, message.from_user.id, requester_name,
                video=command in ("vplay", "fvplay"),
            )
        elif command in ("vplay", "fvplay"):
            track = resolve_video_track(query, message.from_user.id, requester_name)
        else:
            track = resolve_track(query, message.from_user.id, requester_name)
        chat_id = message.chat.id
        with queues.lock(chat_id):
            current, pending = queues.snapshot(chat_id)
            force = command_name in ("fplay", "fvplay")
            if current is None or force:
                try:
                    start_track(chat_id, track)
                    if force:
                        queues.clear(chat_id)
                        cleanup_track(current)
                        for queued in pending:
                            cleanup_track(queued)
                    if current is None:
                        set_setting(f"autoplay:{chat_id}", False)
                    queues.set_current(chat_id, track)
                    set_setting(f"voteskip_votes:{chat_id}", [])
                    set_setting(f"autoplay_history:{chat_id}", [])
                    notify_track_started(chat_id, track, message.chat.title)
                    _edit_track_status(
                        message, status, track, "Started streaming",
                        message.from_user.first_name if message.from_user else "Unknown",
                        _playing_keyboard(chat_id),
                    )
                except Exception as exc:
                    cleanup_track(track)
                    edit_status(message, status, f"Couldn't start voice chat: <code>{html.escape(str(exc)[:300])}</code>", parse_mode="html")
            else:
                position = queues.add(chat_id, track)
                _edit_track_status(
                    message, status, track, f"Added to queue: {position}",
                    message.from_user.first_name if message.from_user else "Unknown",
                    _queued_keyboard(position),
                )
    except Exception as exc:
        cleanup_track(track)
        log.exception("Track resolution failed")
        edit_status(message, status, f"Couldn't find that track: <code>{html.escape(str(exc)[:250])}</code>", parse_mode="html")


@bot.on_message(filters.command("queue") & filters.group)
def queue_cmd(_, message):
    send_reply(
        message,
        _queue_text(message.chat.id),
        parse_mode="html",
        reply_markup=_queue_keyboard(message.chat.id),
        link_preview_options=LinkPreviewOptions(is_disabled=True),
    )


@bot.on_callback_query(filters.regex(r"^avym:q(play|remove):[1-9][0-9]*$|^avym:qrefresh$"))
def queue_action_callback(_, query):
    message = query.message
    user = query.from_user
    chat_id = message.chat.id
    if not user or not is_admin(bot, chat_id, user.id):
        return query.answer("Only group admins can manage the queue.", show_alert=True)
    if query.data == "avym:qrefresh":
        message.edit_text(
            _queue_text(chat_id),
            parse_mode="html",
            reply_markup=_queue_keyboard(chat_id),
            link_preview_options=LinkPreviewOptions(is_disabled=True),
        )
        query.answer("Queue refreshed.")
        return
    _, raw_kind, position_text = query.data.split(":")
    kind = raw_kind[1:]
    position = int(position_text)
    try:
        if kind == "remove":
            removed = queues.remove_at(chat_id, position)
            cleanup_track(removed)
            message.edit_text(
                _queue_text(chat_id),
                parse_mode="html",
                reply_markup=_queue_keyboard(chat_id),
                link_preview_options=LinkPreviewOptions(is_disabled=True),
            )
            query.answer("Removed from queue.")
            return
        current, pending = queues.snapshot(chat_id)
        if position < 1 or position > len(pending):
            return query.answer("That queue item is no longer available.", show_alert=True)
        selected = pending[position - 1]
        start_track(chat_id, selected)
        selected, discarded = queues.promote_at_discarding_previous(chat_id, position)
        for item in discarded:
            cleanup_track(item)
        cleanup_track(current)
        set_setting(f"voteskip_votes:{chat_id}", [])
        notify_track_started(chat_id, selected)
        message.edit_text(
            _track_message(selected, "Started streaming", selected.requester_name),
            parse_mode="html",
            reply_markup=_playing_keyboard(chat_id),
            link_preview_options=LinkPreviewOptions(is_disabled=True),
        )
        query.answer("▶️ Playing selected track now.")
    except Exception as exc:
        log.exception("Queue action %s failed in %s", query.data, chat_id)
        try:
            query.answer(f"Queue action failed: {str(exc)[:120]}", show_alert=True)
        except Exception:
            pass


@bot.on_message(filters.command("skip") & filters.group)
def skip_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can skip tracks.")
    chat_id = message.chat.id
    try:
        skip_count = int(message.command[1]) if len(message.command) > 1 else 1
        if skip_count < 1:
            raise ValueError("Skip count must be at least 1.")
    except ValueError as exc:
        return send_reply(message, f"Usage: /skip [count]\n<code>{html.escape(str(exc))}</code>", parse_mode="html")
    with queues.lock(chat_id):
        current, pending = queues.snapshot(chat_id)
        if not current:
            return send_reply(message, "Nothing is playing right now.")
        if pending and skip_count <= len(pending):
            position = skip_count
            next_track = pending[position - 1]
            try:
                start_track(chat_id, next_track)
                next_track, discarded = queues.promote_at_discarding_previous(chat_id, position)
                set_setting(f"voteskip_votes:{chat_id}", [])
                for item in discarded:
                    cleanup_track(item)
                cleanup_track(current)
                notify_track_started(chat_id, next_track, message.chat.title)
                send_reply(
                    message,
                    _track_message(next_track, "Now Playing", next_track.requester_name or message.from_user.first_name or "Listener"),
                    parse_mode=ParseMode.HTML,
                    reply_markup=_playing_keyboard(chat_id),
                    link_preview_options=LinkPreviewOptions(is_disabled=True),
                )
            except Exception as exc:
                log.exception("Skip failed in chat %s", chat_id)
                send_reply(message, f"Skip failed: <code>{html.escape(str(exc)[:250])}</code>", parse_mode="html")
            return
        if get_setting(f"autoplay:{chat_id}", False):
            # When /skip passes the end of the queue, discard remaining items
            # and let the shared stream-end handler start the recommendation worker.
            queues.clear_pending(chat_id)
            for item in pending:
                cleanup_track(item)
            set_setting(f"repeat:{chat_id}", "off")
            set_setting(f"loop:{chat_id}", False)
            status = send_reply(
                message,
                "🔄 <b>Autoplay is finding your next song…</b>",
                parse_mode="html",
            )
            handle_stream_end(chat_id, status)
            return

        players.leave(playback_chat_id(chat_id))
        queues.clear(chat_id)
        cleanup_track(current)
        for item in pending:
            cleanup_track(item)
        send_reply(message, "⏹️ Queue finished. Left the voice chat.")


@bot.on_message(filters.command("remove") & filters.group)
def remove_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can edit the queue.")
    try:
        position = int(message.command[1]) if len(message.command) > 1 else 0
        track = queues.remove_at(message.chat.id, position)
        cleanup_track(track)
        send_reply(message, f"🗑 Removed: <b>{html.escape(track.title)}</b>", parse_mode="html")
    except (ValueError, IndexError) as exc:
        send_reply(message, f"Remove failed: <code>{html.escape(str(exc))}</code>", parse_mode="html")


@bot.on_message(filters.command("move") & filters.group)
def move_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can edit the queue.")
    try:
        source, target = int(message.command[1]), int(message.command[2])
        queues.move(message.chat.id, source, target)
        send_reply(message, f"↕️ Moved queue item {source} to {target}." )
    except (ValueError, IndexError) as exc:
        send_reply(message, f"Move failed: <code>{html.escape(str(exc))}</code>", parse_mode="html")


@bot.on_message(filters.command("clear") & filters.group)
def clear_queue_cmd(_, message):
    if not message.from_user or not is_admin(bot, message.chat.id, message.from_user.id):
        return send_reply(message, "Only group admins can clear the queue.")
    _, pending = queues.snapshot(message.chat.id)
    count = queues.clear_pending(message.chat.id)
    for track in pending:
        cleanup_track(track)
    send_reply(message, f"🧹 Cleared {count} pending track(s). Current playback continues.")


@bot.on_message(filters.command(["lyrics", "lyric"]) & filters.group)
def lyrics_cmd(_, message):
    query = " ".join(message.command[1:]).strip()
    if not query:
        current = queues.current(message.chat.id)
        if not current:
            return send_reply(message, "Usage: /lyrics song name (or play a song first).")
        query = current.title
    try:
        data = multiplatform.lyrics(query)
        text_value = data.get("lyrics") or data.get("text") or data.get("plain_lyrics") or data.get("synced_lyrics")
        if isinstance(text_value, dict):
            text_value = text_value.get("lyrics") or text_value.get("text")
        if not isinstance(text_value, str) or not text_value.strip():
            return send_reply(message, "No lyrics were found for that track.")
        title = data.get("title") or query
        body = f"<b>🎤 {html.escape(str(title))}</b>\n\n{html.escape(text_value.strip())}"
        if len(body) > 3900:
            body = body[:3850].rsplit("\n", 1)[0] + "\n…"
        send_reply(message, body, parse_mode="html", link_preview_options=LinkPreviewOptions(is_disabled=True))
    except Exception as exc:
        log.warning("Lyrics request failed: %s", exc)
        send_reply(message, f"Lyrics unavailable: <code>{html.escape(str(exc)[:180])}</code>", parse_mode="html")
