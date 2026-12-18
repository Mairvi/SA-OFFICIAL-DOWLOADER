"""Global middleware for user registration, ban enforcement, and maintenance mode."""

from __future__ import annotations

import logging
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from config import Settings
from database import Database
from utils.formatters import escape_html

logger = logging.getLogger(__name__)


class UserGuardMiddleware(BaseMiddleware):
    """Sync active users to SQLite and enforce ban & maintenance rules with clear replies."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = getattr(event, "from_user", None)
        if user is None or user.is_bot:
            return await handler(event, data)

        settings: Settings = data["settings"]
        db: Database = data["db"]
        is_admin = settings.is_admin(user.id, user.username)
        data["is_admin"] = is_admin

        try:
            record = await db.upsert_user(
                user_id=user.id,
                username=user.username,
                first_name=user.first_name,
                last_name=user.last_name,
            )
            maintenance = await db.get_maintenance_mode()
        except Exception:
            logger.exception("Database middleware error for user %s", user.id)
            if isinstance(event, CallbackQuery):
                await event.answer("Temporary database error. Please try again.", show_alert=True)
            elif isinstance(event, Message):
                await event.answer("⚠️ Temporary service issue. Please try again in a moment.")
            return None

        if not is_admin and bool(record.get("is_banned")):
            reason = record.get("ban_reason")
            reason_line = f"\nReason: {escape_html(reason)}" if reason else ""
            notice = (
                "🚫 <b>Access Restricted</b>\n"
                f"Your account is currently banned from using this bot.{reason_line}\n"
                f"Contact {escape_html(settings.support_handle)} if you believe this is a mistake."
            )
            if isinstance(event, CallbackQuery):
                await event.answer("Your account is banned from using this bot.", show_alert=True)
            elif isinstance(event, Message):
                await event.answer(notice)
            return None

        if not is_admin and maintenance:
            notice = (
                "🛠 <b>Maintenance Mode</b>\n"
                f"{escape_html(settings.bot_name)} is temporarily undergoing maintenance.\n"
                "Please check back shortly."
            )
            if isinstance(event, CallbackQuery):
                await event.answer("Bot is currently in maintenance mode. Please try again later.", show_alert=True)
            elif isinstance(event, Message):
                await event.answer(notice)
            return None

        return await handler(event, data)
