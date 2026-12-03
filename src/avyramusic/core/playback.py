from __future__ import annotations

import asyncio
import inspect
import logging
import threading
from concurrent.futures import TimeoutError as FutureTimeoutError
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
    """Own assistant clients and PyTgCalls on one dedicated asyncio loop."""

    def __init__(self, api_id: int, api_hash: str, sessions: list[str]) -> None:
        self.players: list[AssistantPlayer] = []
        self._chat_player: dict[int, AssistantPlayer] = {}
        self._lock = RLock()
        self._on_end: Callable[[int], None] | None = None
        self._seek_offsets: dict[int, int] = {}
        self._speeds: dict[int, float] = {}
        self._loop = asyncio.new_event_loop()
        self._loop_ready = threading.Event()
        self._loop_thread = threading.Thread(
            target=self._run_loop,
            name="avyra-pytgcalls-loop",
            daemon=True,
        )
        self._loop_thread.start()
        if not self._loop_ready.wait(timeout=10):
            raise RuntimeError("PyTgCalls event loop did not start")
        self.players = self._submit(self._build_players(api_id, api_hash, sessions))

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop_ready.set()
        self._loop.run_forever()
        pending = asyncio.all_tasks(self._loop)
        for task in pending:
            task.cancel()
        if pending:
            self._loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
        self._loop.close()

    async def _build_players(self, api_id: int, api_hash: str, sessions: list[str]) -> list[AssistantPlayer]:
        players: list[AssistantPlayer] = []
        for index, session in enumerate(sessions, start=1):
            client = Client(
                f"avyramusic_assistant_{index}",
                api_id=api_id,
                api_hash=api_hash,
                session_string=session,
            )
            calls = PyTgCalls(client)
            player = AssistantPlayer(client, calls, set())
            players.append(player)

            @calls.on_update(call_filters.stream_end())
            async def stream_ended(_, update, player_ref=player):
                chat_id = getattr(update, "chat_id", None)
                if chat_id is None:
                    return
                log.info(
                    "Stream ended: chat=%s assistant=%s",
                    chat_id,
                    player_ref.client.name,
                )
                callback = self._on_end
                # Queue handling is synchronous; run it outside the PyTgCalls loop.
                if callback and self._chat_player.get(chat_id) is player_ref:
                    threading.Thread(
                        target=callback,
                        args=(chat_id,),
                        name=f"avyra-stream-end-{chat_id}",
                        daemon=True,
                    ).start()
        return players

    def _submit(self, coroutine, timeout: float = 120):
        if not self._loop.is_running():
            coroutine.close()
            raise RuntimeError("PyTgCalls event loop is not running")
        future = asyncio.run_coroutine_threadsafe(coroutine, self._loop)
        try:
            return future.result(timeout=timeout)
        except FutureTimeoutError:
            future.cancel()
            raise TimeoutError("Timed out waiting for the PyTgCalls event loop")

    @staticmethod
    async def _invoke(target, method_name: str, *args):
        method = getattr(target, method_name)
        result = method(*args)
        if inspect.isawaitable(result):
            return await result
        return result

    @property
    def available(self) -> bool:
        return bool(self.players)

    def set_end_callback(self, callback: Callable[[int], None]) -> None:
        self._on_end = callback

    async def _start_all(self) -> None:
        started: list[AssistantPlayer] = []
        try:
            for player in self.players:
                await self._invoke(player.client, "start")
                started.append(player)
                await self._invoke(player.calls, "start")
                account = await self._invoke(player.client, "get_me")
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
                    await self._invoke(player.calls, "stop")
                except Exception:
                    log.exception("Could not stop PyTgCalls during startup rollback")
                try:
                    await self._invoke(player.client, "stop")
                except Exception:
                    log.exception("Could not stop assistant during startup rollback")
            raise

    def start(self) -> None:
        if self.players:
            self._submit(self._start_all())

    async def _stop_all(self) -> None:
        for player in reversed(self.players):
            try:
                await self._invoke(player.calls, "stop")
            except Exception:
                log.exception("Failed to stop PyTgCalls for %s", player.client.name)
            try:
                await self._invoke(player.client, "stop")
            except Exception:
                log.exception("Failed to stop assistant %s", player.client.name)

    def stop(self) -> None:
        try:
            if self._loop.is_running():
                self._submit(self._stop_all())
        finally:
            if self._loop.is_running():
                self._loop.call_soon_threadsafe(self._loop.stop)
            if self._loop_thread.is_alive() and threading.current_thread() is not self._loop_thread:
                self._loop_thread.join(timeout=10)

    def active_chat_ids(self) -> list[int]:
        """Return a consistent snapshot of chats currently assigned to assistants."""
        with self._lock:
            # The assignment map is the source of truth; per-assistant sets are
            # maintained for load balancing and can become stale after failures.
            active = set(self._chat_player)
            for player in self.players:
                player.active_chats.intersection_update(active)
            return sorted(active)

    def assistant_label(self, chat_id: int) -> str | None:
        with self._lock:
            player = self._chat_player.get(chat_id)
            if player is None:
                return None
            try:
                account = self._submit(self._invoke(player.client, "get_me"))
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

    async def _play_on(self, player: AssistantPlayer, chat_id: int, stream) -> None:
        await self._invoke(player.calls, "play", chat_id, stream)

    async def _leave_on(self, player: AssistantPlayer, chat_id: int) -> None:
        await self._invoke(player.calls, "leave_call", chat_id)

    def play(self, chat_id: int, track: Track) -> None:
        if not self.players:
            raise RuntimeError("No assistant session configured. Set SESSION, SESSION1, SESSION2, ... in the environment.")
        last_error: Exception | None = None
        with self._lock:
            for player in self._candidates(chat_id):
                try:
                    if track.is_video:
                        stream = MediaStream(track.url, headers=track.headers)
                    else:
                        # /play must always be audio-only, even when a provider
                        # returns a container/URL that also contains a video stream.
                        stream = MediaStream(
                            track.url,
                            audio_flags=MediaStream.Flags.REQUIRED,
                            video_flags=MediaStream.Flags.IGNORE,
                            headers=track.headers,
                        )
                    self._submit(self._play_on(player, chat_id, stream))
                    previous = self._chat_player.get(chat_id)
                    if previous and previous is not player:
                        try:
                            self._submit(self._leave_on(previous, chat_id))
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
                    log.warning(
                        "Assistant %s could not play chat %s: %s",
                        player.client.name,
                        chat_id,
                        exc,
                        exc_info=True,
                    )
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
        self._submit(self._play_on(player, chat_id, stream))
        self._seek_offsets[chat_id] = offset

    def set_speed(self, chat_id: int, track: Track, speed: float) -> None:
        if track.is_video:
            raise RuntimeError("Speed control is currently available for audio tracks only.")
        player = self._chat_player.get(chat_id)
        if player is None:
            raise RuntimeError("No AvyraMusic assistant is currently assigned to this chat.")
        offset = self._seek_offsets.get(chat_id, 0)
        self._submit(self._play_on(player, chat_id, self._audio_stream(track, offset, speed)))
        self._speeds[chat_id] = speed

    async def _get_time(self, player: AssistantPlayer, chat_id: int):
        return await self._invoke(player.calls, "time", chat_id)

    def current_time(self, chat_id: int) -> int:
        player = self._chat_player.get(chat_id)
        if player is None:
            raise RuntimeError("No AvyraMusic assistant is currently assigned to this chat.")
        elapsed = self._submit(self._get_time(player, chat_id))
        return self._seek_offsets.get(chat_id, 0) + int((elapsed or 0) * self._speeds.get(chat_id, 1.0))

    def call_action(self, chat_id: int, action: str, *args) -> None:
        player = self._chat_player.get(chat_id)
        if player is None:
            raise RuntimeError("No AvyraMusic assistant is currently assigned to this chat.")
        if not callable(getattr(player.calls, action, None)):
            raise RuntimeError(f"PyTgCalls does not support {action}.")
        self._submit(self._invoke(player.calls, action, chat_id, *args))

    def leave(self, chat_id: int) -> None:
        with self._lock:
            player = self._chat_player.get(chat_id)
            if player is None:
                return
            try:
                self._submit(self._leave_on(player, chat_id))
            finally:
                player.active_chats.discard(chat_id)
                self._chat_player.pop(chat_id, None)
                self._seek_offsets.pop(chat_id, None)
                self._speeds.pop(chat_id, None)
