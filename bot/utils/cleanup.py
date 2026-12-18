"""Confined temporary directory creation and automatic file cleanup."""

from __future__ import annotations

import logging
import os
import shutil
import time
import uuid
from pathlib import Path

logger = logging.getLogger(__name__)


def ensure_within_directory(base_dir: Path, target_path: Path) -> Path:
    """Resolve and confirm ``target_path`` stays strictly inside ``base_dir``."""
    resolved_base = base_dir.resolve()
    resolved_target = target_path.resolve()
    base_prefix = str(resolved_base)
    if not base_prefix.endswith(os.sep):
        base_prefix += os.sep
    if not str(resolved_target).startswith(base_prefix):
        raise ValueError("Resolved path escapes the allowed base directory.")
    return resolved_target


def create_job_directory(download_root: Path) -> Path:
    """Create an isolated per-download directory named with a random UUID."""
    root = download_root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    job_dir = ensure_within_directory(root, root / uuid.uuid4().hex)
    job_dir.mkdir(parents=True, exist_ok=False)
    return job_dir


def cleanup_job_directory(download_root: Path, job_dir: Path | None) -> None:
    """Safely delete an isolated download job directory."""
    if job_dir is None:
        return
    try:
        confined = ensure_within_directory(download_root, job_dir)
    except ValueError:
        logger.warning("Refused to delete path outside download root.")
        return

    if confined.exists():
        try:
            shutil.rmtree(confined)
        except OSError as exc:
            logger.warning("Failed to remove temporary directory %s: %s", confined.name, exc)


def cleanup_stale_directories(download_root: Path, max_age_seconds: int = 1800) -> int:
    """Remove orphaned temporary files/directories older than ``max_age_seconds``."""
    root = download_root.resolve()
    if not root.is_dir():
        return 0

    now = time.time()
    removed = 0
    for entry in root.iterdir():
        try:
            confined = ensure_within_directory(root, entry)
            mtime = confined.stat().st_mtime
            if (now - mtime) < max_age_seconds:
                continue
            if confined.is_dir() and not confined.is_symlink():
                shutil.rmtree(confined)
            else:
                confined.unlink(missing_ok=True)
            removed += 1
        except (OSError, ValueError) as exc:
            logger.warning("Could not prune stale entry %s: %s", entry.name, exc)
    return removed
