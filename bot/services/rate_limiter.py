"""Per-user sliding-window cooldown rate limiter with bounded memory."""

from __future__ import annotations

import time


class RateLimiter:
    """Enforce a minimum interval between download requests per user."""

    def __init__(self, cooldown_seconds: int = 8, max_entries: int = 10_000) -> None:
        self.cooldown_seconds = max(1, int(cooldown_seconds))
        self.max_entries = max(100, int(max_entries))
        self._last_request: dict[int, float] = {}

    def check(self, user_id: int, *, record_if_allowed: bool = True, now: float | None = None) -> float:
        """Return remaining cooldown seconds (``0.0`` if the request is permitted)."""
        current = time.monotonic() if now is None else now
        last = self._last_request.get(user_id)
        if last is not None:
            elapsed = current - last
            if elapsed < self.cooldown_seconds:
                return round(self.cooldown_seconds - elapsed, 1)

        if record_if_allowed:
            self._prune(current)
            self._last_request[user_id] = current
        return 0.0

    def reset(self, user_id: int) -> None:
        """Clear a user's cooldown (e.g. if their request failed early validation)."""
        self._last_request.pop(user_id, None)

    def _prune(self, current: float) -> None:
        if len(self._last_request) < self.max_entries:
            return
        cutoff = current - self.cooldown_seconds
        expired = [uid for uid, ts in self._last_request.items() if ts <= cutoff]
        for uid in expired:
            self._last_request.pop(uid, None)
        while len(self._last_request) >= self.max_entries:
            oldest_uid = min(self._last_request, key=self._last_request.__getitem__)
            self._last_request.pop(oldest_uid, None)
