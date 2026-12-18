"""Comprehensive unit tests runnable with stdlib Python (no network or external tokens required)."""

from __future__ import annotations

import asyncio
import logging
import os
import sqlite3
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

# Ensure `bot/` root is on sys.path when invoked from any working directory.
BOT_ROOT = Path(__file__).resolve().parent.parent
if str(BOT_ROOT) not in sys.path:
    sys.path.insert(0, str(BOT_ROOT))

# Provide a lightweight async wrapper over stdlib sqlite3 if aiosqlite is not installed locally.
if "aiosqlite" not in sys.modules:
    fake_aiosqlite = types.ModuleType("aiosqlite")
    fake_aiosqlite.Row = sqlite3.Row  # type: ignore[attr-defined]

    class _FakeCursorCtx:
        def __init__(self, conn: sqlite3.Connection, sql: str, params: tuple[object, ...]) -> None:
            self._conn = conn
            self._sql = sql
            self._params = params
            self._cursor: sqlite3.Cursor | None = None

        async def __aenter__(self) -> "_FakeCursor":
            self._cursor = self._conn.execute(self._sql, self._params)
            return _FakeCursor(self._cursor)

        async def __aexit__(self, *_exc: object) -> None:
            if self._cursor is not None:
                self._cursor.close()

    class _FakeCursor:
        def __init__(self, cursor: sqlite3.Cursor) -> None:
            self._cursor = cursor

        async def fetchone(self) -> sqlite3.Row | None:
            return self._cursor.fetchone()

        async def fetchall(self) -> list[sqlite3.Row]:
            return self._cursor.fetchall()

    class _FakeConn:
        def __init__(self, path: str) -> None:
            self._conn = sqlite3.connect(path)

        @property
        def row_factory(self) -> object:
            return self._conn.row_factory

        @row_factory.setter
        def row_factory(self, value: object) -> None:
            self._conn.row_factory = value  # type: ignore[assignment]

        def execute(self, sql: str, params: tuple[object, ...] = ()) -> _FakeCursorCtx:
            return _FakeCursorCtx(self._conn, sql, params)

        async def _exec_awaitable(self, sql: str, params: tuple[object, ...] = ()) -> None:
            self._conn.execute(sql, params)

        async def executescript(self, sql: str) -> None:
            self._conn.executescript(sql)

        async def commit(self) -> None:
            self._conn.commit()

        async def close(self) -> None:
            self._conn.close()

    class _DualExecute(_FakeCursorCtx):
        def __await__(self):  # type: ignore[no-untyped-def]
            async def _run() -> _FakeCursor:
                cur = self._conn.execute(self._sql, self._params)
                return _FakeCursor(cur)

            return _run().__await__()

    _FakeConn.execute = lambda self, sql, params=(): _DualExecute(self._conn, sql, params)  # type: ignore[method-assign]

    async def _connect(path: str) -> _FakeConn:
        return _FakeConn(path)

    fake_aiosqlite.connect = _connect  # type: ignore[attr-defined]
    fake_aiosqlite.Connection = _FakeConn  # type: ignore[attr-defined]
    sys.modules["aiosqlite"] = fake_aiosqlite

from config import ConfigError, load_settings
from database.db import Database
from services.queue_manager import DownloadQueueManager, PendingRequestStore
from services.rate_limiter import RateLimiter
from utils.cleanup import (
    cleanup_job_directory,
    cleanup_stale_directories,
    create_job_directory,
    ensure_within_directory,
)
from utils.formatters import (
    WELCOME_MESSAGE,
    escape_html,
    format_bytes,
    format_duration,
    format_progress_bar,
    sanitize_upload_filename,
)
from utils.logging_setup import TokenRedactionFilter
from utils.validators import (
    Platform,
    URLValidationError,
    extract_first_url,
    is_public_ip,
    is_safe_thumbnail_url,
    validate_media_url,
)


class ConfigAndAdminTests(unittest.TestCase):
    def test_missing_token_raises(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ConfigError):
                load_settings(env_file=Path("/nonexistent/.env"), require_token=True)

    def test_invalid_token_raises(self) -> None:
        with mock.patch.dict(os.environ, {"BOT_TOKEN": "not-a-valid-token"}, clear=True):
            with self.assertRaises(ConfigError):
                load_settings(env_file=Path("/nonexistent/.env"), require_token=True)

    def test_strict_admin_lock_requires_id_and_username(self) -> None:
        with mock.patch.dict(
            os.environ,
            {
                "BOT_TOKEN": ' "123456789:ABCDEFGHIJKLMNOPQRSTUVWXYZ_12345" ',
                "ADMIN_IDS": "7666927782",
                "ADMIN_USERNAMES": "@sahilmairvi",
            },
            clear=True,
        ):
            settings = load_settings(env_file=Path("/nonexistent/.env"), require_token=True)
            self.assertEqual(settings.bot_token, "123456789:ABCDEFGHIJKLMNOPQRSTUVWXYZ_12345")
            self.assertTrue(settings.is_admin(7666927782, "sahilmairvi"))
            self.assertTrue(settings.is_admin(7666927782, "SahilMairvi"))
            self.assertFalse(settings.is_admin(9999999999, "sahilmairvi"))
            self.assertFalse(settings.is_admin(7666927782, "impostor"))
            self.assertFalse(settings.is_admin(7666927782, None))
            self.assertFalse(settings.is_admin(None, "sahilmairvi"))

    def test_size_limit_clamped_without_local_api(self) -> None:
        with mock.patch.dict(
            os.environ,
            {"MAX_FILE_SIZE_MB": "500"},
            clear=True,
        ):
            settings = load_settings(env_file=Path("/nonexistent/.env"), require_token=False)
            self.assertEqual(settings.max_file_size_mb, 49)


class ValidatorTests(unittest.TestCase):
    def test_youtube_urls(self) -> None:
        parsed = validate_media_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=PL123")
        self.assertEqual(parsed.platform, Platform.YOUTUBE)
        self.assertEqual(parsed.media_id, "dQw4w9WgXcQ")
        self.assertEqual(parsed.normalized_url, "https://www.youtube.com/watch?v=dQw4w9WgXcQ")

        short = validate_media_url("https://youtube.com/shorts/abcdefghijk?feature=share")
        self.assertEqual(short.platform, Platform.YOUTUBE)
        self.assertTrue(short.is_short)
        self.assertEqual(short.normalized_url, "https://www.youtube.com/shorts/abcdefghijk")

        youtu_be = validate_media_url("https://youtu.be/dQw4w9WgXcQ")
        self.assertEqual(youtu_be.media_id, "dQw4w9WgXcQ")

    def test_tiktok_urls(self) -> None:
        full = validate_media_url("https://www.tiktok.com/@creator.name/video/7123456789012345678?is_from_webapp=1")
        self.assertEqual(full.platform, Platform.TIKTOK)
        self.assertEqual(full.media_id, "7123456789012345678")
        self.assertFalse(full.requires_redirect_resolution)

        short = validate_media_url("https://vm.tiktok.com/ZM8abcdef/")
        self.assertEqual(short.platform, Platform.TIKTOK)
        self.assertTrue(short.requires_redirect_resolution)

    def test_blocks_unsafe_and_unsupported_urls(self) -> None:
        bad_urls = [
            "http://127.0.0.1/watch?v=dQw4w9WgXcQ",
            "http://169.254.169.254/latest/meta-data/",
            "http://localhost:8080/video",
            "https://evil-youtube.com/watch?v=dQw4w9WgXcQ",
            "https://youtube.com.attacker.tld/watch?v=dQw4w9WgXcQ",
            "https://user:pass@www.youtube.com/watch?v=dQw4w9WgXcQ",
            "https://www.youtube.com:8443/watch?v=dQw4w9WgXcQ",
            "javascript:alert(1)",
            "file:///etc/passwd",
            "https://www.youtube.com/playlist?list=PL12345",
            "https://www.tiktok.com/@creator",
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ\n--exec",
        ]
        for url in bad_urls:
            with self.subTest(url=url):
                with self.assertRaises(URLValidationError):
                    validate_media_url(url)

    def test_ip_and_thumbnail_checks(self) -> None:
        self.assertFalse(is_public_ip("127.0.0.1"))
        self.assertFalse(is_public_ip("10.0.0.5"))
        self.assertFalse(is_public_ip("169.254.169.254"))
        self.assertFalse(is_public_ip("192.168.1.1"))
        self.assertFalse(is_public_ip("::1"))
        self.assertFalse(is_public_ip("::ffff:127.0.0.1"))
        self.assertTrue(is_public_ip("8.8.8.8"))

        self.assertTrue(is_safe_thumbnail_url("https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg"))
        self.assertFalse(is_safe_thumbnail_url("http://127.0.0.1/thumb.jpg"))
        self.assertFalse(is_safe_thumbnail_url("https://example.com/thumb.jpg"))

    def test_extract_first_url(self) -> None:
        self.assertEqual(
            extract_first_url("Check this out: https://youtu.be/dQw4w9WgXcQ!"),
            "https://youtu.be/dQw4w9WgXcQ",
        )
        self.assertIsNone(extract_first_url("hello world"))


class FormatterCleanupAndLoggingTests(unittest.TestCase):
    def test_welcome_message_and_escaping(self) -> None:
        self.assertIn("SAHIL OFFICIAL DOWNLOADER", WELCOME_MESSAGE)
        self.assertEqual(escape_html("<script>alert(1)</script>"), "&lt;script&gt;alert(1)&lt;/script&gt;")
        self.assertEqual(format_duration(65), "1:05")
        self.assertEqual(format_duration(3661), "1:01:01")
        self.assertEqual(format_bytes(1024 * 1024), "1.0 MB")
        self.assertIn("50%", format_progress_bar(50))
        self.assertEqual(sanitize_upload_filename("../../etc/passwd: bad*", "mp4"), "etcpasswd bad.mp4")

    def test_token_redaction(self) -> None:
        secret = "987654321:SecretTokenValue_ABC123456789"
        filt = TokenRedactionFilter(secret_token=secret)
        record = logging.LogRecord(
            name="test",
            level=logging.ERROR,
            pathname=__file__,
            lineno=1,
            msg="Failed calling https://api.telegram.org/bot%s/getUpdates",
            args=(secret,),
            exc_info=None,
        )
        filt.filter(record)
        self.assertNotIn(secret, record.getMessage())
        self.assertIn("[REDACTED_TOKEN]", record.getMessage())

    def test_cleanup_and_confinement(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "downloads"
            outside = Path(tmp) / "outside.txt"
            outside.write_text("keep", encoding="utf-8")

            with self.assertRaises(ValueError):
                ensure_within_directory(root, outside)

            job_dir = create_job_directory(root)
            (job_dir / "sample.mp4").write_bytes(b"data")
            self.assertTrue(job_dir.is_dir())

            # Refuses deleting outside path
            cleanup_job_directory(root, outside)
            self.assertTrue(outside.exists())

            # Deletes valid job dir
            cleanup_job_directory(root, job_dir)
            self.assertFalse(job_dir.exists())

            # Prunes stale directory
            stale = create_job_directory(root)
            old_ts = stale.stat().st_mtime - 7200
            os.utime(stale, (old_ts, old_ts))
            removed = cleanup_stale_directories(root, max_age_seconds=1800)
            self.assertEqual(removed, 1)
            self.assertFalse(stale.exists())


class RateLimiterAndQueueTests(unittest.IsolatedAsyncioTestCase):
    def test_rate_limiter(self) -> None:
        rl = RateLimiter(cooldown_seconds=10)
        self.assertEqual(rl.check(42, now=100.0), 0.0)
        self.assertEqual(rl.check(42, now=104.0), 6.0)
        self.assertEqual(rl.check(42, now=110.0), 0.0)
        rl.reset(42)
        self.assertEqual(rl.check(42, now=111.0), 0.0)

    def test_pending_store_owner_and_ttl(self) -> None:
        store = PendingRequestStore(ttl_seconds=60)
        token = store.put(user_id=10, payload={"ok": True}, now=1000.0)
        self.assertEqual(store.get(token, user_id=20, now=1010.0), (None, "forbidden"))
        self.assertEqual(store.get(token, user_id=10, now=1010.0), ({"ok": True}, "ok"))
        self.assertEqual(store.get(token, user_id=10, now=1070.0), (None, "expired"))

    async def test_queue_concurrency_and_cancel(self) -> None:
        qm = DownloadQueueManager(max_concurrent=1, max_queue_size=5)
        job1, err1 = qm.register_job(1)
        self.assertIsNotNone(job1)
        self.assertIsNone(err1)
        assert job1 is not None

        # Duplicate job blocked for same user
        dup, dup_err = qm.register_job(1)
        self.assertIsNone(dup)
        self.assertIsNotNone(dup_err)

        self.assertTrue(await qm.acquire_slot(job1))
        self.assertEqual(qm.active_count, 1)

        # User 2 cancels while queued
        async def _worker2() -> bool:
            job2, _ = qm.register_job(2)
            assert job2 is not None
            try:
                return await qm.acquire_slot(job2)
            except asyncio.CancelledError:
                return False
            finally:
                qm.unregister_job(2, job2)

        t2 = asyncio.create_task(_worker2())
        await asyncio.sleep(0.02)
        self.assertEqual(qm.queued_count, 1)
        self.assertTrue(qm.cancel_user_job(2))
        self.assertFalse(await t2)

        qm.unregister_job(1, job1)
        self.assertEqual(qm.active_count, 0)


class DatabaseTests(unittest.IsolatedAsyncioTestCase):
    async def test_database_crud_and_stats(self) -> None:
        db = Database(":memory:")
        await db.connect()
        try:
            await db.upsert_user(user_id=7666927782, username="sahilmairvi", first_name="Sahil", last_name=None)
            await db.upsert_user(user_id=101, username="alice", first_name="Alice", last_name="Test")

            await db.record_download(
                user_id=101,
                platform="tiktok",
                media_type="video",
                quality="No Watermark",
                title="Sample Clip",
                media_id="123456",
                file_size_bytes=2_000_000,
                duration_seconds=15,
                status="completed",
            )
            await db.record_download(
                user_id=101,
                platform="youtube",
                media_type="audio",
                quality="MP3 192k",
                title="Sample Track",
                media_id="abcdefghijk",
                file_size_bytes=3_500_000,
                duration_seconds=180,
                status="completed",
            )

            u_stats = await db.get_user_stats(101)
            self.assertEqual(u_stats["total_downloads"], 2)
            self.assertEqual(u_stats["tiktok_downloads"], 1)
            self.assertEqual(u_stats["youtube_downloads"], 1)
            self.assertEqual(u_stats["audio_downloads"], 1)

            g_stats = await db.get_global_stats()
            self.assertEqual(g_stats["total_users"], 2)
            self.assertEqual(g_stats["total_downloads"], 2)
            self.assertEqual(g_stats["banned_users"], 0)

            self.assertTrue(await db.set_user_banned(101, True, "Test ban"))
            banned, reason = await db.is_user_banned(101)
            self.assertTrue(banned)
            self.assertEqual(reason, "Test ban")
            self.assertEqual(await db.get_broadcast_recipient_ids(), [7666927782])

            self.assertTrue(await db.set_user_banned(101, False))
            self.assertFalse(await db.get_maintenance_mode())
            await db.set_maintenance_mode(True)
            self.assertTrue(await db.get_maintenance_mode())
        finally:
            await db.close()


if __name__ == "__main__":
    unittest.main()
