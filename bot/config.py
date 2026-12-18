"""Application configuration for SAHIL OFFICIAL DOWNLOADER."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - allows stdlib-only unit testing

    def load_dotenv(*_args: object, **_kwargs: object) -> bool:
        return False


BOT_TOKEN_PATTERN = re.compile(r"^\d{6,15}:[A-Za-z0-9_-]{20,}$")
STANDARD_TELEGRAM_LIMIT_MB = 49
LOCAL_TELEGRAM_LIMIT_MB = 2000


class ConfigError(ValueError):
    """Raised when required environment configuration is missing or invalid."""


def _clean_secret(value: str | None) -> str:
    """Strip accidental whitespace and wrapping quotes from environment values."""
    if not value:
        return ""
    cleaned = value.strip()
    if len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in {"'", '"'}:
        cleaned = cleaned[1:-1].strip()
    return cleaned


def _parse_int_env(name: str, default: int, *, minimum: int, maximum: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        parsed = int(raw.strip())
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer.") from exc
    if parsed < minimum or parsed > maximum:
        raise ConfigError(f"{name} must be between {minimum} and {maximum}.")
    return parsed


def _parse_admin_ids(raw: str | None) -> frozenset[int]:
    if raw is None or not raw.strip():
        return frozenset({7666927782})
    ids: set[int] = set()
    for part in raw.split(","):
        token = part.strip()
        if not token:
            continue
        if not token.isdigit():
            raise ConfigError("ADMIN_IDS must contain comma-separated numeric Telegram IDs.")
        ids.add(int(token))
    if not ids:
        raise ConfigError("ADMIN_IDS must contain at least one numeric Telegram user ID.")
    return frozenset(ids)


def _parse_admin_usernames(raw: str | None) -> frozenset[str]:
    if raw is None:
        return frozenset({"sahilmairvi"})
    usernames: set[str] = set()
    for part in raw.split(","):
        handle = part.strip().lstrip("@").lower()
        if handle:
            usernames.add(handle)
    return frozenset(usernames)


def _validate_local_api_url(raw: str | None) -> str | None:
    cleaned = _clean_secret(raw)
    if not cleaned:
        return None
    parsed = urlsplit(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ConfigError("LOCAL_BOT_API_URL must be a valid http:// or https:// URL.")
    return cleaned.rstrip("/")


@dataclass(frozen=True, slots=True)
class Settings:
    """Immutable runtime settings loaded from environment variables."""

    bot_token: str
    admin_ids: frozenset[int]
    admin_usernames: frozenset[str]
    bot_name: str
    developer_handle: str
    support_handle: str
    database_path: Path
    download_dir: Path
    max_file_size_mb: int
    max_duration_seconds: int
    max_concurrent_downloads: int
    max_queue_size: int
    rate_limit_seconds: int
    pending_url_ttl_seconds: int
    stale_temp_age_seconds: int
    local_bot_api_url: str | None
    log_level: str

    @property
    def max_file_size_bytes(self) -> int:
        return self.max_file_size_mb * 1024 * 1024

    def is_admin(self, user_id: int | None, username: str | None = None) -> bool:
        """Return True only when the Telegram account matches strict admin policy.

        Numeric Telegram user ID is always required (usernames are mutable on Telegram
        and are never accepted by themselves). When ``admin_usernames`` is non-empty,
        the caller's active username must also match (case-insensitive, without ``@``).
        """
        if user_id is None or user_id not in self.admin_ids:
            return False
        if not self.admin_usernames:
            return True
        if not username:
            return False
        return username.strip().lstrip("@").lower() in self.admin_usernames


def load_settings(env_file: str | Path | None = None, *, require_token: bool = True) -> Settings:
    """Load and validate application configuration from environment variables."""
    if env_file is not None:
        load_dotenv(dotenv_path=env_file, override=False)
    else:
        default_env = Path(__file__).resolve().parent / ".env"
        if default_env.is_file():
            load_dotenv(dotenv_path=default_env, override=False)

    bot_token = _clean_secret(os.getenv("BOT_TOKEN"))
    if require_token:
        if not bot_token:
            raise ConfigError(
                "BOT_TOKEN is missing. Create a .env file (copied from .env.example) "
                "and set BOT_TOKEN to a valid token from @BotFather."
            )
        if not BOT_TOKEN_PATTERN.match(bot_token):
            raise ConfigError(
                "BOT_TOKEN format is invalid. Expected the '<digits>:<secret>' format from @BotFather."
            )

    local_api_url = _validate_local_api_url(os.getenv("LOCAL_BOT_API_URL"))
    size_ceiling = LOCAL_TELEGRAM_LIMIT_MB if local_api_url else STANDARD_TELEGRAM_LIMIT_MB
    default_size = 500 if local_api_url else STANDARD_TELEGRAM_LIMIT_MB

    requested_size = _parse_int_env(
        "MAX_FILE_SIZE_MB", default_size, minimum=5, maximum=LOCAL_TELEGRAM_LIMIT_MB
    )
    max_file_size_mb = min(requested_size, size_ceiling)

    base_dir = Path(__file__).resolve().parent
    db_raw = (os.getenv("DATABASE_PATH") or "./data/bot_data.db").strip()
    dl_raw = (os.getenv("DOWNLOAD_DIR") or "./tmp_downloads").strip()

    db_path = Path(db_raw)
    if not db_path.is_absolute():
        db_path = (base_dir / db_path).resolve()
    else:
        db_path = db_path.resolve()

    dl_path = Path(dl_raw)
    if not dl_path.is_absolute():
        dl_path = (base_dir / dl_path).resolve()
    else:
        dl_path = dl_path.resolve()

    log_level = (os.getenv("LOG_LEVEL") or "INFO").strip().upper()
    if log_level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
        log_level = "INFO"

    return Settings(
        bot_token=bot_token,
        admin_ids=_parse_admin_ids(os.getenv("ADMIN_IDS")),
        admin_usernames=_parse_admin_usernames(os.getenv("ADMIN_USERNAMES")),
        bot_name=(os.getenv("BOT_NAME") or "SAHIL OFFICIAL DOWNLOADER").strip(),
        developer_handle=(os.getenv("DEVELOPER_HANDLE") or "@sahilmairvi").strip(),
        support_handle=(os.getenv("SUPPORT_HANDLE") or "@sahilmairvi").strip(),
        database_path=db_path,
        download_dir=dl_path,
        max_file_size_mb=max_file_size_mb,
        max_duration_seconds=_parse_int_env("MAX_DURATION_SECONDS", 3600, minimum=60, maximum=14400),
        max_concurrent_downloads=_parse_int_env("MAX_CONCURRENT_DOWNLOADS", 3, minimum=1, maximum=10),
        max_queue_size=_parse_int_env("MAX_QUEUE_SIZE", 15, minimum=1, maximum=100),
        rate_limit_seconds=_parse_int_env("RATE_LIMIT_SECONDS", 8, minimum=1, maximum=300),
        pending_url_ttl_seconds=_parse_int_env("PENDING_URL_TTL_SECONDS", 600, minimum=60, maximum=3600),
        stale_temp_age_seconds=_parse_int_env("STALE_TEMP_AGE_SECONDS", 1800, minimum=300, maximum=86400),
        local_bot_api_url=local_api_url,
        log_level=log_level,
    )
