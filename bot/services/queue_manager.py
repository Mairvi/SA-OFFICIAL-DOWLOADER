"""Async concurrency control, pending selection store, and per-user cancellation."""

from __future__ import annotations

import asyncio
import secrets
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class ActiveJob:
    """Tracks a single queued or running download belonging to one user."""

    user_id: int
    cancel_event: threading.Event = field(default_factory=threading.Event)
    task: asyncio.Task[Any] | None = None
    state: str = "queued"  # queued | running
    created_at: float = field(default_factory=time.monotonic)


class DownloadQueueManager:
    """Manage concurrent download slots, queue capacity, and user-initiated cancellation."""

    def __init__(self, max_concurrent: int = 3, max_queue_size: int = 15) -> None:
        self.max_concurrent = max(1, int(max_concurrent))
        self.max_queue_size = max(1, int(max_queue_size))
        self._semaphore = asyncio.Semaphore(self.max_concurrent)
        self._jobs: dict[int, ActiveJob] = {}
        self._running_count = 0
        self._waiting_count = 0

    @property
    def active_count(self) -> int:
        return self._running_count

    @property
    def queued_count(self) -> int:
        return self._waiting_count

    def has_job(self, user_id: int) -> bool:
        return user_id in self._jobs

    def get_job(self, user_id: int) -> ActiveJob | None:
        return self._jobs.get(user_id)

    def register_job(self, user_id: int) -> tuple[ActiveJob | None, str | None]:
        """Reserve a per-user job slot. Returns ``(job, None)`` or ``(None, error_message)``."""
        if user_id in self._jobs:
            return None, "You already have an active or queued download. Send /cancel to stop it first."
        if self._waiting_count >= self.max_queue_size:
            return None, "The download queue is currently full. Please wait a moment and try again."
        job = ActiveJob(user_id=user_id, task=asyncio.current_task())
        self._jobs[user_id] = job
        return job, None

    async def acquire_slot(self, job: ActiveJob) -> bool:
        """Wait for a worker slot. Returns ``False`` if cancelled while queued."""
        if job.cancel_event.is_set():
            return False

        self._waiting_count += 1
        try:
            await self._semaphore.acquire()
        finally:
            self._waiting_count = max(0, self._waiting_count - 1)

        if job.cancel_event.is_set():
            self._semaphore.release()
            return False

        job.state = "running"
        self._running_count += 1
        return True

    def release_slot(self, job: ActiveJob) -> None:
        """Release a previously acquired running worker slot."""
        if job.state == "running":
            job.state = "finished"
            self._running_count = max(0, self._running_count - 1)
            self._semaphore.release()

    def unregister_job(self, user_id: int, job: ActiveJob) -> None:
        """Remove a finished or failed job from tracking."""
        self.release_slot(job)
        current = self._jobs.get(user_id)
        if current is job:
            self._jobs.pop(user_id, None)

    def cancel_user_job(self, user_id: int) -> bool:
        """Signal cancellation for a user's queued or active download."""
        job = self._jobs.get(user_id)
        if job is None:
            return False
        job.cancel_event.set()
        if job.task is not None and not job.task.done() and job.state == "queued":
            job.task.cancel()
        return True

    def cancel_all(self) -> None:
        """Signal cancellation for all tracked jobs during bot shutdown."""
        for uid in list(self._jobs.keys()):
            self.cancel_user_job(uid)


@dataclass(slots=True)
class PendingEntry:
    """Short-lived record tying an inline keyboard token to its owner and media info."""

    token: str
    user_id: int
    payload: Any
    expires_at: float


class PendingRequestStore:
    """TTL-bounded store keeping callback_data tiny and bound to the requesting user."""

    def __init__(self, ttl_seconds: int = 600, max_entries: int = 2000) -> None:
        self.ttl_seconds = max(30, int(ttl_seconds))
        self.max_entries = max(50, int(max_entries))
        self._items: OrderedDict[str, PendingEntry] = OrderedDict()

    def put(self, user_id: int, payload: Any, *, now: float | None = None) -> str:
        current = time.monotonic() if now is None else now
        self._prune(current)
        token = secrets.token_urlsafe(8)
        self._items[token] = PendingEntry(
            token=token,
            user_id=user_id,
            payload=payload,
            expires_at=current + self.ttl_seconds,
        )
        return token

    def get(self, token: str, *, user_id: int, consume: bool = False, now: float | None = None) -> tuple[Any | None, str]:
        """Retrieve a payload if present, unexpired, and owned by ``user_id``.

        Returns ``(payload, status)`` where status is one of ``ok``, ``expired``, ``forbidden``.
        """
        current = time.monotonic() if now is None else now
        entry = self._items.get(token)
        if entry is None:
            return None, "expired"
        if entry.expires_at <= current:
            self._items.pop(token, None)
            return None, "expired"
        if entry.user_id != user_id:
            return None, "forbidden"
        if consume:
            self._items.pop(token, None)
        else:
            self._items.move_to_end(token)
        return entry.payload, "ok"

    def delete(self, token: str, *, user_id: int) -> bool:
        entry = self._items.get(token)
        if entry is None or entry.user_id != user_id:
            return False
        self._items.pop(token, None)
        return True

    def _prune(self, current: float) -> None:
        expired_keys = [key for key, item in self._items.items() if item.expires_at <= current]
        for key in expired_keys:
            self._items.pop(key, None)
        while len(self._items) >= self.max_entries:
            self._items.popitem(last=False)
