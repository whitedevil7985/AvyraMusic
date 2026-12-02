from __future__ import annotations
from collections import defaultdict, deque
import random
from dataclasses import dataclass
from threading import RLock
from typing import Deque

@dataclass(frozen=True)
class Track:
    title: str
    url: str
    duration: int = 0
    requester_id: int = 0
    requester_name: str = "Unknown"
    webpage_url: str = ""
    cleanup_path: str = ""
    is_video: bool = False
    headers: dict[str, str] | None = None
    source: str = "Unknown"

class ChatQueue:
    """Thread-safe queues isolated by Telegram chat ID."""
    def __init__(self) -> None:
        self._pending: dict[int, Deque[Track]] = defaultdict(deque)
        self._current: dict[int, Track] = {}
        self._locks: dict[int, RLock] = defaultdict(RLock)

    def lock(self, chat_id: int) -> RLock:
        return self._locks[chat_id]

    def add(self, chat_id: int, track: Track) -> int:
        with self.lock(chat_id):
            self._pending[chat_id].append(track)
            return len(self._pending[chat_id])

    def start_next(self, chat_id: int) -> Track | None:
        with self.lock(chat_id):
            if not self._pending[chat_id]:
                self._current.pop(chat_id, None)
                return None
            self._current[chat_id] = self._pending[chat_id].popleft()
            return self._current[chat_id]

    def set_current(self, chat_id: int, track: Track | None) -> None:
        with self.lock(chat_id):
            if track is None:
                self._current.pop(chat_id, None)
            else:
                self._current[chat_id] = track

    def current(self, chat_id: int) -> Track | None:
        with self.lock(chat_id):
            return self._current.get(chat_id)

    def snapshot(self, chat_id: int) -> tuple[Track | None, list[Track]]:
        with self.lock(chat_id):
            return self._current.get(chat_id), list(self._pending[chat_id])

    def clear(self, chat_id: int) -> None:
        with self.lock(chat_id):
            self._pending[chat_id].clear()
            self._current.pop(chat_id, None)

    def peek_next(self, chat_id: int) -> Track | None:
        """Return the next queued track without changing queue state."""
        with self.lock(chat_id):
            return self._pending[chat_id][0] if self._pending[chat_id] else None

    def promote_next(self, chat_id: int) -> Track | None:
        """Promote the next track after the voice adapter accepted playback."""
        with self.lock(chat_id):
            if not self._pending[chat_id]:
                self._current.pop(chat_id, None)
                return None
            self._current[chat_id] = self._pending[chat_id].popleft()
            return self._current[chat_id]

    def promote_at(self, chat_id: int, position: int) -> Track:
        """Promote a selected 1-based pending position, preserving other items."""
        with self.lock(chat_id):
            items = list(self._pending[chat_id])
            if position < 1 or position > len(items):
                raise IndexError("Queue position is out of range")
            selected = items.pop(position - 1)
            self._pending[chat_id] = deque(items)
            self._current[chat_id] = selected
            return selected

    def promote_at_discarding_previous(self, chat_id: int, position: int) -> tuple[Track, list[Track]]:
        """Play a selected item and discard all pending items before it."""
        with self.lock(chat_id):
            items = list(self._pending[chat_id])
            if position < 1 or position > len(items):
                raise IndexError("Queue position is out of range")
            discarded = items[:position - 1]
            selected = items[position - 1]
            self._pending[chat_id] = deque(items[position:])
            self._current[chat_id] = selected
            return selected, discarded

    def remove_at(self, chat_id: int, position: int) -> Track:
        with self.lock(chat_id):
            if position < 1 or position > len(self._pending[chat_id]):
                raise IndexError("Queue position is out of range")
            items = list(self._pending[chat_id])
            removed = items.pop(position - 1)
            self._pending[chat_id] = deque(items)
            return removed

    def move(self, chat_id: int, source: int, target: int) -> None:
        with self.lock(chat_id):
            items = list(self._pending[chat_id])
            if source < 1 or source > len(items) or target < 1 or target > len(items):
                raise IndexError("Queue position is out of range")
            item = items.pop(source - 1)
            items.insert(target - 1, item)
            self._pending[chat_id] = deque(items)

    def clear_pending(self, chat_id: int) -> int:
        with self.lock(chat_id):
            count = len(self._pending[chat_id])
            self._pending[chat_id].clear()
            return count

    def shuffle_pending(self, chat_id: int) -> int:
        """Shuffle only upcoming tracks; the currently playing track is untouched."""
        with self.lock(chat_id):
            items = list(self._pending[chat_id])
            random.shuffle(items)
            self._pending[chat_id] = deque(items)
            return len(items)

    def skip_pending(self, chat_id: int, count: int = 1) -> Track | None:
        with self.lock(chat_id):
            for _ in range(max(0, count - 1)):
                if self._pending[chat_id]:
                    self._pending[chat_id].popleft()
            if self._pending[chat_id]:
                self._current[chat_id] = self._pending[chat_id].popleft()
                return self._current[chat_id]
            self._current.pop(chat_id, None)
            return None

queues = ChatQueue()
