"""Logging configuration with automatic Telegram bot token redaction."""

from __future__ import annotations

import logging
import re
import sys

TELEGRAM_TOKEN_RE = re.compile(r"(bot)?\d{6,15}:[A-Za-z0-9_-]{10,}")


class TokenRedactionFilter(logging.Filter):
    """Scrub bot tokens from log messages, formatting arguments, and tracebacks."""

    def __init__(self, secret_token: str = "") -> None:
        super().__init__()
        self._secret_token = secret_token.strip()

    def _redact(self, text: str) -> str:
        masked = text
        if self._secret_token:
            masked = masked.replace(self._secret_token, "[REDACTED_TOKEN]")
        return TELEGRAM_TOKEN_RE.sub(
            lambda match: f"{match.group(1) or ''}[REDACTED_TOKEN]",
            masked,
        )

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            rendered = record.getMessage()
            record.msg = self._redact(rendered)
            record.args = None
            if record.exc_text:
                record.exc_text = self._redact(record.exc_text)
        except Exception:
            record.msg = self._redact(str(record.msg))
            record.args = None
        return True


def configure_logging(level: str = "INFO", secret_token: str = "") -> None:
    """Configure structured root logging with secret redaction attached."""
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        logging.Formatter(
            fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )
    handler.addFilter(TokenRedactionFilter(secret_token=secret_token))

    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(numeric_level)
    root.addHandler(handler)

    # Keep third-party HTTP chatter concise unless debugging.
    if numeric_level > logging.DEBUG:
        logging.getLogger("aiohttp.access").setLevel(logging.WARNING)
        logging.getLogger("aiosqlite").setLevel(logging.WARNING)
