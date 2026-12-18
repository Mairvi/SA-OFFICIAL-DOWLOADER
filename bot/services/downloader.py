"""Asynchronous media metadata & download service backed by yt-dlp and FFmpeg.

Only publicly accessible, non-DRM YouTube and TikTok URLs are accepted.
No shell commands are executed; yt-dlp is invoked strictly via its Python API
inside isolated UUID directories that are deleted immediately after delivery.
"""

from __future__ import annotations

import asyncio
import logging
import shutil
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urljoin

import aiohttp
import yt_dlp
from yt_dlp.utils import DownloadError as YtDlpDownloadError

from config import Settings
from utils.cleanup import cleanup_job_directory, create_job_directory, ensure_within_directory
from utils.formatters import format_bytes, sanitize_upload_filename
from utils.validators import (
    ParsedMediaURL,
    Platform,
    URLValidationError,
    is_safe_thumbnail_url,
    validate_media_url,
    verify_host_resolves_public,
)

logger = logging.getLogger(__name__)

YOUTUBE_TARGET_HEIGHTS: tuple[int, ...] = (360, 480, 720, 1080)
REDIRECT_STATUSES: frozenset[int] = frozenset({301, 302, 303, 307, 308})
MAX_REDIRECT_HOPS = 5


class MediaServiceError(Exception):
    """Base user-safe error raised during metadata extraction or downloading."""


class DownloadCancelledError(MediaServiceError):
    """Raised when a user cancels an in-flight download."""


class FileTooLargeError(MediaServiceError):
    """Raised when the downloaded media exceeds the Telegram upload size limit."""


class _SilentYtDlpLogger:
    """Route yt-dlp messages cleanly to Python logging without leaking to stdout."""

    def debug(self, msg: str) -> None:
        if msg and not msg.startswith("[debug]"):
            logger.debug("yt-dlp: %s", msg)

    def warning(self, msg: str) -> None:
        logger.debug("yt-dlp warning: %s", msg)

    def error(self, msg: str) -> None:
        logger.warning("yt-dlp error: %s", msg)


@dataclass(frozen=True, slots=True)
class DownloadOption:
    """A validated, server-defined quality or audio extraction choice."""

    key: str
    label: str
    media_type: str  # "video" | "audio"
    quality_label: str
    format_selector: str
    estimated_bytes: int | None = None
    extract_mp3: bool = False


@dataclass(frozen=True, slots=True)
class MediaInfo:
    """Normalized metadata presented to the user before downloading."""

    platform: Platform
    url: str
    title: str
    uploader: str
    duration: int | None
    thumbnail_url: str | None
    media_id: str | None
    options: tuple[DownloadOption, ...]


@dataclass(frozen=True, slots=True)
class ProgressSnapshot:
    """Progress data emitted from yt-dlp worker hooks."""

    stage: str
    percent: float | None = None
    downloaded_bytes: int | None = None
    total_bytes: int | None = None
    speed_bps: float | None = None
    eta_seconds: int | float | None = None


@dataclass(frozen=True, slots=True)
class DownloadedMedia:
    """Result returned after a verified, size-checked download."""

    job_dir: Path
    file_path: Path
    upload_filename: str
    size_bytes: int
    duration: int | None
    width: int | None
    height: int | None
    title: str
    uploader: str
    platform: Platform
    media_type: str
    quality_label: str


def _estimate_format_bytes(fmt: dict[str, Any], duration: int | None) -> int | None:
    size = fmt.get("filesize") or fmt.get("filesize_approx")
    if isinstance(size, (int, float)) and size > 0:
        return int(size)
    tbr = fmt.get("tbr")
    if isinstance(tbr, (int, float)) and tbr > 0 and duration and duration > 0:
        return int((tbr * 1000 / 8) * duration)
    return None


def _is_watermarked_tiktok_format(fmt: dict[str, Any]) -> bool:
    fmt_id = str(fmt.get("format_id") or "").lower()
    note = str(fmt.get("format_note") or "").lower()
    if "nowm" in fmt_id or "no_watermark" in fmt_id or "no watermark" in note:
        return False
    return "download" in fmt_id or "watermark" in fmt_id or "watermark" in note


def _has_drm_protection(info: dict[str, Any]) -> bool:
    if info.get("_has_drm") or info.get("has_drm"):
        return True
    formats = info.get("formats") or []
    if formats and all(bool(fmt.get("has_drm")) for fmt in formats):
        return True
    return False


def build_download_options(
    *,
    platform: Platform,
    info: dict[str, Any],
    ffmpeg_available: bool,
    max_file_size_bytes: int,
) -> tuple[DownloadOption, ...]:
    """Construct verified download options from yt-dlp's reported public formats."""
    raw_formats = [
        fmt for fmt in (info.get("formats") or [])
        if isinstance(fmt, dict) and not fmt.get("has_drm")
    ]
    duration = int(info["duration"]) if isinstance(info.get("duration"), (int, float)) else None
    options: list[DownloadOption] = []

    if platform is Platform.YOUTUBE:
        video_formats = [
            fmt for fmt in raw_formats
            if fmt.get("vcodec") not in {None, "none"} and isinstance(fmt.get("height"), (int, float))
        ]
        audio_formats = [
            fmt for fmt in raw_formats
            if fmt.get("acodec") not in {None, "none"} and fmt.get("vcodec") in {None, "none"}
        ]
        best_audio_bytes: int | None = None
        if audio_formats:
            sorted_audio = sorted(audio_formats, key=lambda f: float(f.get("abr") or f.get("tbr") or 0), reverse=True)
            best_audio_bytes = _estimate_format_bytes(sorted_audio[0], duration)

        available_heights = {int(fmt["height"]) for fmt in video_formats}
        max_height = max(available_heights) if available_heights else 0

        for target in YOUTUBE_TARGET_HEIGHTS:
            # Show each tier only when matching or near-matching source quality is actually available.
            if max_height > 0 and target > max_height + 20:
                continue
            candidates = [fmt for fmt in video_formats if (target - 80) <= int(fmt["height"]) <= target]
            if not candidates and available_heights:
                candidates = [fmt for fmt in video_formats if int(fmt["height"]) <= target]
            if not candidates and available_heights:
                continue

            est_bytes: int | None = None
            if candidates:
                preferred = sorted(
                    candidates,
                    key=lambda f: (1 if f.get("ext") == "mp4" else 0, int(f.get("height") or 0), float(f.get("tbr") or 0)),
                    reverse=True,
                )[0]
                v_bytes = _estimate_format_bytes(preferred, duration)
                if v_bytes is not None:
                    needs_audio = preferred.get("acodec") in {None, "none"}
                    est_bytes = v_bytes + (best_audio_bytes or 0) if needs_audio else v_bytes

            if ffmpeg_available:
                selector = (
                    f"bestvideo[height<={target}][ext=mp4]+bestaudio[ext=m4a]/"
                    f"bestvideo[height<={target}]+bestaudio/"
                    f"best[height<={target}][ext=mp4]/best[height<={target}]"
                )
            else:
                selector = f"best[height<={target}][ext=mp4]/best[height<={target}]"

            size_hint = f" · ~{format_bytes(est_bytes)}" if est_bytes else ""
            if est_bytes and est_bytes > max_file_size_bytes:
                size_hint += " (over limit)"

            options.append(
                DownloadOption(
                    key=f"yt_{target}",
                    label=f"🎬 {target}p MP4{size_hint}",
                    media_type="video",
                    quality_label=f"{target}p",
                    format_selector=selector,
                    estimated_bytes=est_bytes,
                )
            )

        if not options:
            options.append(
                DownloadOption(
                    key="yt_best",
                    label="🎬 Best Available MP4",
                    media_type="video",
                    quality_label="Best",
                    format_selector="best[ext=mp4]/best",
                    estimated_bytes=None,
                )
            )

        mp3_est = int((192 * 1000 / 8) * duration) if duration else best_audio_bytes
        mp3_hint = f" · ~{format_bytes(mp3_est)}" if mp3_est else ""
        if mp3_est and mp3_est > max_file_size_bytes:
            mp3_hint += " (over limit)"
        options.append(
            DownloadOption(
                key="yt_mp3",
                label=f"🎵 MP3 Audio (192k){mp3_hint}",
                media_type="audio",
                quality_label="MP3 192k",
                format_selector="bestaudio/best",
                estimated_bytes=mp3_est,
                extract_mp3=True,
            )
        )
    else:
        video_formats = [fmt for fmt in raw_formats if fmt.get("vcodec") not in {None, "none"}]
        watermarked = [fmt for fmt in video_formats if _is_watermarked_tiktok_format(fmt)]
        standard = [fmt for fmt in video_formats if not _is_watermarked_tiktok_format(fmt)]

        if standard:
            best_std = sorted(
                standard,
                key=lambda f: (1 if f.get("ext") == "mp4" else 0, int(f.get("height") or 0), float(f.get("tbr") or 0)),
                reverse=True,
            )[0]
            std_bytes = _estimate_format_bytes(best_std, duration)
            std_hint = f" · ~{format_bytes(std_bytes)}" if std_bytes else ""
            std_selector = str(best_std.get("format_id") or "best[ext=mp4]/best")
            if ffmpeg_available and best_std.get("acodec") in {None, "none"}:
                std_selector = f"{std_selector}+bestaudio/best[ext=mp4]/best"
            options.append(
                DownloadOption(
                    key="tt_nowm",
                    label=f"✨ No Watermark (HD){std_hint}",
                    media_type="video",
                    quality_label="No Watermark",
                    format_selector=std_selector,
                    estimated_bytes=std_bytes,
                )
            )

        if watermarked:
            best_wm = sorted(
                watermarked,
                key=lambda f: (1 if f.get("ext") == "mp4" else 0, int(f.get("height") or 0), float(f.get("tbr") or 0)),
                reverse=True,
            )[0]
            wm_bytes = _estimate_format_bytes(best_wm, duration)
            wm_hint = f" · ~{format_bytes(wm_bytes)}" if wm_bytes else ""
            wm_selector = str(best_wm.get("format_id") or "best[ext=mp4]/best")
            options.append(
                DownloadOption(
                    key="tt_wm",
                    label=f"💧 With Watermark{wm_hint}",
                    media_type="video",
                    quality_label="With Watermark",
                    format_selector=wm_selector,
                    estimated_bytes=wm_bytes,
                )
            )

        if not options:
            options.append(
                DownloadOption(
                    key="tt_best",
                    label="🎬 Download Video (MP4)",
                    media_type="video",
                    quality_label="Standard",
                    format_selector="best[ext=mp4]/best",
                    estimated_bytes=None,
                )
            )

    return tuple(options)


def _friendly_ytdlp_error(exc: Exception) -> str:
    raw = str(exc).lower()
    if "drm" in raw:
        return "This media is DRM-protected and cannot be downloaded."
    if "private" in raw or "login" in raw or "sign in" in raw or "members-only" in raw:
        return "This video is private or requires authentication. Only public, authorized content is supported."
    if "age-restricted" in raw or "confirm your age" in raw:
        return "This video is age-restricted and cannot be fetched without an account."
    if "unavailable" in raw or "removed" in raw or "deleted" in raw or "not found" in raw:
        return "This video is unavailable or has been removed."
    if "live" in raw or "premiere" in raw:
        return "Active live streams and upcoming premieres are not supported."
    if "geo" in raw or "not available in your country" in raw:
        return "This video is not publicly available in the server's region."
    if "ffmpeg" in raw or "ffprobe" in raw:
        return "FFmpeg is required on the server to merge this video quality or extract MP3 audio."
    if "larger than max-filesize" in raw or "file is larger" in raw:
        return "This file exceeds the maximum allowed upload size."
    if "timed out" in raw or "timeout" in raw:
        return "The request timed out while contacting the platform. Please try again."
    return "Could not fetch this media right now. Make sure the link is public and try again."


class MediaDownloader:
    """Async wrapper around yt-dlp for info fetching and verified downloads."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.ffmpeg_path = shutil.which("ffmpeg")

    @property
    def ffmpeg_available(self) -> bool:
        return bool(self.ffmpeg_path)

    async def resolve_safe_url(self, parsed: ParsedMediaURL) -> ParsedMediaURL:
        """Verify DNS resolves publicly and safely follow redirects for short links."""
        current = parsed
        await verify_host_resolves_public(current.host)
        if not current.requires_redirect_resolution:
            return current

        timeout = aiohttp.ClientTimeout(total=12)
        headers = {"User-Agent": "Mozilla/5.0 (compatible; SahilDownloaderBot/1.0)"}
        async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
            for _ in range(MAX_REDIRECT_HOPS):
                try:
                    async with session.get(current.normalized_url, allow_redirects=False) as resp:
                        if resp.status not in REDIRECT_STATUSES:
                            break
                        location = resp.headers.get("Location")
                        if not location:
                            break
                        next_url = urljoin(current.normalized_url, location)
                except aiohttp.ClientError as exc:
                    raise MediaServiceError("Could not resolve the shortened TikTok link.") from exc

                try:
                    next_parsed = validate_media_url(next_url)
                except URLValidationError as exc:
                    raise MediaServiceError("The shortened link redirected outside supported TikTok/YouTube pages.") from exc

                if next_parsed.platform is not parsed.platform:
                    raise MediaServiceError("The shortened link redirected to a different platform.")

                await verify_host_resolves_public(next_parsed.host)
                current = next_parsed
                if not current.requires_redirect_resolution:
                    break

        return current

    async def fetch_info(self, parsed: ParsedMediaURL) -> MediaInfo:
        """Fetch video metadata and available download options without downloading media."""
        safe = await self.resolve_safe_url(parsed)

        def _extract() -> dict[str, Any]:
            opts: dict[str, Any] = {
                "quiet": True,
                "no_warnings": True,
                "noplaylist": True,
                "allow_unplayable_formats": False,
                "geo_bypass": False,
                "cachedir": False,
                "socket_timeout": 20,
                "retries": 2,
                "skip_download": True,
                "logger": _SilentYtDlpLogger(),
            }
            with yt_dlp.YoutubeDL(opts) as ydl:
                data = ydl.extract_info(safe.normalized_url, download=False)
                if not isinstance(data, dict):
                    raise MediaServiceError("Unable to read video information.")
                if "entries" in data and not data.get("formats"):
                    raise MediaServiceError("Playlists are not supported. Please send a single video link.")
                return data

        try:
            info = await asyncio.to_thread(_extract)
        except MediaServiceError:
            raise
        except YtDlpDownloadError as exc:
            raise MediaServiceError(_friendly_ytdlp_error(exc)) from exc
        except Exception as exc:
            logger.exception("Unexpected error fetching info")
            raise MediaServiceError("Could not read video information. Please try again.") from exc

        if _has_drm_protection(info):
            raise MediaServiceError("DRM-protected content cannot be downloaded.")
        if info.get("is_live") or info.get("live_status") in {"is_live", "is_upcoming"}:
            raise MediaServiceError("Active live streams and upcoming premieres cannot be downloaded.")

        raw_duration = info.get("duration")
        duration = int(raw_duration) if isinstance(raw_duration, (int, float)) and raw_duration >= 0 else None
        if duration is not None and duration > self.settings.max_duration_seconds:
            max_minutes = self.settings.max_duration_seconds // 60
            raise MediaServiceError(f"This video is longer than the {max_minutes}-minute limit.")

        options = build_download_options(
            platform=safe.platform,
            info=info,
            ffmpeg_available=self.ffmpeg_available,
            max_file_size_bytes=self.settings.max_file_size_bytes,
        )

        thumb = info.get("thumbnail")
        safe_thumb = str(thumb) if isinstance(thumb, str) and is_safe_thumbnail_url(thumb) else None

        return MediaInfo(
            platform=safe.platform,
            url=safe.normalized_url,
            title=str(info.get("title") or "Untitled Video").strip() or "Untitled Video",
            uploader=str(info.get("uploader") or info.get("channel") or "Unknown").strip() or "Unknown",
            duration=duration,
            thumbnail_url=safe_thumb,
            media_id=str(info.get("id") or safe.media_id or "") or None,
            options=options,
        )

    async def download(
        self,
        *,
        media_info: MediaInfo,
        option: DownloadOption,
        cancel_event: threading.Event,
        on_progress: Callable[[ProgressSnapshot], None] | None = None,
    ) -> DownloadedMedia:
        """Download a selected option into an isolated temp directory and verify size limits."""
        if option.extract_mp3 and not self.ffmpeg_available:
            raise MediaServiceError("FFmpeg is not installed on the server, so MP3 extraction is unavailable.")

        if option.estimated_bytes and option.estimated_bytes > int(self.settings.max_file_size_bytes * 1.15):
            raise FileTooLargeError(
                f"Estimated size (~{format_bytes(option.estimated_bytes)}) exceeds the "
                f"{self.settings.max_file_size_mb} MB upload limit. Please select a lower quality or MP3."
            )

        # Re-validate host right before downloading to guard against stale cached metadata.
        parsed = validate_media_url(media_info.url)
        await verify_host_resolves_public(parsed.host)

        job_dir = create_job_directory(self.settings.download_dir)
        file_stem = uuid.uuid4().hex
        loop = asyncio.get_running_loop()

        def _emit(snapshot: ProgressSnapshot) -> None:
            if on_progress is not None:
                loop.call_soon_threadsafe(on_progress, snapshot)

        def _progress_hook(status_dict: dict[str, Any]) -> None:
            if cancel_event.is_set():
                raise DownloadCancelledError("Download cancelled by user.")
            status = status_dict.get("status")
            if status == "downloading":
                downloaded = status_dict.get("downloaded_bytes")
                total = status_dict.get("total_bytes") or status_dict.get("total_bytes_estimate")
                percent: float | None = None
                if isinstance(downloaded, (int, float)) and isinstance(total, (int, float)) and total > 0:
                    percent = (downloaded / total) * 100.0
                _emit(
                    ProgressSnapshot(
                        stage="⬇️ Downloading media…",
                        percent=percent,
                        downloaded_bytes=int(downloaded) if isinstance(downloaded, (int, float)) else None,
                        total_bytes=int(total) if isinstance(total, (int, float)) else None,
                        speed_bps=float(status_dict["speed"]) if isinstance(status_dict.get("speed"), (int, float)) else None,
                        eta_seconds=status_dict.get("eta") if isinstance(status_dict.get("eta"), (int, float)) else None,
                    )
                )
            elif status == "finished":
                _emit(ProgressSnapshot(stage="⚙️ Processing file with FFmpeg…", percent=100.0))

        def _postprocessor_hook(status_dict: dict[str, Any]) -> None:
            if cancel_event.is_set():
                raise DownloadCancelledError("Download cancelled by user.")
            if status_dict.get("status") == "started":
                _emit(ProgressSnapshot(stage="⚙️ Finalizing output format…", percent=100.0))

        def _run_download() -> tuple[dict[str, Any], Path]:
            outtmpl = str(job_dir / f"{file_stem}.%(ext)s")
            opts: dict[str, Any] = {
                "format": option.format_selector,
                "outtmpl": outtmpl,
                "noplaylist": True,
                "quiet": True,
                "no_warnings": True,
                "allow_unplayable_formats": False,
                "geo_bypass": False,
                "cachedir": False,
                "restrictfilenames": True,
                "socket_timeout": 20,
                "retries": 3,
                "fragment_retries": 3,
                "noprogress": True,
                "max_filesize": int(self.settings.max_file_size_bytes * 1.15),
                "progress_hooks": [_progress_hook],
                "postprocessor_hooks": [_postprocessor_hook],
                "logger": _SilentYtDlpLogger(),
            }

            if self.ffmpeg_path:
                opts["ffmpeg_location"] = str(Path(self.ffmpeg_path).parent)

            if option.extract_mp3:
                opts["postprocessors"] = [
                    {
                        "key": "FFmpegExtractAudio",
                        "preferredcodec": "mp3",
                        "preferredquality": "192",
                    }
                ]
            elif self.ffmpeg_available:
                opts["merge_output_format"] = "mp4"

            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(parsed.normalized_url, download=True)
                if cancel_event.is_set():
                    raise DownloadCancelledError("Download cancelled by user.")
                if not isinstance(info, dict):
                    raise MediaServiceError("Download failed to produce a valid file.")

                candidate: Path | None = None
                req_downloads = info.get("requested_downloads") or []
                if req_downloads and isinstance(req_downloads[0], dict):
                    fp = req_downloads[0].get("filepath")
                    if isinstance(fp, str):
                        candidate = Path(fp)

                if candidate is None or not candidate.is_file():
                    expected_ext = "mp3" if option.extract_mp3 else "mp4"
                    fallback = job_dir / f"{file_stem}.{expected_ext}"
                    if fallback.is_file():
                        candidate = fallback

                if candidate is None or not candidate.is_file():
                    files = [
                        item for item in job_dir.iterdir()
                        if item.is_file() and not item.is_symlink() and not item.name.endswith((".part", ".ytdl"))
                    ]
                    if files:
                        candidate = max(files, key=lambda p: p.stat().st_size)

                if candidate is None or not candidate.is_file() or candidate.is_symlink():
                    raise MediaServiceError("Downloaded file could not be located.")

                confined = ensure_within_directory(job_dir, candidate)
                return info, confined

        try:
            info, file_path = await asyncio.to_thread(_run_download)
            size_bytes = file_path.stat().st_size
            if size_bytes <= 0:
                raise MediaServiceError("The downloaded file was empty.")
            if size_bytes > self.settings.max_file_size_bytes:
                raise FileTooLargeError(
                    f"The finished file is {format_bytes(size_bytes)}, which exceeds the "
                    f"{self.settings.max_file_size_mb} MB Telegram upload limit. "
                    "Try choosing a lower resolution or MP3 audio."
                )

            extension = file_path.suffix.lstrip(".") or ("mp3" if option.extract_mp3 else "mp4")
            upload_name = sanitize_upload_filename(media_info.title, extension)
            width = int(info["width"]) if isinstance(info.get("width"), (int, float)) else None
            height = int(info["height"]) if isinstance(info.get("height"), (int, float)) else None

            return DownloadedMedia(
                job_dir=job_dir,
                file_path=file_path,
                upload_filename=upload_name,
                size_bytes=size_bytes,
                duration=media_info.duration,
                width=width,
                height=height,
                title=media_info.title,
                uploader=media_info.uploader,
                platform=media_info.platform,
                media_type=option.media_type,
                quality_label=option.quality_label,
            )
        except DownloadCancelledError:
            cleanup_job_directory(self.settings.download_dir, job_dir)
            raise
        except FileTooLargeError:
            cleanup_job_directory(self.settings.download_dir, job_dir)
            raise
        except MediaServiceError:
            cleanup_job_directory(self.settings.download_dir, job_dir)
            raise
        except YtDlpDownloadError as exc:
            cleanup_job_directory(self.settings.download_dir, job_dir)
            if cancel_event.is_set() or isinstance(exc.exc_info[1] if exc.exc_info else None, DownloadCancelledError):
                raise DownloadCancelledError("Download cancelled by user.") from exc
            raise MediaServiceError(_friendly_ytdlp_error(exc)) from exc
        except Exception as exc:
            cleanup_job_directory(self.settings.download_dir, job_dir)
            if cancel_event.is_set():
                raise DownloadCancelledError("Download cancelled by user.") from exc
            logger.exception("Unexpected error during media download")
            raise MediaServiceError("An error occurred while processing the download. Please try again.") from exc
