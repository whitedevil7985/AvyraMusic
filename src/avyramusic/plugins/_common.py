"""Shared imports for command modules; handlers are registered on import."""
import html
import logging
from pyrogram import filters
from .. import __version__
from ..config import OWNER_ID
from ..core.runtime import *
from ..core.queue import queues, Track
from ..database.storage import add_access, remove_access, has_access, get_setting, set_setting, stats as storage_stats, register_user, get_users
from ..platforms.youtube import resolve_track, resolve_video_track, resolve_telegram_audio, is_direct_stream_url, resolve_direct_stream
from ..utils.i18n import translate
from ..utils.time import parse_timestamp, format_timestamp
