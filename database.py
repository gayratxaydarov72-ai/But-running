"""
database.py
Async SQLite persistence layer using aiosqlite.

Handles:
    - user registration / lookup
    - persona (settings) storage
    - request metrics
    - ban list
    - admin statistics
"""

import datetime
import logging
from typing import Optional

import aiosqlite

from config import settings

logger = logging.getLogger(__name__)

DEFAULT_PERSONA = "adaptive"

# Old persona key -> new key (kept so users saved under the old scheme,
# e.g. before "coder" was renamed to "codex", still resolve correctly).
LEGACY_PERSONA_MAP = {
    "coder": "codex",
}

CREATE_USERS_TABLE = """
CREATE TABLE IF NOT EXISTS users (
    user_id         INTEGER PRIMARY KEY,
    username        TEXT,
    full_name       TEXT,
    persona         TEXT DEFAULT 'adaptive',
    is_banned       INTEGER DEFAULT 0,
    total_requests  INTEGER DEFAULT 0,
    registered_at   TEXT,
    last_active_at  TEXT
);
"""

CREATE_METRICS_TABLE = """
CREATE TABLE IF NOT EXISTS request_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER,
    action      TEXT,
    created_at  TEXT
);
"""


class Database:
    """Thin async wrapper around aiosqlite for the whole bot."""

    def __init__(self, db_path: str = settings.DB_PATH):
        self.db_path = db_path
        self._conn: Optional[aiosqlite.Connection] = None

    async def connect(self) -> None:
        self._conn = await aiosqlite.connect(self.db_path)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.execute(CREATE_USERS_TABLE)
        await self._conn.execute(CREATE_METRICS_TABLE)
        await self._conn.commit()
        logger.info("Database connected and schema ensured at %s", self.db_path)

    async def close(self) -> None:
        if self._conn:
            await self._conn.close()

    # ------------------------------------------------------------------ #
    # User management
    # ------------------------------------------------------------------ #
    async def add_or_update_user(self, user_id: int, username: str | None, full_name: str) -> None:
        now = datetime.datetime.utcnow().isoformat()
        cur = await self._conn.execute("SELECT user_id FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
        if row is None:
            await self._conn.execute(
                """INSERT INTO users (user_id, username, full_name, persona, registered_at, last_active_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (user_id, username, full_name, DEFAULT_PERSONA, now, now),
            )
        else:
            await self._conn.execute(
                "UPDATE users SET username = ?, full_name = ?, last_active_at = ? WHERE user_id = ?",
                (username, full_name, now, user_id),
            )
        await self._conn.commit()

    async def get_user(self, user_id: int) -> Optional[aiosqlite.Row]:
        cur = await self._conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        return await cur.fetchone()

    async def get_all_user_ids(self) -> list[int]:
        cur = await self._conn.execute("SELECT user_id FROM users")
        rows = await cur.fetchall()
        return [r["user_id"] for r in rows]

    # ------------------------------------------------------------------ #
    # Persona / settings
    # ------------------------------------------------------------------ #
    async def set_persona(self, user_id: int, persona: str) -> None:
        await self._conn.execute("UPDATE users SET persona = ? WHERE user_id = ?", (persona, user_id))
        await self._conn.commit()

    async def get_persona(self, user_id: int) -> str:
        cur = await self._conn.execute("SELECT persona FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
        if not row:
            return DEFAULT_PERSONA
        return LEGACY_PERSONA_MAP.get(row["persona"], row["persona"])

    # ------------------------------------------------------------------ #
    # Ban management
    # ------------------------------------------------------------------ #
    async def ban_user(self, user_id: int) -> None:
        await self._conn.execute("UPDATE users SET is_banned = 1 WHERE user_id = ?", (user_id,))
        await self._conn.commit()

    async def unban_user(self, user_id: int) -> None:
        await self._conn.execute("UPDATE users SET is_banned = 0 WHERE user_id = ?", (user_id,))
        await self._conn.commit()

    async def is_banned(self, user_id: int) -> bool:
        cur = await self._conn.execute("SELECT is_banned FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
        return bool(row["is_banned"]) if row else False

    # ------------------------------------------------------------------ #
    # Metrics
    # ------------------------------------------------------------------ #
    async def log_request(self, user_id: int, action: str) -> None:
        now = datetime.datetime.utcnow().isoformat()
        await self._conn.execute(
            "INSERT INTO request_log (user_id, action, created_at) VALUES (?, ?, ?)",
            (user_id, action, now),
        )
        await self._conn.execute(
            "UPDATE users SET total_requests = total_requests + 1, last_active_at = ? WHERE user_id = ?",
            (now, user_id),
        )
        await self._conn.commit()

    async def get_stats(self) -> dict:
        cur = await self._conn.execute("SELECT COUNT(*) AS c FROM users")
        total_users = (await cur.fetchone())["c"]

        today = datetime.date.today().isoformat()
        cur = await self._conn.execute(
            "SELECT COUNT(DISTINCT user_id) AS c FROM request_log WHERE created_at LIKE ?",
            (f"{today}%",),
        )
        active_today = (await cur.fetchone())["c"]

        cur = await self._conn.execute("SELECT COUNT(*) AS c FROM request_log")
        total_requests = (await cur.fetchone())["c"]

        cur = await self._conn.execute("SELECT COUNT(*) AS c FROM users WHERE is_banned = 1")
        banned = (await cur.fetchone())["c"]

        return {
            "total_users": total_users,
            "active_today": active_today,
            "total_requests": total_requests,
            "banned_users": banned,
            "db_health": "OK",
        }


db = Database()
