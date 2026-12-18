"""URL detection, format selection, throttled progress reporting, and media delivery."""

from __future__ import annotations

import asyncio
import logging
import time

from aiogram import Bot, F, Router
from aiogram.enums import ChatAction, ChatType
from aiogram.exceptions import TelegramBadRequest, TelegramEntityTooLarge, TelegramRetryAfter
from aiogram.types import CallbackQuery, FSInputFile, Message

from config import Settings
from database import Database
from keyboards.inline import main_menu_keyboard, quality_options_keyboard
from services.downloader import (
    DownloadCancelledError,
    FileTooLargeError,
    MediaDownloader,
    MediaInfo,
    MediaServiceError,
    ProgressSnapshot,
)
from services.queue_manager import DownloadQueueManager, PendingRequestStore
from services.rate_limiter import RateLimiter
from utils.cleanup import cleanup_job_directory
from utils.formatters import (
    escape_html,
    format_bytes,
    format_duration,
    format_progress_message,
    truncate_text,
)
from utils.validators import Platform, URLValidationError, extract_first_url, validate_media_url

logger = logging.getLogger(__name__)
router = Router(name="download")

PROGRESS_EDIT_INTERVAL_SECONDS = 2.4


async def _safe_edit(message: Message, text: str) -> None:
    try:
        if message.photo or message.video or message.audio or message.document:
            await message.edit_caption(caption=text, reply_markup=None)
        else:
            await message.edit_text(text, reply_markup=None)
    except TelegramRetryAfter:
        pass
    except TelegramBadRequest as exc:
        if "message is not modified" not in str(exc).lower():
            logger.debug("Could not edit status message: %s", exc)


async def _replace_with_text(callback: CallbackQuery, text: str) -> Message | None:
    msg = callback.message
    if not isinstance(msg, Message):
        return None
    if msg.photo or msg.video or msg.audio or msg.document:
        try:
            await msg.delete()
        except TelegramBadRequest:
            pass
        return await msg.answer(text)
    try:
        edited = await msg.edit_text(text, reply_markup=None)
        return edited if isinstance(edited, Message) else msg
    except TelegramBadRequest:
        return await msg.answer(text)


@router.callback_query(F.data.startswith("dl_cancel:"))
async def cb_cancel_selection(
    callback: CallbackQuery,
    pending_store: PendingRequestStore,
) -> None:
    token = (callback.data or "").split(":", 1)[1]
    deleted = pending_store.delete(token, user_id=callback.from_user.id)
    if not deleted:
        await callback.answer("This selection has expired or belongs to another user.", show_alert=True)
        return
    await _replace_with_text(callback, "✖️ Download cancelled.")
    await callback.answer("Cancelled")


@router.callback_query(F.data.startswith("dl:"))
async def cb_select_quality(
    callback: CallbackQuery,
    bot: Bot,
    settings: Settings,
    db: Database,
    downloader: MediaDownloader,
    queue_manager: DownloadQueueManager,
    pending_store: PendingRequestStore,
    rate_limiter: RateLimiter,
    is_admin: bool = False,
) -> None:
    parts = (callback.data or "").split(":", 2)
    if len(parts) != 3:
        await callback.answer("Invalid selection.", show_alert=True)
        return

    _, token, option_key = parts
    user_id = callback.from_user.id

    payload, status = pending_store.get(token, user_id=user_id, consume=False)
    if status == "forbidden":
        await callback.answer("Only the user who sent this link can use these buttons.", show_alert=True)
        return
    if status != "ok" or not isinstance(payload, MediaInfo):
        await callback.answer("This download menu expired. Please send the link again.", show_alert=True)
        return

    media_info: MediaInfo = payload
    option = next((opt for opt in media_info.options if opt.key == option_key), None)
    if option is None:
        await callback.answer("Selected quality is no longer available.", show_alert=True)
        return

    if not is_admin:
        wait_seconds = rate_limiter.check(user_id, record_if_allowed=True)
        if wait_seconds > 0:
            await callback.answer(
                f"Please wait {wait_seconds:.0f}s before starting another download.",
                show_alert=True,
            )
            return

    job, queue_error = queue_manager.register_job(user_id)
    if job is None:
        if not is_admin:
            rate_limiter.reset(user_id)
        await callback.answer(queue_error or "Could not queue download.", show_alert=True)
        return

    # Consume pending selection only after passing rate limit and queue registration.
    pending_store.delete(token, user_id=user_id)
    await callback.answer("Starting download…")

    status_msg = await _replace_with_text(
        callback,
        format_progress_message(
            stage="⏳ Queued for download…",
            title=media_info.title,
        ),
    )

    chat_id = callback.message.chat.id if isinstance(callback.message, Message) else user_id
    downloaded_job_dir = None
    last_edit_ts = 0.0
    last_stage = ""
    pending_edit_task: asyncio.Task[None] | None = None

    def _on_progress(snapshot: ProgressSnapshot) -> None:
        nonlocal last_edit_ts, last_stage, pending_edit_task
        if status_msg is None:
            return
        now = time.monotonic()
        stage_changed = snapshot.stage != last_stage
        if not stage_changed and (now - last_edit_ts) < PROGRESS_EDIT_INTERVAL_SECONDS:
            return
        if pending_edit_task is not None and not pending_edit_task.done():
            return
        last_edit_ts = now
        last_stage = snapshot.stage
        rendered = format_progress_message(
            stage=snapshot.stage,
            title=media_info.title,
            percent=snapshot.percent,
            downloaded_bytes=snapshot.downloaded_bytes,
            total_bytes=snapshot.total_bytes,
            speed_bps=snapshot.speed_bps,
            eta_seconds=snapshot.eta_seconds,
        )
        pending_edit_task = asyncio.create_task(_safe_edit(status_msg, rendered))

    try:
        acquired = await queue_manager.acquire_slot(job)
        if not acquired:
            raise DownloadCancelledError("Download cancelled while waiting in queue.")

        if status_msg is not None:
            await _safe_edit(
                status_msg,
                format_progress_message(
                    stage="⬇️ Starting download…",
                    title=media_info.title,
                    percent=0.0,
                ),
            )

        result = await downloader.download(
            media_info=media_info,
            option=option,
            cancel_event=job.cancel_event,
            on_progress=_on_progress,
        )
        downloaded_job_dir = result.job_dir

        if job.cancel_event.is_set():
            raise DownloadCancelledError("Download cancelled by user.")

        if pending_edit_task is not None and not pending_edit_task.done():
            pending_edit_task.cancel()

        if status_msg is not None:
            await _safe_edit(
                status_msg,
                format_progress_message(
                    stage="📤 Uploading to Telegram…",
                    title=result.title,
                    percent=100.0,
                    downloaded_bytes=result.size_bytes,
                    total_bytes=result.size_bytes,
                ),
            )

        action = ChatAction.UPLOAD_VOICE if result.media_type == "audio" else ChatAction.UPLOAD_VIDEO
        try:
            await bot.send_chat_action(chat_id=chat_id, action=action)
        except Exception:
            pass

        platform_label = "TikTok" if result.platform is Platform.TIKTOK else "YouTube"
        caption = (
            f"<b>{escape_html(truncate_text(result.title, 140))}</b>\n"
            f"{platform_label} · {escape_html(result.quality_label)} · {format_bytes(result.size_bytes)}\n"
            f"<i>{escape_html(settings.bot_name)}</i>"
        )
        input_file = FSInputFile(path=result.file_path, filename=result.upload_filename)

        if result.media_type == "audio":
            await bot.send_audio(
                chat_id=chat_id,
                audio=input_file,
                caption=caption,
                title=truncate_text(result.title, 64),
                performer=truncate_text(result.uploader, 64),
                duration=result.duration,
            )
        else:
            await bot.send_video(
                chat_id=chat_id,
                video=input_file,
                caption=caption,
                duration=result.duration,
                width=result.width,
                height=result.height,
                supports_streaming=True,
            )

        await db.record_download(
            user_id=user_id,
            platform=result.platform.value,
            media_type=result.media_type,
            quality=result.quality_label,
            title=result.title,
            media_id=media_info.media_id,
            file_size_bytes=result.size_bytes,
            duration_seconds=result.duration or 0,
            status="completed",
        )

        if status_msg is not None:
            try:
                await status_msg.delete()
            except TelegramBadRequest:
                await _safe_edit(status_msg, "✅ Download complete and delivered!")

    except (DownloadCancelledError, asyncio.CancelledError):
        await db.record_download(
            user_id=user_id,
            platform=media_info.platform.value,
            media_type=option.media_type,
            quality=option.quality_label,
            title=media_info.title,
            media_id=media_info.media_id,
            status="cancelled",
            error_message="Cancelled by user",
        )
        if status_msg is not None:
            await _safe_edit(status_msg, "🛑 Download cancelled. Temporary files have been removed.")
    except (FileTooLargeError, TelegramEntityTooLarge) as exc:
        err_text = (
            str(exc)
            if isinstance(exc, FileTooLargeError)
            else f"Telegram rejected the file because it exceeds the {settings.max_file_size_mb} MB upload limit."
        )
        await db.record_download(
            user_id=user_id,
            platform=media_info.platform.value,
            media_type=option.media_type,
            quality=option.quality_label,
            title=media_info.title,
            media_id=media_info.media_id,
            status="failed",
            error_message=err_text,
        )
        if status_msg is not None:
            await _safe_edit(status_msg, f"⚠️ <b>File Too Large</b>\n{escape_html(err_text)}")
    except MediaServiceError as exc:
        await db.record_download(
            user_id=user_id,
            platform=media_info.platform.value,
            media_type=option.media_type,
            quality=option.quality_label,
            title=media_info.title,
            media_id=media_info.media_id,
            status="failed",
            error_message=str(exc),
        )
        if status_msg is not None:
            await _safe_edit(status_msg, f"⚠️ <b>Download Failed</b>\n{escape_html(str(exc))}")
    except Exception:
        logger.exception("Unexpected error during upload/download for user %s", user_id)
        await db.record_download(
            user_id=user_id,
            platform=media_info.platform.value,
            media_type=option.media_type,
            quality=option.quality_label,
            title=media_info.title,
            media_id=media_info.media_id,
            status="failed",
            error_message="Unexpected delivery error",
        )
        if status_msg is not None:
            await _safe_edit(
                status_msg,
                "⚠️ <b>Download Failed</b>\nAn unexpected error occurred while sending your file. Please try again.",
            )
    finally:
        if pending_edit_task is not None and not pending_edit_task.done():
            pending_edit_task.cancel()
        cleanup_job_directory(settings.download_dir, downloaded_job_dir)
        queue_manager.unregister_job(user_id, job)


@router.message(F.text.regexp(r"https?://"))
async def handle_url_message(
    message: Message,
    downloader: MediaDownloader,
    pending_store: PendingRequestStore,
    queue_manager: DownloadQueueManager,
) -> None:
    if message.from_user is None or not message.text:
        return

    raw_url = extract_first_url(message.text)
    if not raw_url:
        return

    try:
        parsed = validate_media_url(raw_url)
    except URLValidationError as exc:
        if message.chat.type == ChatType.PRIVATE:
            await message.answer(f"⚠️ {escape_html(str(exc))}")
        return

    if queue_manager.has_job(message.from_user.id):
        await message.answer(
            "⏳ You already have a download in progress. Please wait for it to finish or send /cancel."
        )
        return

    platform_badge = "🎵 TikTok" if parsed.platform is Platform.TIKTOK else "▶️ YouTube"
    loading_msg = await message.answer(f"🔍 Detected <b>{platform_badge}</b> link. Fetching video details…")

    try:
        info = await downloader.fetch_info(parsed)
    except (MediaServiceError, URLValidationError) as exc:
        await _safe_edit(loading_msg, f"⚠️ {escape_html(str(exc))}")
        return

    token = pending_store.put(message.from_user.id, info)
    keyboard = quality_options_keyboard(token, info.options)
    summary = (
        f"<b>{escape_html(platform_badge)} Ready</b>\n\n"
        f"🎬 <b>Title:</b> {escape_html(truncate_text(info.title, 140))}\n"
        f"👤 <b>Creator:</b> {escape_html(truncate_text(info.uploader, 64))}\n"
        f"⏱ <b>Duration:</b> {format_duration(info.duration)}\n\n"
        "Select a download option below:"
    )

    if info.thumbnail_url:
        try:
            await message.answer_photo(
                photo=info.thumbnail_url,
                caption=summary,
                reply_markup=keyboard,
            )
            try:
                await loading_msg.delete()
            except TelegramBadRequest:
                pass
            return
        except TelegramBadRequest:
            logger.debug("Thumbnail fetch failed; sending text selection message instead.")

    await loading_msg.edit_text(summary, reply_markup=keyboard)


@router.message(F.chat.type == ChatType.PRIVATE, F.text)
async def handle_fallback_private_text(message: Message) -> None:
    """Reply politely to unrecognized messages in private chats so the bot never appears silent."""
    text = (message.text or "").strip()
    if text.startswith("/"):
        await message.answer(
            "ℹ️ Unknown command. Use /start, /help, /stats, or /cancel — or paste a TikTok or YouTube link.",
            reply_markup=main_menu_keyboard(),
        )
        return
    await message.answer(
        "📎 Send me a public <b>TikTok</b> or <b>YouTube</b> (including Shorts) link to start downloading, "
        "or choose an option below:",
        reply_markup=main_menu_keyboard(),
    )
