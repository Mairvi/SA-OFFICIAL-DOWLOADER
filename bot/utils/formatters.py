"""Safe HTML message formatting, progress bars, durations, and filenames."""

from __future__ import annotations

import html
import re
from typing import Any

WELCOME_MESSAGE = (
    "👋 Welcome to SAHIL OFFICIAL DOWNLOADER!\n\n"
    "🎬 Download TikTok & YouTube videos easily.\n"
    "⚡ Fast processing\n"
    "🔥 High-quality downloads\n"
    "💎 Easy to use"
)

INVALID_FILENAME_RE = re.compile(r"[^A-Za-z0-9._ -]+")
WHITESPACE_RE = re.compile(r"\s+")


def escape_html(value: Any, fallback: str = "") -> str:
    """Safely escape any dynamic string before embedding in Telegram HTML messages."""
    if value is None:
        return html.escape(fallback, quote=True)
    text = str(value).strip()
    if not text:
        return html.escape(fallback, quote=True)
    return html.escape(text, quote=True)


def truncate_text(text: str, max_length: int = 120) -> str:
    """Truncate text cleanly without leaving awkward trailing spaces."""
    cleaned = WHITESPACE_RE.sub(" ", (text or "").strip())
    if len(cleaned) <= max_length:
        return cleaned
    return cleaned[: max(1, max_length - 1)].rstrip() + "…"


def format_duration(seconds: int | float | None) -> str:
    """Format seconds into MM:SS or HH:MM:SS."""
    if seconds is None or seconds < 0:
        return "Unknown"
    total = int(seconds)
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def format_bytes(size_bytes: int | float | None) -> str:
    """Format a byte count into a human-readable string."""
    if size_bytes is None or size_bytes <= 0:
        return "Unknown"
    value = float(size_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024.0 or unit == "GB":
            if unit == "B":
                return f"{int(value)} {unit}"
            return f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{value:.1f} GB"


def format_progress_bar(percent: float, width: int = 12) -> str:
    """Render a compact monospace-friendly progress bar."""
    clamped = max(0.0, min(100.0, percent))
    filled = round((clamped / 100.0) * width)
    empty = width - filled
    return f"{'█' * filled}{'░' * empty} {clamped:.0f}%"


def sanitize_upload_filename(title: str, extension: str, fallback: str = "media") -> str:
    """Create a clean display filename for Telegram upload headers (never used for disk paths)."""
    ext = re.sub(r"[^A-Za-z0-9]", "", (extension or "mp4").lower()) or "mp4"
    cleaned = INVALID_FILENAME_RE.sub("", (title or "").strip())
    cleaned = WHITESPACE_RE.sub(" ", cleaned).strip(" ._-")
    if not cleaned:
        cleaned = fallback
    cleaned = cleaned[:64].rstrip(" ._-") or fallback
    return f"{cleaned}.{ext}"


def format_progress_message(
    *,
    stage: str,
    title: str,
    percent: float | None = None,
    downloaded_bytes: int | None = None,
    total_bytes: int | None = None,
    speed_bps: float | None = None,
    eta_seconds: int | float | None = None,
) -> str:
    """Build an escaped HTML status message during download/processing."""
    safe_title = escape_html(truncate_text(title, 72), fallback="Media")
    lines = [
        f"<b>{escape_html(stage)}</b>",
        f"🎬 {safe_title}",
        "",
    ]
    if percent is not None:
        lines.append(f"<code>{format_progress_bar(percent)}</code>")
    details: list[str] = []
    if downloaded_bytes is not None and downloaded_bytes > 0:
        if total_bytes is not None and total_bytes > 0:
            details.append(f"{format_bytes(downloaded_bytes)} / {format_bytes(total_bytes)}")
        else:
            details.append(format_bytes(downloaded_bytes))
    if speed_bps is not None and speed_bps > 0:
        details.append(f"{format_bytes(speed_bps)}/s")
    if eta_seconds is not None and eta_seconds >= 0:
        details.append(f"ETA {format_duration(eta_seconds)}")
    if details:
        lines.append(" · ".join(details))
    lines.append("\n<i>Send /cancel to stop this download.</i>")
    return "\n".join(lines)


def format_user_stats(stats: dict[str, Any], bot_name: str) -> str:
    """Format personal statistics in HTML."""
    total = int(stats.get("total_downloads", 0))
    tiktok = int(stats.get("tiktok_downloads", 0))
    youtube = int(stats.get("youtube_downloads", 0))
    audio = int(stats.get("audio_downloads", 0))
    joined = escape_html(str(stats.get("created_at", "Unknown"))[:10])
    last_active = escape_html(str(stats.get("last_active_at", "Unknown"))[:16].replace("T", " "))

    return (
        f"<b>📊 Your Statistics</b>\n"
        f"<i>{escape_html(bot_name)}</i>\n\n"
        f"• Total Downloads: <b>{total}</b>\n"
        f"• TikTok Downloads: <b>{tiktok}</b>\n"
        f"• YouTube Downloads: <b>{youtube}</b>\n"
        f"• MP3 Extractions: <b>{audio}</b>\n\n"
        f"• Joined: <code>{joined}</code>\n"
        f"• Last Active (UTC): <code>{last_active}</code>"
    )


def format_admin_stats(stats: dict[str, Any], *, maintenance_mode: bool, active_jobs: int, queued_jobs: int) -> str:
    """Format global bot statistics for the authorized administrator."""
    mode_label = "ENABLED (Users paused)" if maintenance_mode else "DISABLED (Open)"
    return (
        "<b>🛡 Admin Statistics</b>\n\n"
        f"• Total Users: <b>{int(stats.get('total_users', 0))}</b>\n"
        f"• Active Users (7d): <b>{int(stats.get('active_users_7d', 0))}</b>\n"
        f"• Active Users (24h): <b>{int(stats.get('active_users_24h', 0))}</b>\n"
        f"• Banned Users: <b>{int(stats.get('banned_users', 0))}</b>\n\n"
        f"• Total Downloads: <b>{int(stats.get('total_downloads', 0))}</b>\n"
        f"• Downloads (Today UTC): <b>{int(stats.get('downloads_today', 0))}</b>\n"
        f"• TikTok Downloads: <b>{int(stats.get('tiktok_downloads', 0))}</b>\n"
        f"• YouTube Downloads: <b>{int(stats.get('youtube_downloads', 0))}</b>\n"
        f"• MP3 Audio Extractions: <b>{int(stats.get('audio_downloads', 0))}</b>\n"
        f"• Failed Downloads: <b>{int(stats.get('failed_downloads', 0))}</b>\n\n"
        f"• Active Jobs: <b>{active_jobs}</b> | Queued: <b>{queued_jobs}</b>\n"
        f"• Maintenance Mode: <b>{escape_html(mode_label)}</b>"
    )
