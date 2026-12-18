"""Async SQLite persistence layer using strictly parameterized queries."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import aiosqlite

SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;
PRAGMA busy_timeout=5000;

CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    first_name TEXT,
    last_name TEXT,
    is_banned INTEGER NOT NULL DEFAULT 0 CHECK (is_banned IN (0, 1)),
    ban_reason TEXT,
    created_at TEXT NOT NULL,
    last_active_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS downloads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    platform TEXT NOT NULL CHECK (platform IN ('tiktok', 'youtube')),
    media_type TEXT NOT NULL CHECK (media_type IN ('video', 'audio')),
    quality TEXT NOT NULL,
    title TEXT,
    media_id TEXT,
    file_size_bytes INTEGER DEFAULT 0,
    duration_seconds INTEGER DEFAULT 0,
    status TEXT NOT NULL CHECK (status IN ('completed', 'failed', 'cancelled')),
    error_message TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS bot_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_downloads_user_id ON downloads (user_id);
CREATE INDEX IF NOT EXISTS idx_downloads_created_at ON downloads (created_at);
CREATE INDEX IF NOT EXISTS idx_downloads_platform_status ON downloads (platform, status);
CREATE INDEX IF NOT EXISTS idx_users_last_active ON users (last_active_at);
CREATE INDEX IF NOT EXISTS idx_users_is_banned ON users (is_banned);
"""


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class Database:
    """Async SQLite repository for users, downloads, and bot settings."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self._conn: aiosqlite.Connection | None = None

    @property
    def conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("Database is not connected. Call connect() first.")
        return self._conn

    async def connect(self) -> None:
        if str(self.db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(str(self.db_path))
        self._conn.row_factory = aiosqlite.Row
        await self._conn.executescript(SCHEMA_SQL)
        now = _utc_now_iso()
        await self._conn.execute(
            "INSERT OR IGNORE INTO bot_settings (key, value, updated_at) VALUES (?, ?, ?)",
            ("maintenance_mode", "0", now),
        )
        await self._conn.commit()

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    async def upsert_user(
        self,
        *,
        user_id: int,
        username: str | None,
        first_name: str | None,
        last_name: str | None,
    ) -> dict[str, Any]:
        now = _utc_now_iso()
        clean_username = username.strip().lstrip("@") if username else None
        clean_first = (first_name or "")[:128] or None
        clean_last = (last_name or "")[:128] or None

        await self.conn.execute(
            """
            INSERT INTO users (user_id, username, first_name, last_name, is_banned, created_at, last_active_at)
            VALUES (?, ?, ?, ?, 0, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username = excluded.username,
                first_name = excluded.first_name,
                last_name = excluded.last_name,
                last_active_at = excluded.last_active_at
            """,
            (user_id, clean_username, clean_first, clean_last, now, now),
        )
        await self.conn.commit()
        user = await self.get_user(user_id)
        return user or {
            "user_id": user_id,
            "username": clean_username,
            "first_name": clean_first,
            "last_name": clean_last,
            "is_banned": 0,
            "ban_reason": None,
            "created_at": now,
            "last_active_at": now,
        }

    async def get_user(self, user_id: int) -> dict[str, Any] | None:
        async with self.conn.execute(
            "SELECT user_id, username, first_name, last_name, is_banned, ban_reason, created_at, last_active_at "
            "FROM users WHERE user_id = ?",
            (user_id,),
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row is not None else None

    async def set_user_banned(self, user_id: int, banned: bool, reason: str | None = None) -> bool:
        existing = await self.get_user(user_id)
        if existing is None:
            return False
        clean_reason = (reason or "").strip()[:240] or None
        await self.conn.execute(
            "UPDATE users SET is_banned = ?, ban_reason = ? WHERE user_id = ?",
            (1 if banned else 0, clean_reason if banned else None, user_id),
        )
        await self.conn.commit()
        return True

    async def is_user_banned(self, user_id: int) -> tuple[bool, str | None]:
        async with self.conn.execute(
            "SELECT is_banned, ban_reason FROM users WHERE user_id = ?",
            (user_id,),
        ) as cursor:
            row = await cursor.fetchone()
            if row is None:
                return False, None
            return bool(row["is_banned"]), row["ban_reason"]

    async def record_download(
        self,
        *,
        user_id: int,
        platform: str,
        media_type: str,
        quality: str,
        title: str | None,
        media_id: str | None,
        file_size_bytes: int = 0,
        duration_seconds: int = 0,
        status: str = "completed",
        error_message: str | None = None,
    ) -> None:
        now = _utc_now_iso()
        await self.conn.execute(
            """
            INSERT INTO downloads (
                user_id, platform, media_type, quality, title, media_id,
                file_size_bytes, duration_seconds, status, error_message, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                platform,
                media_type,
                quality[:32],
                (title or "")[:240] or None,
                (media_id or "")[:64] or None,
                max(0, int(file_size_bytes or 0)),
                max(0, int(duration_seconds or 0)),
                status,
                (error_message or "")[:240] or None,
                now,
            ),
        )
        await self.conn.commit()

    async def get_user_stats(self, user_id: int) -> dict[str, Any]:
        user = await self.get_user(user_id)
        async with self.conn.execute(
            """
            SELECT
                COUNT(CASE WHEN status = 'completed' THEN 1 END) AS total_downloads,
                COUNT(CASE WHEN status = 'completed' AND platform = 'tiktok' THEN 1 END) AS tiktok_downloads,
                COUNT(CASE WHEN status = 'completed' AND platform = 'youtube' THEN 1 END) AS youtube_downloads,
                COUNT(CASE WHEN status = 'completed' AND media_type = 'audio' THEN 1 END) AS audio_downloads
            FROM downloads
            WHERE user_id = ?
            """,
            (user_id,),
        ) as cursor:
            row = await cursor.fetchone()
            counts = dict(row) if row is not None else {}

        return {
            "total_downloads": counts.get("total_downloads", 0) or 0,
            "tiktok_downloads": counts.get("tiktok_downloads", 0) or 0,
            "youtube_downloads": counts.get("youtube_downloads", 0) or 0,
            "audio_downloads": counts.get("audio_downloads", 0) or 0,
            "created_at": user["created_at"] if user else "Unknown",
            "last_active_at": user["last_active_at"] if user else "Unknown",
        }

    async def get_global_stats(self) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        cutoff_7d = (now - timedelta(days=7)).replace(microsecond=0).isoformat()
        cutoff_24h = (now - timedelta(hours=24)).replace(microsecond=0).isoformat()
        today_prefix = now.strftime("%Y-%m-%d") + "%"

        async with self.conn.execute(
            """
            SELECT
                COUNT(*) AS total_users,
                COUNT(CASE WHEN last_active_at >= ? THEN 1 END) AS active_users_7d,
                COUNT(CASE WHEN last_active_at >= ? THEN 1 END) AS active_users_24h,
                COUNT(CASE WHEN is_banned = 1 THEN 1 END) AS banned_users
            FROM users
            """,
            (cutoff_7d, cutoff_24h),
        ) as cursor:
            user_row = dict(await cursor.fetchone() or {})

        async with self.conn.execute(
            """
            SELECT
                COUNT(CASE WHEN status = 'completed' THEN 1 END) AS total_downloads,
                COUNT(CASE WHEN status = 'completed' AND created_at LIKE ? THEN 1 END) AS downloads_today,
                COUNT(CASE WHEN status = 'completed' AND platform = 'tiktok' THEN 1 END) AS tiktok_downloads,
                COUNT(CASE WHEN status = 'completed' AND platform = 'youtube' THEN 1 END) AS youtube_downloads,
                COUNT(CASE WHEN status = 'completed' AND media_type = 'audio' THEN 1 END) AS audio_downloads,
                COUNT(CASE WHEN status = 'failed' THEN 1 END) AS failed_downloads
            FROM downloads
            """,
            (today_prefix,),
        ) as cursor:
            dl_row = dict(await cursor.fetchone() or {})

        return {**user_row, **dl_row}

    async def get_recent_downloads(self, limit: int = 10) -> list[dict[str, Any]]:
        safe_limit = max(1, min(50, int(limit)))
        async with self.conn.execute(
            """
            SELECT d.id, d.user_id, u.username, d.platform, d.media_type, d.quality,
                   d.title, d.file_size_bytes, d.status, d.created_at
            FROM downloads d
            LEFT JOIN users u ON u.user_id = d.user_id
            ORDER BY d.id DESC
            LIMIT ?
            """,
            (safe_limit,),
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def get_broadcast_recipient_ids(self) -> list[int]:
        async with self.conn.execute(
            "SELECT user_id FROM users WHERE is_banned = 0 ORDER BY user_id ASC"
        ) as cursor:
            rows = await cursor.fetchall()
            return [int(row["user_id"]) for row in rows]

    async def list_banned_users(self, limit: int = 25) -> list[dict[str, Any]]:
        safe_limit = max(1, min(100, int(limit)))
        async with self.conn.execute(
            "SELECT user_id, username, first_name, ban_reason FROM users WHERE is_banned = 1 ORDER BY last_active_at DESC LIMIT ?",
            (safe_limit,),
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def get_maintenance_mode(self) -> bool:
        async with self.conn.execute(
            "SELECT value FROM bot_settings WHERE key = ?",
            ("maintenance_mode",),
        ) as cursor:
            row = await cursor.fetchone()
            return bool(row is not None and row["value"] == "1")

    async def set_maintenance_mode(self, enabled: bool) -> bool:
        now = _utc_now_iso()
        await self.conn.execute(
            """
            INSERT INTO bot_settings (key, value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
            """,
            ("maintenance_mode", "1" if enabled else "0", now),
        )
        await self.conn.commit()
        return enabled
