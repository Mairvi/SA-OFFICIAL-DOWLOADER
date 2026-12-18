"""Global error handler ensuring unhandled exceptions never leave users hanging."""

from __future__ import annotations

import logging

from aiogram import Router
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import ErrorEvent

logger = logging.getLogger(__name__)
router = Router(name="errors")


@router.errors()
async def global_error_handler(event: ErrorEvent) -> bool:
    """Log unexpected handler errors safely and notify the user when possible."""
    exc = event.exception

    if isinstance(exc, TelegramBadRequest) and "message is not modified" in str(exc).lower():
        return True
    if isinstance(exc, TelegramForbiddenError):
        logger.info("User blocked the bot or chat is inaccessible: %s", exc)
        return True
    if isinstance(exc, TelegramRetryAfter):
        logger.warning("Telegram flood limit hit; retry after %ss", exc.retry_after)
        return True

    logger.exception("Unhandled error while processing update", exc_info=exc)

    update = event.update
    try:
        if update.callback_query is not None:
            await update.callback_query.answer(
                "Something went wrong. Please try again.", show_alert=True
            )
        elif update.message is not None:
            await update.message.answer(
                "⚠️ An unexpected error occurred. Please try again in a moment."
            )
    except Exception:
        logger.debug("Could not send fallback error notification to user.")
    return True
