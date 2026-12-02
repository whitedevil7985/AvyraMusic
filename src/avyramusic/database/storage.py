from __future__ import annotations

import logging
from threading import RLock
from typing import Any

from pymongo import MongoClient
from pymongo.errors import PyMongoError

from ..config import MONGO_DB_URI, DB_NAME

log = logging.getLogger("avyramusic.storage")
_lock = RLock()
_memory: dict[str, Any] = {
    "sudo": set(),
    "auth": set(),
    "settings": {},
    "users": set(),
    "chats": set(),
    "group_auth": {},
    "banned": set(),
}
_db = None
_banned_cache_loaded = False
if MONGO_DB_URI:
    try:
        _client = MongoClient(MONGO_DB_URI, serverSelectionTimeoutMS=3000)
        _client.admin.command("ping")
        _db = _client[DB_NAME]
        log.info("MongoDB connected: %s", DB_NAME)
    except PyMongoError:
        log.exception("MongoDB unavailable; using process-local fallback storage")


def _ids(kind: str) -> set[int]:
    if _db is None:
        return set(_memory[kind])
    try:
        return {int(item["user_id"]) for item in _db[kind].find({}, {"user_id": 1})}
    except (PyMongoError, KeyError, TypeError, ValueError):
        log.exception("Could not read %s list", kind)
        return set(_memory[kind])


def has_access(kind: str, user_id: int) -> bool:
    if _db is None:
        return user_id in _memory[kind]
    try:
        return _db[kind].find_one({"user_id": int(user_id)}, {"_id": 1}) is not None
    except PyMongoError:
        log.exception("Could not check %s access", kind)
        return user_id in _memory[kind]


def add_access(kind: str, user_id: int) -> None:
    if kind not in ("sudo", "auth"):
        raise ValueError("Unsupported access list")
    with _lock:
        if _db is None:
            _memory[kind].add(int(user_id))
            return
        try:
            _db[kind].update_one({"user_id": int(user_id)}, {"$set": {"user_id": int(user_id)}}, upsert=True)
        except PyMongoError:
            log.exception("Could not persist %s user", kind)
            _memory[kind].add(int(user_id))


def remove_access(kind: str, user_id: int) -> None:
    if kind not in ("sudo", "auth"):
        raise ValueError("Unsupported access list")
    with _lock:
        if _db is None:
            _memory[kind].discard(int(user_id))
            return
        try:
            _db[kind].delete_one({"user_id": int(user_id)})
        except PyMongoError:
            log.exception("Could not remove %s user", kind)
            _memory[kind].discard(int(user_id))


def get_setting(key: str, default: Any = None) -> Any:
    if _db is None:
        return _memory["settings"].get(key, default)
    try:
        doc = _db.settings.find_one({"key": key}, {"value": 1})
        return doc.get("value", default) if doc else default
    except PyMongoError:
        log.exception("Could not read setting %s", key)
        return _memory["settings"].get(key, default)


def set_setting(key: str, value: Any) -> None:
    with _lock:
        _memory["settings"][key] = value
        if _db is not None:
            try:
                _db.settings.update_one({"key": key}, {"$set": {"value": value}}, upsert=True)
            except PyMongoError:
                log.exception("Could not persist setting %s", key)


def stats() -> dict[str, int]:
    result = {"sudo": len(_ids("sudo")), "auth": len(_ids("auth")), "banned": len(get_banned_users()) if "get_banned_users" in globals() else len(_memory["banned"])}
    if _db is not None:
        try:
            result["settings"] = _db.settings.count_documents({})
        except PyMongoError:
            result["settings"] = len(_memory["settings"])
    else:
        result["settings"] = len(_memory["settings"])
    result["users"] = len(get_users())
    result["chats"] = len(get_chats()) if "get_chats" in globals() else len(_memory["chats"])
    return result



def register_user(user_id: int) -> None:
    """Remember users who have opened the bot, for owner broadcasts."""
    user_id = int(user_id)
    with _lock:
        if _db is None:
            _memory["users"].add(user_id)
            return
        try:
            _db.users.update_one(
                {"user_id": user_id},
                {"$set": {"user_id": user_id}},
                upsert=True,
            )
        except PyMongoError:
            log.exception("Could not register user %s", user_id)
            _memory["users"].add(user_id)


def get_users() -> list[int]:
    if _db is None:
        return sorted(_memory["users"])
    try:
        return [int(item["user_id"]) for item in _db.users.find({}, {"user_id": 1})]
    except (PyMongoError, KeyError, TypeError, ValueError):
        log.exception("Could not read registered users")
        return sorted(_memory["users"])


def register_chat(chat_id: int) -> None:
    """Remember groups where the bot is present, for owner broadcasts."""
    chat_id = int(chat_id)
    with _lock:
        if _db is None:
            _memory["chats"].add(chat_id)
            return
        try:
            _db.chats.update_one(
                {"chat_id": chat_id},
                {"$set": {"chat_id": chat_id}},
                upsert=True,
            )
        except PyMongoError:
            log.exception("Could not register group %s", chat_id)
            _memory["chats"].add(chat_id)


def get_chats() -> list[int]:
    if _db is None:
        return sorted(_memory["chats"])
    try:
        return [int(item["chat_id"]) for item in _db.chats.find({}, {"chat_id": 1})]
    except (PyMongoError, KeyError, TypeError, ValueError):
        log.exception("Could not read registered groups")
        return sorted(_memory["chats"])


def has_chat_auth(chat_id: int, user_id: int) -> bool:
    chat_id, user_id = int(chat_id), int(user_id)
    if _db is None:
        return user_id in _memory["group_auth"].get(chat_id, set())
    try:
        return _db.group_auth.find_one(
            {"chat_id": chat_id, "user_id": user_id}, {"_id": 1}
        ) is not None
    except PyMongoError:
        log.exception("Could not check group authorization for %s in %s", user_id, chat_id)
        return user_id in _memory["group_auth"].get(chat_id, set())


def add_chat_auth(chat_id: int, user_id: int) -> None:
    chat_id, user_id = int(chat_id), int(user_id)
    with _lock:
        _memory["group_auth"].setdefault(chat_id, set()).add(user_id)
        if _db is not None:
            try:
                _db.group_auth.update_one(
                    {"chat_id": chat_id, "user_id": user_id},
                    {"$set": {"chat_id": chat_id, "user_id": user_id}},
                    upsert=True,
                )
            except PyMongoError:
                log.exception("Could not persist group authorization for %s in %s", user_id, chat_id)


def remove_chat_auth(chat_id: int, user_id: int) -> None:
    chat_id, user_id = int(chat_id), int(user_id)
    with _lock:
        _memory["group_auth"].setdefault(chat_id, set()).discard(user_id)
        if _db is not None:
            try:
                _db.group_auth.delete_one({"chat_id": chat_id, "user_id": user_id})
            except PyMongoError:
                log.exception("Could not remove group authorization for %s in %s", user_id, chat_id)


def get_chat_auth(chat_id: int) -> list[int]:
    chat_id = int(chat_id)
    if _db is None:
        return sorted(_memory["group_auth"].get(chat_id, set()))
    try:
        return [
            int(item["user_id"])
            for item in _db.group_auth.find({"chat_id": chat_id}, {"user_id": 1})
        ]
    except (PyMongoError, KeyError, TypeError, ValueError):
        log.exception("Could not list group authorization for %s", chat_id)
        return sorted(_memory["group_auth"].get(chat_id, set()))



def add_banned_user(user_id: int) -> None:
    """Persist a globally blocked Telegram user."""
    user_id = int(user_id)
    with _lock:
        _memory["banned"].add(user_id)
        if _db is not None:
            try:
                _db.banned_users.update_one(
                    {"user_id": user_id},
                    {"$set": {"user_id": user_id}},
                    upsert=True,
                )
            except PyMongoError:
                log.exception("Could not persist global ban for %s", user_id)


def remove_banned_user(user_id: int) -> None:
    user_id = int(user_id)
    with _lock:
        _memory["banned"].discard(user_id)
        if _db is not None:
            try:
                _db.banned_users.delete_one({"user_id": user_id})
            except PyMongoError:
                log.exception("Could not remove global ban for %s", user_id)


def get_banned_users() -> list[int]:
    global _banned_cache_loaded
    if _db is None:
        _banned_cache_loaded = True
        return sorted(_memory["banned"])
    try:
        users = {int(item["user_id"]) for item in _db.banned_users.find({}, {"user_id": 1})}
        with _lock:
            _memory["banned"].clear()
            _memory["banned"].update(users)
            _banned_cache_loaded = True
        return sorted(users)
    except (PyMongoError, KeyError, TypeError, ValueError):
        log.exception("Could not read globally banned users")
        # Do not query MongoDB for every message if the collection is temporarily unavailable.
        _banned_cache_loaded = True
        return sorted(_memory["banned"])


def is_banned_user(user_id: int) -> bool:
    global _banned_cache_loaded
    user_id = int(user_id)
    if not _banned_cache_loaded:
        get_banned_users()
    return user_id in _memory["banned"]
