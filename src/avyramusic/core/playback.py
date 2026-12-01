from __future__ import annotations

import logging
from dataclasses import dataclass
from threading import RLock
from typing import Callable

from pyrogram import Client
from pytgcalls import PyTgCalls, filters as call_filters
from pytgcalls.types import MediaStream

from .queue import Track

log = logging.getLogger("avyramusic.playback")


@dataclass
class AssistantPlayer:
    client: Client
    calls: PyTgCalls
    active_chats: set[int]


class PlaybackManager:
    """Owns isolated PyTgCalls instances and assigns each chat to one assistant."""

    def __init__(self, api_id: int, api_hash: str, sessions: list[str]) -> None:
        self.players: list[AssistantPlayer] = []
        self._chat_player: dict[int, AssistantPlayer] = {}
        self._lock = RLock()
        self._on_end: Callable[[int], None] | None = None
        self._seek_offsets: dict[int, int] = {}
        self._speeds: dict[int, float] = {}

        for index, session in enumerate(sessions, start=1):
            client = Client(
                f"avyramusic_assistant_{index}",
                api_id=api_id,
                api_hash=api_hash,
                session_string=session,
            )
            calls = PyTgCalls(client)
            player = AssistantPlayer(client, calls, set())
            self.players.append(player)

            @calls.on_update(call_filters.stream_end())
            async def stream_ended(_, update, player_ref=player):
                chat_id = getattr(update, "chat_id", None)
                if chat_id is not None:
                    log.info("Stream ended: chat=%s assistant=%s", chat_id, player_ref.client.name)
                    callback = self._on_end
                    # Ignore late end events from an assistant that no longer owns this chat.
                    if callback and self._chat_player.get(chat_id) is player_ref:
                        callback(chat_id)

    @property
    def available(self) -> bool:
        return bool(self.players)

    def set_end_callback(self, callback: Callable[[int], None]) -> None:
        self._on_end = callback

    def start(self) -> None:
        started: list[AssistantPlayer] = []
        try:
            for player in self.players:
                player.client.start()
                started.append(player)
                player.calls.start()
                account = player.client.get_me()
                username = f"@{account.username}" if account.username else account.first_name
                log.info(
                    "Assistant started successfully: %s | %s | user_id=%s",
                    player.client.name,
                    username,
                    account.id,
                )
        except Exception:
            log.exception("Assistant startup failed; rolling back started assistants")
            for player in reversed(started):
                try:
                    player.calls.stop()
                except Exception:
                    pass
                try:
                    player.client.stop()
                except Exception:
                    pass
            raise

    def stop(self) -> None:
        for player in reversed(self.players):
            try:
                player.calls.stop()
            except Exception:
                log.exception("Failed to stop PyTgCalls for %s", player.client.name)
            try:
                player.client.stop()
            except Exception:
                log.exception("Failed to stop assistant %s", player.client.name)

    def assistant_label(self, chat_id: int) -> str | None:
        """Return the Telegram identity of the assistant assigned to a chat."""
        with self._lock:
            player = self._chat_player.get(chat_id)
            if player is None:
                return None
            try:
                account = player.client.get_me()
                return f"@{account.username}" if account.username else account.first_name
            except Exception:
                log.debug("Could not resolve assistant identity for chat %s", chat_id, exc_info=True)
                return player.client.name

    def _candidates(self, chat_id: int) -> list[AssistantPlayer]:
        assigned = self._chat_player.get(chat_id)
        ordered = sorted(self.players, key=lambda item: len(item.active_chats))
        if assigned:
            return [assigned] + [item for item in ordered if item is not assigned]
        return ordered

    def play(self, chat_id: int, track: Track) -> None:
        if not self.players:
            raise RuntimeError("No assistant session configured. Set SESSION, SESSION1, SESSION2, ... in the environment.")
        last_error: Exception | None = None
        with self._lock:
            for player in self._candidates(chat_id):
                try:
                    if track.is_video:
                        stream = MediaStream(track.url, headers=track.headers)
                    elif track.headers:
                        stream = MediaStream(
                            track.url,
                            audio_flags=MediaStream.Flags.REQUIRED,
                            video_flags=MediaStream.Flags.IGNORE,
                            headers=track.headers,
                        )
                    else:
                        stream = track.url
                    player.calls.play(chat_id, stream)
                    previous = self._chat_player.get(chat_id)
                    if previous and previous is not player:
                        try:
                            previous.calls.leave_call(chat_id)
                        except Exception:
                            log.warning(
                                "Could not release chat %s from previous assistant %s",
                                chat_id,
                                previous.client.name,
                                exc_info=True,
                            )
                        previous.active_chats.discard(chat_id)
                    self._chat_player[chat_id] = player
                    player.active_chats.add(chat_id)
                    self._seek_offsets[chat_id] = 0
                    self._speeds[chat_id] = 1.0
                    return
                except Exception as exc:
                    last_error = exc
                    log.warning("Assistant %s could not play chat %s: %s", player.client.name, chat_id, exc)
            raise RuntimeError(f"All configured assistants failed: {last_error}")

    def _audio_stream(self, track: Track, offset: int, speed: float = 1.0) -> MediaStream:
        parameters = f"--start -ss {max(0, int(offset))}"
        if speed != 1.0:
            parameters += f" --audio --mid -af atempo={speed:g}"
        return MediaStream(
            track.url,
            audio_flags=MediaStream.Flags.REQUIRED,
            video_flags=MediaStream.Flags.IGNORE,
            headers=track.headers,
            ffmpeg_parameters=parameters,
        )

    def seek(self, chat_id: int, track: Track, seconds: int) -> None:
        player = self._chat_player.get(chat_id)
        if player is None:
            raise RuntimeError("No AvyraMusic assistant is currently assigned to this chat.")
        offset = max(0, int(seconds))
        if track.is_video:
            stream = MediaStream(track.url, headers=track.headers, ffmpeg_parameters=f"--start -ss {offset}")
        else:
            stream = self._audio_stream(track, offset, self._speeds.get(chat_id, 1.0))
        player.calls.play(chat_id, stream)
        self._seek_offsets[chat_id] = offset

    def set_speed(self, chat_id: int, track: Track, speed: float) -> None:
        if track.is_video:
            raise RuntimeError("Speed control is currently available for audio tracks only.")
        player = self._chat_player.get(chat_id)
        if player is None:
            raise RuntimeError("No AvyraMusic assistant is currently assigned to this chat.")
        offset = self._seek_offsets.get(chat_id, 0)
        player.calls.play(chat_id, self._audio_stream(track, offset, speed))
        self._speeds[chat_id] = speed

    def current_time(self, chat_id: int) -> int:
        player = self._chat_player.get(chat_id)
        if player is None:
            raise RuntimeError("No AvyraMusic assistant is currently assigned to this chat.")
        elapsed = player.calls.time(chat_id)
        return self._seek_offsets.get(chat_id, 0) + int((elapsed or 0) * self._speeds.get(chat_id, 1.0))

    def call_action(self, chat_id: int, action: str, *args) -> None:
        player = self._chat_player.get(chat_id)
        if player is None:
            raise RuntimeError("No AvyraMusic assistant is currently assigned to this chat.")
        method = getattr(player.calls, action, None)
        if not callable(method):
            raise RuntimeError(f"PyTgCalls does not support {action}.")
        method(chat_id, *args)

    def leave(self, chat_id: int) -> None:
        with self._lock:
            player = self._chat_player.get(chat_id)
            if player is None:
                return
            try:
                player.calls.leave_call(chat_id)
            finally:
                player.active_chats.discard(chat_id)
                self._chat_player.pop(chat_id, None)
                self._seek_offsets.pop(chat_id, None)
                self._speeds.pop(chat_id, None)
