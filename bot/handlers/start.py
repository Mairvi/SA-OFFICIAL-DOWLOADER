"""Core user commands (/start, /help, /stats, /cancel) and main menu navigation."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from config import Settings
from database import Database
from keyboards.inline import back_to_menu_keyboard, main_menu_keyboard
from services.queue_manager import DownloadQueueManager
from utils.formatters import WELCOME_MESSAGE, escape_html, format_user_stats

router = Router(name="start")


def _help_text(settings: Settings) -> str:
    return (
        f"<b>ℹ️ Help &amp; Support — {escape_html(settings.bot_name)}</b>\n\n"
        "<b>How to download:</b>\n"
        "1. Copy a public TikTok or YouTube (including Shorts) video link.\n"
        "2. Paste and send the link directly in this chat.\n"
        "3. Pick your preferred quality (360p–1080p, MP3, or TikTok variant).\n"
        "4. Wait while the file is downloaded and delivered directly here.\n\n"
        "<b>Commands:</b>\n"
        "• /start — Open the main menu\n"
        "• /help — Show this help guide\n"
        "• /stats — View your download statistics\n"
        "• /cancel — Cancel your current download\n\n"
        "<b>Limits:</b>\n"
        f"• Maximum upload size: <b>{settings.max_file_size_mb} MB</b>\n"
        f"• Maximum video duration: <b>{settings.max_duration_seconds // 60} minutes</b>\n"
        f"• Cooldown between requests: <b>{settings.rate_limit_seconds} seconds</b>\n"
        "• Live streams, playlists, private, and DRM-protected videos are not supported.\n\n"
        f"<b>Support:</b> {escape_html(settings.support_handle)}\n"
        "<i>Use only for authorized, publicly accessible content and respect copyright and platform terms.</i>"
    )


def _developer_text(settings: Settings) -> str:
    return (
        "<b>👨‍💻 Developer Information</b>\n\n"
        f"• Bot: <b>{escape_html(settings.bot_name)}</b>\n"
        f"• Developer: {escape_html(settings.developer_handle)}\n"
        f"• Support: {escape_html(settings.support_handle)}\n\n"
        "Built with Python, aiogram 3, yt-dlp, FFmpeg, and SQLite.\n"
        "Temporary files are automatically removed immediately after delivery."
    )


async def _edit_or_send(callback: CallbackQuery, text: str, reply_markup: object) -> None:
    msg = callback.message
    if not isinstance(msg, Message):
        return
    try:
        if msg.photo or msg.video or msg.audio or msg.document:
            await msg.delete()
            await msg.answer(text, reply_markup=reply_markup)  # type: ignore[arg-type]
        else:
            await msg.edit_text(text, reply_markup=reply_markup)  # type: ignore[arg-type]
    except TelegramBadRequest as exc:
        if "message is not modified" not in str(exc).lower():
            await msg.answer(text, reply_markup=reply_markup)  # type: ignore[arg-type]


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(
        escape_html(WELCOME_MESSAGE),
        reply_markup=main_menu_keyboard(),
    )


@router.message(Command("help"))
async def cmd_help(message: Message, settings: Settings) -> None:
    await message.answer(_help_text(settings), reply_markup=back_to_menu_keyboard())


@router.message(Command("stats"))
async def cmd_stats(message: Message, db: Database, settings: Settings) -> None:
    if message.from_user is None:
        return
    stats = await db.get_user_stats(message.from_user.id)
    await message.answer(
        format_user_stats(stats, settings.bot_name),
        reply_markup=back_to_menu_keyboard(),
    )


@router.message(Command("cancel"))
async def cmd_cancel(
    message: Message,
    state: FSMContext,
    queue_manager: DownloadQueueManager,
) -> None:
    if message.from_user is None:
        return
    current_state = await state.get_state()
    if current_state is not None:
        await state.clear()

    cancelled_download = queue_manager.cancel_user_job(message.from_user.id)
    if cancelled_download:
        await message.answer("🛑 Cancellation requested. Your download will stop and temporary files will be cleaned up.")
    elif current_state is not None:
        await message.answer("✖️ Current operation cancelled.", reply_markup=main_menu_keyboard())
    else:
        await message.answer("ℹ️ You do not have an active download to cancel.")


@router.callback_query(F.data == "menu:home")
async def cb_menu_home(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await _edit_or_send(callback, escape_html(WELCOME_MESSAGE), main_menu_keyboard())
    await callback.answer()


@router.callback_query(F.data == "menu:tiktok")
async def cb_menu_tiktok(callback: CallbackQuery) -> None:
    text = (
        "<b>🎵 TikTok Downloader</b>\n\n"
        "Send any public TikTok video link in this chat:\n"
        "• <code>https://www.tiktok.com/@username/video/...</code>\n"
        "• <code>https://vm.tiktok.com/...</code>\n"
        "• <code>https://vt.tiktok.com/...</code>\n\n"
        "Once received, choose <b>No Watermark</b> or <b>With Watermark</b> (when available)."
    )
    await _edit_or_send(callback, text, back_to_menu_keyboard())
    await callback.answer()


@router.callback_query(F.data == "menu:youtube")
async def cb_menu_youtube(callback: CallbackQuery, settings: Settings) -> None:
    text = (
        "<b>▶️ YouTube Downloader</b>\n\n"
        "Send any public YouTube video or Shorts link in this chat:\n"
        "• <code>https://www.youtube.com/watch?v=...</code>\n"
        "• <code>https://youtu.be/...</code>\n"
        "• <code>https://www.youtube.com/shorts/...</code>\n\n"
        "Available options include <b>360p, 480p, 720p, 1080p</b> (when available) "
        f"and <b>MP3 Audio</b> up to <b>{settings.max_file_size_mb} MB</b>."
    )
    await _edit_or_send(callback, text, back_to_menu_keyboard())
    await callback.answer()


@router.callback_query(F.data == "menu:stats")
async def cb_menu_stats(callback: CallbackQuery, db: Database, settings: Settings) -> None:
    stats = await db.get_user_stats(callback.from_user.id)
    await _edit_or_send(callback, format_user_stats(stats, settings.bot_name), back_to_menu_keyboard())
    await callback.answer()


@router.callback_query(F.data == "menu:help")
async def cb_menu_help(callback: CallbackQuery, settings: Settings) -> None:
    await _edit_or_send(callback, _help_text(settings), back_to_menu_keyboard())
    await callback.answer()


@router.callback_query(F.data == "menu:developer")
async def cb_menu_developer(callback: CallbackQuery, settings: Settings) -> None:
    await _edit_or_send(callback, _developer_text(settings), back_to_menu_keyboard())
    await callback.answer()
