"""Environment helpers for AvyraMusic."""
from __future__ import annotations

import os
import re
from collections.abc import Mapping


def load_assistant_sessions(environ: Mapping[str, str] | None = None) -> list[str]:
    """Read SESSION, SESSION1, SESSION2, ... in numeric order.

    Empty values are ignored, gaps are allowed, and duplicate session strings
    are removed so one Telegram account is never started twice accidentally.
    """
    source = os.environ if environ is None else environ
    sessions: list[str] = []

    primary = source.get("SESSION", "").strip()
    if primary:
        sessions.append(primary)

    numbered: list[tuple[int, str, str]] = []
    for name, raw_value in source.items():
        match = re.fullmatch(r"SESSION(\d+)", name)
        value = raw_value.strip()
        if match and value:
            numbered.append((int(match.group(1)), name, value))

    for _, _, value in sorted(numbered):
        if value not in sessions:
            sessions.append(value)

    return sessions
