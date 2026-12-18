"""User-facing inline keyboard layouts for SAHIL OFFICIAL DOWNLOADER."""

from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from services.downloader import DownloadOption


def main_menu_keyboard() -> InlineKeyboardMarkup:
    """Build the primary welcome menu inline keyboard."""
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="🎵 TikTok Downloader", callback_data="menu:tiktok"),
        InlineKeyboardButton(text="▶️ YouTube Downloader", callback_data="menu:youtube"),
    )
    builder.row(
        InlineKeyboardButton(text="📊 My Statistics", callback_data="menu:stats"),
        InlineKeyboardButton(text="ℹ️ Help & Support", callback_data="menu:help"),
    )
    builder.row(
        InlineKeyboardButton(text="👨‍💻 Developer", callback_data="menu:developer"),
    )
    return builder.as_markup()


def back_to_menu_keyboard() -> InlineKeyboardMarkup:
    """Single button returning the user to the main menu."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Back to Menu", callback_data="menu:home")]
        ]
    )


def quality_options_keyboard(token: str, options: tuple[DownloadOption, ...]) -> InlineKeyboardMarkup:
    """Render verified quality/audio selection buttons bound to a pending token."""
    builder = InlineKeyboardBuilder()
    for option in options:
        builder.row(
            InlineKeyboardButton(
                text=option.label,
                callback_data=f"dl:{token}:{option.key}",
            )
        )
    builder.row(
        InlineKeyboardButton(text="✖️ Cancel", callback_data=f"dl_cancel:{token}"),
    )
    return builder.as_markup()
