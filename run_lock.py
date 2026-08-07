"""Cross-request lock for scraper and discovery jobs."""

from __future__ import annotations

import os
import threading
from contextlib import contextmanager
from pathlib import Path

try:  # Unix is the deployment target; keep imports safe on other platforms.
    import fcntl
except ImportError:  # pragma: no cover - Windows fallback
    fcntl = None


class JobAlreadyRunning(RuntimeError):
    """Raised when another scraper job currently owns the lock."""


_thread_lock = threading.Lock()


def _lock_path() -> Path:
    configured = os.getenv("EVENT_HUNTER_LOCK_PATH", "").strip()
    if configured:
        return Path(configured).expanduser()
    db_path = Path(
        os.getenv("EVENT_HUNTER_DB_PATH", str(Path(__file__).resolve().parent / "db" / "conferences.db"))
    ).expanduser()
    return db_path.with_name(f"{db_path.name}.lock")


@contextmanager
def acquire_run_lock():
    """Acquire a process- and host-level non-blocking lock."""

    if not _thread_lock.acquire(blocking=False):
        raise JobAlreadyRunning("Another scraper job is already running")

    lock_file = None
    try:
        path = _lock_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        lock_file = path.open("a+")
        if fcntl is not None:
            try:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise JobAlreadyRunning("Another scraper job is already running") from exc
        yield
    finally:
        if lock_file is not None:
            if fcntl is not None:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
            lock_file.close()
        _thread_lock.release()
