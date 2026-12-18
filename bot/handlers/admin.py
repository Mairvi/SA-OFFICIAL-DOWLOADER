"""Admin-only panel, statistics, broadcast, user ban/unban, and maintenance controls.

Strictly restricted to the configured Telegram numeric ID and username via IsAdminFilter.
"""

from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from config import Settings
from database import Database
from keyboards.admin import (
    admin_back_keyboard,
    admin_broadcast_confirm_keyboard,
    admin_panel_keyboard,
)
from services.queue_manager import DownloadQueueManager
from utils.filters import IsAdminFilter
from utils.formatters import escape_html, format_admin_stats, format_bytes, truncate_text

logger = logging.getLogger(__name__)

# Router for authorized administrator only (ID + username verified on every update).
router = Router(name="admin")
router.message.filter(IsAdminFilter())
router.callback_query.filter(IsAdminFilter())

# Separate router that politely rejects unauthorized callers trying admin commands.
unauthorized_router = Router(name="admin_unauthorized")


class AdminStates(StatesGroup):
    waiting_broadcast = State()
    confirm_broadcast = State()
    waiting_ban = State()
    waiting_unban = State()


def _parse_user_id(raw: str) -> int | None:
    cleaned = raw.strip()
    if cleaned.isdigit() and 1 <= int(cleaned) <= 10**15:
        return int(cleaned)
    return None


async def _edit_admin_message(callback: CallbackQuery, text: str, reply_markup: object) -> None:
    msg = callback.message
    if not isinstance(msg, Message):
        return
    try:
        await msg.edit_text(text, reply_markup=reply_markup)  # type: ignore[arg-type]
    except TelegramBadRequest as exc:
        if "message is not modified" not in str(exc).lower():
            await msg.answer(text, reply_markup=reply_markup)  # type: ignore[arg-type]


async def _panel_text(db: Database, settings: Settings) -> str:
    maintenance = await db.get_maintenance_mode()
    stats = await db.get_global_stats()
    mode = "ON" if maintenance else "OFF"
    return (
        f"<b>🛡 Admin Panel — {escape_html(settings.bot_name)}</b>\n\n"
        f"• Users: <b>{int(stats.get('total_users', 0))}</b> "
        f"(Active 7d: <b>{int(stats.get('active_users_7d', 0))}</b>)\n"
        f"• Downloads: <b>{int(stats.get('total_downloads', 0))}</b> "
        f"(TikTok: <b>{int(stats.get('tiktok_downloads', 0))}</b> · "
        f"YouTube: <b>{int(stats.get('youtube_downloads', 0))}</b>)\n"
        f"• Maintenance: <b>{mode}</b>\n\n"
        "<b>Quick commands:</b>\n"
        "• <code>/adminstats</code>\n"
        "• <code>/broadcast &lt;message&gt;</code>\n"
        "• <code>/ban &lt;user_id&gt; [reason]</code>\n"
        "• <code>/unban &lt;user_id&gt;</code>\n"
        "• <code>/maintenance [on|off]</code>"
    )


async def _run_broadcast(bot: Bot, db: Database, text: str) -> tuple[int, int, int]:
    """Send plain-text announcement sequentially with flood-limit backoff."""
    recipients = await db.get_broadcast_recipient_ids()
    sent = 0
    blocked = 0
    failed = 0
    for uid in recipients:
        try:
            await bot.send_message(chat_id=uid, text=text, parse_mode=None)
            sent += 1
        except TelegramRetryAfter as exc:
            await asyncio.sleep(min(float(exc.retry_after) + 0.5, 30.0))
            try:
                await bot.send_message(chat_id=uid, text=text, parse_mode=None)
                sent += 1
            except Exception:
                failed += 1
        except TelegramForbiddenError:
            blocked += 1
        except Exception:
            failed += 1
        await asyncio.sleep(0.05)
    return sent, blocked, failed


@router.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext, db: Database, settings: Settings) -> None:
    await state.clear()
    maintenance = await db.get_maintenance_mode()
    await message.answer(
        await _panel_text(db, settings),
        reply_markup=admin_panel_keyboard(maintenance_mode=maintenance),
    )


@router.message(Command("adminstats"))
async def cmd_admin_stats(
    message: Message,
    db: Database,
    queue_manager: DownloadQueueManager,
) -> None:
    stats = await db.get_global_stats()
    maintenance = await db.get_maintenance_mode()
    await message.answer(
        format_admin_stats(
            stats,
            maintenance_mode=maintenance,
            active_jobs=queue_manager.active_count,
            queued_jobs=queue_manager.queued_count,
        ),
        reply_markup=admin_back_keyboard(),
    )


@router.message(Command("ban"))
async def cmd_ban(message: Message, db: Database, settings: Settings) -> None:
    parts = (message.text or "").split(maxsplit=2)
    if len(parts) < 2:
        await message.answer("Usage: <code>/ban &lt;user_id&gt; [reason]</code>")
        return
    target_id = _parse_user_id(parts[1])
    if target_id is None:
        await message.answer("⚠️ Provide a valid numeric Telegram user ID.")
        return
    if target_id in settings.admin_ids:
        await message.answer("⚠️ Cannot ban a configured administrator account.")
        return
    reason = parts[2].strip() if len(parts) > 2 else None
    updated = await db.set_user_banned(target_id, True, reason)
    if not updated:
        await message.answer(f"⚠️ User <code>{target_id}</code> has not started the bot yet.")
        return
    await message.answer(f"🚫 User <code>{target_id}</code> has been banned.")


@router.message(Command("unban"))
async def cmd_unban(message: Message, db: Database) -> None:
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2:
        await message.answer("Usage: <code>/unban &lt;user_id&gt;</code>")
        return
    target_id = _parse_user_id(parts[1])
    if target_id is None:
        await message.answer("⚠️ Provide a valid numeric Telegram user ID.")
        return
    updated = await db.set_user_banned(target_id, False)
    if not updated:
        await message.answer(f"⚠️ User <code>{target_id}</code> was not found in the database.")
        return
    await message.answer(f"✅ User <code>{target_id}</code> has been unbanned.")


@router.message(Command("maintenance"))
async def cmd_maintenance(message: Message, db: Database) -> None:
    parts = (message.text or "").split(maxsplit=1)
    current = await db.get_maintenance_mode()
    if len(parts) == 1:
        new_value = not current
    else:
        arg = parts[1].strip().lower()
        if arg in {"on", "1", "true", "enable"}:
            new_value = True
        elif arg in {"off", "0", "false", "disable"}:
            new_value = False
        else:
            await message.answer("Usage: <code>/maintenance [on|off]</code>")
            return
    await db.set_maintenance_mode(new_value)
    label = "ENABLED — regular users are paused." if new_value else "DISABLED — bot is open to all users."
    await message.answer(f"🛠 Maintenance mode is now <b>{label}</b>")


@router.message(Command("broadcast"))
async def cmd_broadcast(message: Message, state: FSMContext) -> None:
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip():
        await state.set_state(AdminStates.waiting_broadcast)
        await message.answer(
            "📢 Send the broadcast message text now (plain text, max 3500 chars), or send /cancel."
        )
        return
    body = parts[1].strip()[:3500]
    await state.set_state(AdminStates.confirm_broadcast)
    await state.update_data(broadcast_text=body)
    await message.answer(
        f"<b>📢 Confirm Broadcast</b>\n\n<pre>{escape_html(body)}</pre>",
        reply_markup=admin_broadcast_confirm_keyboard(),
    )


@router.message(AdminStates.waiting_broadcast, F.text)
async def fsm_broadcast_text(message: Message, state: FSMContext) -> None:
    body = (message.text or "").strip()[:3500]
    if not body:
        await message.answer("⚠️ Broadcast text cannot be empty. Send text or /cancel.")
        return
    await state.set_state(AdminStates.confirm_broadcast)
    await state.update_data(broadcast_text=body)
    await message.answer(
        f"<b>📢 Confirm Broadcast</b>\n\n<pre>{escape_html(body)}</pre>",
        reply_markup=admin_broadcast_confirm_keyboard(),
    )


@router.message(AdminStates.waiting_ban, F.text)
async def fsm_ban_input(message: Message, state: FSMContext, db: Database, settings: Settings) -> None:
    parts = (message.text or "").strip().split(maxsplit=1)
    target_id = _parse_user_id(parts[0]) if parts else None
    if target_id is None:
        await message.answer("⚠️ Send a numeric user ID (optionally followed by a reason), or /cancel.")
        return
    if target_id in settings.admin_ids:
        await message.answer("⚠️ Cannot ban a configured administrator account.")
        return
    reason = parts[1].strip() if len(parts) > 1 else None
    updated = await db.set_user_banned(target_id, True, reason)
    await state.clear()
    if not updated:
        await message.answer(f"⚠️ User <code>{target_id}</code> not found.", reply_markup=admin_back_keyboard())
        return
    await message.answer(f"🚫 User <code>{target_id}</code> has been banned.", reply_markup=admin_back_keyboard())


@router.message(AdminStates.waiting_unban, F.text)
async def fsm_unban_input(message: Message, state: FSMContext, db: Database) -> None:
    target_id = _parse_user_id((message.text or "").strip())
    if target_id is None:
        await message.answer("⚠️ Send a numeric user ID, or /cancel.")
        return
    updated = await db.set_user_banned(target_id, False)
    await state.clear()
    if not updated:
        await message.answer(f"⚠️ User <code>{target_id}</code> not found.", reply_markup=admin_back_keyboard())
        return
    await message.answer(f"✅ User <code>{target_id}</code> has been unbanned.", reply_markup=admin_back_keyboard())


@router.callback_query(F.data == "adm:home")
async def cb_admin_home(callback: CallbackQuery, state: FSMContext, db: Database, settings: Settings) -> None:
    await state.clear()
    maintenance = await db.get_maintenance_mode()
    await _edit_admin_message(
        callback,
        await _panel_text(db, settings),
        admin_panel_keyboard(maintenance_mode=maintenance),
    )
    await callback.answer()


@router.callback_query(F.data == "adm:stats")
async def cb_admin_stats(callback: CallbackQuery, db: Database, queue_manager: DownloadQueueManager) -> None:
    stats = await db.get_global_stats()
    maintenance = await db.get_maintenance_mode()
    await _edit_admin_message(
        callback,
        format_admin_stats(
            stats,
            maintenance_mode=maintenance,
            active_jobs=queue_manager.active_count,
            queued_jobs=queue_manager.queued_count,
        ),
        admin_back_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data == "adm:recent")
async def cb_admin_recent(callback: CallbackQuery, db: Database) -> None:
    rows = await db.get_recent_downloads(limit=10)
    if not rows:
        text = "<b>📥 Recent Downloads</b>\n\nNo downloads have been recorded yet."
    else:
        lines = ["<b>📥 Recent Downloads (Last 10)</b>\n"]
        for row in rows:
            who = f"@{escape_html(row['username'])}" if row.get("username") else f"<code>{row['user_id']}</code>"
            title = escape_html(truncate_text(str(row.get("title") or "Untitled"), 38))
            platform = str(row.get("platform") or "").upper()
            quality = escape_html(str(row.get("quality") or ""))
            status = escape_html(str(row.get("status") or ""))
            size = format_bytes(row.get("file_size_bytes"))
            lines.append(f"• [{status}] <b>{platform}</b> {quality} ({size}) — {title} ({who})")
        text = "\n".join(lines)
    await _edit_admin_message(callback, text, admin_back_keyboard())
    await callback.answer()


@router.callback_query(F.data == "adm:banned_list")
async def cb_admin_banned_list(callback: CallbackQuery, db: Database) -> None:
    rows = await db.list_banned_users(limit=25)
    if not rows:
        text = "<b>📋 Banned Users</b>\n\nNo users are currently banned."
    else:
        lines = ["<b>📋 Banned Users</b>\n"]
        for row in rows:
            who = f"@{escape_html(row['username'])}" if row.get("username") else escape_html(row.get("first_name"), "User")
            reason = f" — {escape_html(row['ban_reason'])}" if row.get("ban_reason") else ""
            lines.append(f"• <code>{row['user_id']}</code> ({who}){reason}")
        text = "\n".join(lines)
    await _edit_admin_message(callback, text, admin_back_keyboard())
    await callback.answer()


@router.callback_query(F.data == "adm:broadcast")
async def cb_admin_broadcast(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.waiting_broadcast)
    await _edit_admin_message(
        callback,
        "📢 <b>Broadcast Message</b>\n\nReply with the message you want to send to all active users (max 3500 chars), or send /cancel.",
        admin_back_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data == "adm:broadcast_confirm")
async def cb_admin_broadcast_confirm(callback: CallbackQuery, state: FSMContext, bot: Bot, db: Database) -> None:
    data = await state.get_data()
    body = str(data.get("broadcast_text") or "").strip()
    await state.clear()
    if not body:
        await callback.answer("Broadcast draft expired.", show_alert=True)
        return
    await callback.answer("Sending broadcast…")
    await _edit_admin_message(callback, "📢 Sending broadcast to active users…", None)
    sent, blocked, failed = await _run_broadcast(bot, db, body)
    await _edit_admin_message(
        callback,
        f"<b>📢 Broadcast Complete</b>\n\n• Delivered: <b>{sent}</b>\n• Blocked Bot: <b>{blocked}</b>\n• Failed: <b>{failed}</b>",
        admin_back_keyboard(),
    )


@router.callback_query(F.data == "adm:broadcast_cancel")
async def cb_admin_broadcast_cancel(callback: CallbackQuery, state: FSMContext, db: Database, settings: Settings) -> None:
    await state.clear()
    maintenance = await db.get_maintenance_mode()
    await _edit_admin_message(
        callback,
        await _panel_text(db, settings),
        admin_panel_keyboard(maintenance_mode=maintenance),
    )
    await callback.answer("Broadcast cancelled")


@router.callback_query(F.data == "adm:ban")
async def cb_admin_ban(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.waiting_ban)
    await _edit_admin_message(
        callback,
        "🚫 <b>Ban User</b>\n\nSend the user's numeric Telegram ID (optionally followed by a reason), e.g.:\n<code>123456789 Spamming requests</code>\n\nOr send /cancel.",
        admin_back_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data == "adm:unban")
async def cb_admin_unban(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.waiting_unban)
    await _edit_admin_message(
        callback,
        "✅ <b>Unban User</b>\n\nSend the user's numeric Telegram ID, or send /cancel.",
        admin_back_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data == "adm:toggle_maintenance")
async def cb_admin_toggle_maintenance(callback: CallbackQuery, db: Database, settings: Settings) -> None:
    current = await db.get_maintenance_mode()
    new_value = await db.set_maintenance_mode(not current)
    await _edit_admin_message(
        callback,
        await _panel_text(db, settings),
        admin_panel_keyboard(maintenance_mode=new_value),
    )
    await callback.answer(f"Maintenance {'enabled' if new_value else 'disabled'}")


@router.callback_query(F.data == "adm:close")
async def cb_admin_close(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    if isinstance(callback.message, Message):
        try:
            await callback.message.delete()
        except TelegramBadRequest:
            await _edit_admin_message(callback, "Admin panel closed.", None)
    await callback.answer()


@unauthorized_router.message(Command("admin", "adminstats", "broadcast", "ban", "unban", "maintenance"))
async def reject_unauthorized_admin_command(message: Message) -> None:
    await message.answer("⛔ Access denied. Admin commands are restricted to the authorized administrator.")


@unauthorized_router.callback_query(F.data.startswith("adm:"))
async def reject_unauthorized_admin_callback(callback: CallbackQuery) -> None:
    await callback.answer("Access denied. Administrator only.", show_alert=True)
