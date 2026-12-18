"""Admin-only inline keyboards."""

from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def admin_panel_keyboard(*, maintenance_mode: bool) -> InlineKeyboardMarkup:
    """Build the main administrator control panel inline keyboard."""
    maint_label = "🟢 Maintenance: ON (Turn Off)" if maintenance_mode else "🟠 Maintenance: OFF (Turn On)"
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="📊 Statistics", callback_data="adm:stats"),
        InlineKeyboardButton(text="📥 Recent Downloads", callback_data="adm:recent"),
    )
    builder.row(
        InlineKeyboardButton(text="📢 Broadcast Message", callback_data="adm:broadcast"),
    )
    builder.row(
        InlineKeyboardButton(text="🚫 Ban User", callback_data="adm:ban"),
        InlineKeyboardButton(text="✅ Unban User", callback_data="adm:unban"),
    )
    builder.row(
        InlineKeyboardButton(text="📋 Banned List", callback_data="adm:banned_list"),
    )
    builder.row(
        InlineKeyboardButton(text=maint_label, callback_data="adm:toggle_maintenance"),
    )
    builder.row(
        InlineKeyboardButton(text="✖️ Close Panel", callback_data="adm:close"),
    )
    return builder.as_markup()


def admin_back_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Back to Admin Panel", callback_data="adm:home")]
        ]
    )


def admin_broadcast_confirm_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Send Broadcast", callback_data="adm:broadcast_confirm"),
                InlineKeyboardButton(text="✖️ Cancel", callback_data="adm:broadcast_cancel"),
            ]
        ]
    )
