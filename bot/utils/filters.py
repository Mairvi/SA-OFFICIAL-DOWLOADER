"""Custom aiogram 3.x filters for strict administrator access control."""

from __future__ import annotations

from typing import Union

from aiogram.filters import BaseFilter
from aiogram.types import CallbackQuery, Message

from config import Settings


class IsAdminFilter(BaseFilter):
    """Allow updates exclusively from the authorized admin Telegram ID and username."""

    async def __call__(self, event: Union[Message, CallbackQuery], settings: Settings) -> bool:
        user = event.from_user
        if user is None:
            return False
        return settings.is_admin(user.id, user.username)
