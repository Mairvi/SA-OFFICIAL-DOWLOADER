"""Strict URL validation, platform detection, and public-host checks."""

from __future__ import annotations

import asyncio
import ipaddress
import re
import socket
from dataclasses import dataclass
from enum import Enum
from urllib.parse import parse_qs, urlsplit

MAX_URL_LENGTH = 2048

YOUTUBE_HOSTS: frozenset[str] = frozenset(
    {
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com",
        "youtu.be",
        "music.youtube.com",
    }
)

TIKTOK_HOSTS: frozenset[str] = frozenset(
    {
        "tiktok.com",
        "www.tiktok.com",
        "m.tiktok.com",
        "vm.tiktok.com",
        "vt.tiktok.com",
    }
)

TIKTOK_SHORT_HOSTS: frozenset[str] = frozenset({"vm.tiktok.com", "vt.tiktok.com"})

YOUTUBE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
TIKTOK_VIDEO_PATH_RE = re.compile(r"^/@[A-Za-z0-9._-]{1,64}/video/(\d{5,25})/?$")
TIKTOK_ALT_PATH_RE = re.compile(r"^/(?:t/([A-Za-z0-9_-]{4,32})|v/(\d{5,25})(?:\.html)?)/?$")
TIKTOK_SHORT_PATH_RE = re.compile(r"^/([A-Za-z0-9_-]{4,32})/?$")
URL_EXTRACT_RE = re.compile(r"https?://[^\s<>'\"`]+", re.IGNORECASE)
CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")


class Platform(str, Enum):
    YOUTUBE = "youtube"
    TIKTOK = "tiktok"


@dataclass(frozen=True, slots=True)
class ParsedMediaURL:
    """Validated media URL mapped to a supported platform."""

    platform: Platform
    original_url: str
    normalized_url: str
    host: str
    media_id: str | None
    is_short: bool = False
    requires_redirect_resolution: bool = False


class URLValidationError(ValueError):
    """Raised when a user-supplied URL is unsupported or fails safety checks."""


def extract_first_url(text: str) -> str | None:
    """Extract the first http(s) URL from a Telegram message, stripping trailing punctuation."""
    if not text:
        return None
    match = URL_EXTRACT_RE.search(text.strip())
    if not match:
        return None
    return match.group(0).rstrip(".,);!?]}>")


def _is_ip_literal(hostname: str) -> bool:
    try:
        ipaddress.ip_address(hostname.strip("[]"))
        return True
    except ValueError:
        return False


def is_public_ip(ip_str: str) -> bool:
    """Return True only when an IP address is strictly globally routable."""
    try:
        addr = ipaddress.ip_address(ip_str.strip("[]"))
    except ValueError:
        return False

    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped

    return (
        addr.is_global
        and not addr.is_private
        and not addr.is_loopback
        and not addr.is_link_local
        and not addr.is_multicast
        and not addr.is_reserved
        and not addr.is_unspecified
    )


def validate_media_url(raw_url: str) -> ParsedMediaURL:
    """Validate and classify a public YouTube or TikTok URL.

    Blocks non-HTTP(S) schemes, embedded credentials, custom ports, raw IP literals,
    control characters, playlists-only URLs, and non-allowlisted hostnames.
    """
    if not raw_url or not isinstance(raw_url, str):
        raise URLValidationError("Please send a valid TikTok or YouTube link.")

    candidate = raw_url.strip()
    if len(candidate) > MAX_URL_LENGTH:
        raise URLValidationError("The link is too long. Please send a direct video URL.")
    if CONTROL_CHARS_RE.search(candidate) or any(ch.isspace() for ch in candidate):
        raise URLValidationError("The link contains invalid characters.")

    try:
        parsed = urlsplit(candidate)
    except ValueError as exc:
        raise URLValidationError("Could not parse the link. Please check and try again.") from exc

    scheme = parsed.scheme.lower()
    if scheme not in {"http", "https"}:
        raise URLValidationError("Only http:// and https:// links are supported.")
    if parsed.username is not None or parsed.password is not None:
        raise URLValidationError("Links containing credentials are not permitted.")

    try:
        port = parsed.port
    except ValueError as exc:
        raise URLValidationError("The link contains an invalid port.") from exc

    if port is not None and not ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
        raise URLValidationError("Custom ports are not permitted.")

    hostname = (parsed.hostname or "").lower().rstrip(".")
    if not hostname or _is_ip_literal(hostname):
        raise URLValidationError("Please send a standard youtube.com, youtu.be, or tiktok.com link.")

    if hostname in YOUTUBE_HOSTS:
        return _parse_youtube_url(candidate, hostname, parsed.path, parsed.query)
    if hostname in TIKTOK_HOSTS:
        return _parse_tiktok_url(candidate, hostname, parsed.path)

    raise URLValidationError(
        "Unsupported website. Only public TikTok and YouTube (including Shorts) links are supported."
    )


def _parse_youtube_url(original: str, host: str, path: str, query: str) -> ParsedMediaURL:
    clean_path = path.rstrip("/")
    video_id: str | None = None
    is_short = False

    if host == "youtu.be":
        segment = clean_path.lstrip("/").split("/", 1)[0]
        if YOUTUBE_ID_RE.match(segment):
            video_id = segment
    elif clean_path == "/watch":
        params = parse_qs(query, keep_blank_values=False)
        v_values = params.get("v", [])
        if v_values and YOUTUBE_ID_RE.match(v_values[0]):
            video_id = v_values[0]
    elif clean_path.startswith("/shorts/"):
        segment = clean_path[len("/shorts/") :].split("/", 1)[0]
        if YOUTUBE_ID_RE.match(segment):
            video_id = segment
            is_short = True
    elif clean_path.startswith("/embed/"):
        segment = clean_path[len("/embed/") :].split("/", 1)[0]
        if YOUTUBE_ID_RE.match(segment):
            video_id = segment
    elif clean_path.startswith("/live/"):
        segment = clean_path[len("/live/") :].split("/", 1)[0]
        if YOUTUBE_ID_RE.match(segment):
            video_id = segment

    if not video_id:
        raise URLValidationError(
            "Please send a direct YouTube video or Shorts link (playlists and channels are not supported)."
        )

    normalized = (
        f"https://www.youtube.com/shorts/{video_id}"
        if is_short
        else f"https://www.youtube.com/watch?v={video_id}"
    )
    return ParsedMediaURL(
        platform=Platform.YOUTUBE,
        original_url=original,
        normalized_url=normalized,
        host=host,
        media_id=video_id,
        is_short=is_short,
        requires_redirect_resolution=False,
    )


def _parse_tiktok_url(original: str, host: str, path: str) -> ParsedMediaURL:
    if host in TIKTOK_SHORT_HOSTS:
        short_match = TIKTOK_SHORT_PATH_RE.match(path)
        if not short_match:
            raise URLValidationError("Please send a valid TikTok share link.")
        code = short_match.group(1)
        return ParsedMediaURL(
            platform=Platform.TIKTOK,
            original_url=original,
            normalized_url=f"https://{host}/{code}/",
            host=host,
            media_id=code,
            is_short=True,
            requires_redirect_resolution=True,
        )

    video_match = TIKTOK_VIDEO_PATH_RE.match(path)
    if video_match:
        video_id = video_match.group(1)
        clean_path = path.rstrip("/")
        return ParsedMediaURL(
            platform=Platform.TIKTOK,
            original_url=original,
            normalized_url=f"https://www.tiktok.com{clean_path}",
            host=host,
            media_id=video_id,
            is_short=False,
            requires_redirect_resolution=False,
        )

    alt_match = TIKTOK_ALT_PATH_RE.match(path)
    if alt_match:
        short_code = alt_match.group(1)
        video_id = alt_match.group(2)
        if short_code:
            return ParsedMediaURL(
                platform=Platform.TIKTOK,
                original_url=original,
                normalized_url=f"https://www.tiktok.com/t/{short_code}/",
                host=host,
                media_id=short_code,
                is_short=True,
                requires_redirect_resolution=True,
            )
        return ParsedMediaURL(
            platform=Platform.TIKTOK,
            original_url=original,
            normalized_url=f"https://www.tiktok.com/v/{video_id}.html",
            host=host,
            media_id=video_id,
            is_short=False,
            requires_redirect_resolution=True,
        )

    raise URLValidationError("Please send a direct TikTok video link (e.g. tiktok.com/@user/video/... or vm.tiktok.com/...).")


async def verify_host_resolves_public(hostname: str) -> None:
    """Resolve a hostname asynchronously and confirm every address is globally routable."""
    loop = asyncio.get_running_loop()
    try:
        infos = await loop.getaddrinfo(hostname, 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise URLValidationError("Could not resolve the target host. Please try again later.") from exc

    if not infos:
        raise URLValidationError("Could not resolve the target host.")

    for info in infos:
        sockaddr = info[4]
        if not sockaddr:
            continue
        ip_str = str(sockaddr[0])
        if not is_public_ip(ip_str):
            raise URLValidationError("Target host resolved to a restricted network address.")


def is_safe_thumbnail_url(url: str | None) -> bool:
    """Verify a thumbnail URL uses HTTPS/HTTP with a public CDN hostname (no IP literals)."""
    if not url or not isinstance(url, str) or len(url) > MAX_URL_LENGTH:
        return False
    try:
        parsed = urlsplit(url.strip())
    except ValueError:
        return False
    if parsed.scheme.lower() not in {"https", "http"}:
        return False
    if parsed.username is not None or parsed.password is not None:
        return False
    host = (parsed.hostname or "").lower().rstrip(".")
    if not host or _is_ip_literal(host):
        return False
    allowed_suffixes = (
        ".ytimg.com",
        ".ggpht.com",
        ".googleusercontent.com",
        ".tiktokcdn.com",
        ".tiktokcdn-us.com",
        ".tiktokcdn-eu.com",
        ".musical.ly",
        ".byteoversea.com",
    )
    return host.endswith(allowed_suffixes)
