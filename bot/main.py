"""Entry point for SAHIL OFFICIAL DOWNLOADER Telegram bot (aiogram 3.x)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramConflictError, TelegramUnauthorizedError
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand

from config import ConfigError, Settings, load_settings
from database import Database
from handlers import admin, download, errors, start
from handlers.middlewares import UserGuardMiddleware
from services.downloader import MediaDownloader
from services.queue_manager import DownloadQueueManager, PendingRequestStore
from services.rate_limiter import RateLimiter
from utils.cleanup import cleanup_stale_directories
from utils.logging_setup import configure_logging

logger = logging.getLogger(__name__)


async def _periodic_cleanup(settings: Settings, interval_seconds: int = 900) -> None:
    """Periodically delete orphaned temporary download folders."""
    while True:
        await asyncio.sleep(interval_seconds)
        removed = cleanup_stale_directories(
            settings.download_dir,
            max_age_seconds=settings.stale_temp_age_seconds,
        )
        if removed:
            logger.info("Removed %d stale temporary download folder(s).", removed)


def _create_bot(settings: Settings) -> Bot:
    default_props = DefaultBotProperties(parse_mode=ParseMode.HTML)
    if settings.local_bot_api_url:
        session = AiohttpSession(api=TelegramAPIServer.from_base(settings.local_bot_api_url))
        logger.info("Using Local Telegram Bot API server at %s", settings.local_bot_api_url)
        return Bot(token=settings.bot_token, session=session, default=default_props)
    return Bot(token=settings.bot_token, default=default_props)


async def run_bot(settings: Settings) -> None:
    """Initialize dependencies, clear stale webhooks, and start polling."""
    settings.download_dir.mkdir(parents=True, exist_ok=True)
    removed_on_boot = cleanup_stale_directories(
        settings.download_dir,
        max_age_seconds=settings.stale_temp_age_seconds,
    )
    if removed_on_boot:
        logger.info("Cleaned %d stale temporary folder(s) on startup.", removed_on_boot)

    db = Database(settings.database_path)
    await db.connect()

    downloader = MediaDownloader(settings)
    if downloader.ffmpeg_available:
        logger.info("FFmpeg detected at %s", downloader.ffmpeg_path)
    else:
        logger.warning("FFmpeg not found on PATH. High-resolution video merging and MP3 extraction will be unavailable.")

    queue_manager = DownloadQueueManager(
        max_concurrent=settings.max_concurrent_downloads,
        max_queue_size=settings.max_queue_size,
    )
    pending_store = PendingRequestStore(ttl_seconds=settings.pending_url_ttl_seconds)
    rate_limiter = RateLimiter(cooldown_seconds=settings.rate_limit_seconds)

    bot = _create_bot(settings)
    dp = Dispatcher(storage=MemoryStorage())

    # Inject shared services into every handler and middleware.
    dp["settings"] = settings
    dp["db"] = db
    dp["downloader"] = downloader
    dp["queue_manager"] = queue_manager
    dp["pending_store"] = pending_store
    dp["rate_limiter"] = rate_limiter

    # Register global guard middleware on both messages and callback queries.
    guard = UserGuardMiddleware()
    dp.message.middleware(guard)
    dp.callback_query.middleware(guard)

    # Register routers in explicit priority order:
    # errors -> start (/start, /help, /stats, /cancel) -> admin -> unauthorized admin rejection -> download + fallback
    dp.include_router(errors.router)
    dp.include_router(start.router)
    dp.include_router(admin.router)
    dp.include_router(admin.unauthorized_router)
    dp.include_router(download.router)

    sweeper_task = asyncio.create_task(_periodic_cleanup(settings))

    try:
        # Clear any previously attached webhook so polling receives all updates immediately.
        await bot.delete_webhook(drop_pending_updates=True)

        me = await bot.get_me()
        logger.info("Connected to Telegram as @%s (id=%s)", me.username, me.id)
        logger.info(
            "Admin access locked to IDs=%s, usernames=%s",
            sorted(settings.admin_ids),
            sorted(settings.admin_usernames) if settings.admin_usernames else ["<any>"],
        )

        await bot.set_my_commands(
            [
                BotCommand(command="start", description="Open main menu"),
                BotCommand(command="help", description="How to use & limits"),
                BotCommand(command="stats", description="View your download stats"),
                BotCommand(command="cancel", description="Cancel current download"),
            ]
        )

        allowed_updates = dp.resolve_used_update_types()
        logger.info("Starting polling with allowed_updates=%s", allowed_updates)
        await dp.start_polling(bot, allowed_updates=allowed_updates, handle_signals=True)
    except TelegramUnauthorizedError:
        logger.error(
            "Telegram rejected BOT_TOKEN (401 Unauthorized). "
            "Verify your token or generate a new one via @BotFather."
        )
        raise SystemExit(1)
    except TelegramConflictError:
        logger.error(
            "Another bot instance is already polling with this BOT_TOKEN (409 Conflict). "
            "Stop the other process before starting this one."
        )
        raise SystemExit(1)
    finally:
        logger.info("Shutting down bot…")
        queue_manager.cancel_all()
        sweeper_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await sweeper_task
        await bot.session.close()
        await db.close()
        cleanup_stale_directories(settings.download_dir, max_age_seconds=0)
        logger.info("Shutdown complete.")


def main() -> None:
    try:
        settings = load_settings(require_token=True)
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        raise SystemExit(2)

    configure_logging(level=settings.log_level, secret_token=settings.bot_token)
    try:
        asyncio.run(run_bot(settings))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
