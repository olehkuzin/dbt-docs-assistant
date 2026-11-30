"""Nonblocking process locks and cooperative operation deadlines (POSIX)."""

from __future__ import annotations

import fcntl
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path


class BusyError(RuntimeError):
    """Capacity or writer lock is already occupied."""


_deadline: ContextVar[float | None] = ContextVar("operation_deadline", default=None)


@contextmanager
def deadline(seconds: float) -> Iterator[None]:
    token = _deadline.set(time.monotonic() + seconds)
    try:
        yield
    finally:
        _deadline.reset(token)


def remaining_seconds() -> float:
    end = _deadline.get()
    remaining = 60.0 if end is None else end - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("operation deadline exceeded")
    return min(remaining, 60.0)


@contextmanager
def process_lock(path: Path) -> Iterator[None]:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as fh:
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise BusyError("another process is updating this index") from exc
        try:
            yield
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
