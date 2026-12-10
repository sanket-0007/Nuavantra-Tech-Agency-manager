"""Own-request counters for the platform dashboard (§17.5).

Every API request is counted in-process; a background flusher writes the
buffered deltas to `platformUsage/{YYYY-MM-DD}` once a minute (never one
write per request — that would burn the quota we are measuring).

Estimation model (documented, conservative):
  apiRequests     — exact (one per HTTP request to the API)
  estimatedReads  — apiRequests × 4 (user doc + agency doc + handler read + margin)
  estimatedWrites — apiRequests × 1 (most mutating handlers write ≥1 doc)

These are estimates for the free-plan warning light, not GCP billing data.
"""

from __future__ import annotations

import asyncio
import threading
from datetime import UTC, datetime
from typing import Any

from app.core.logging import get_logger

logger = get_logger("nuavan.usage")

READS_PER_REQUEST = 4
WRITES_PER_REQUEST = 1
FLUSH_INTERVAL_SECONDS = 60.0

_lock = threading.Lock()
_pending = {"requests": 0, "reads": 0, "writes": 0}
_flush_task: asyncio.Task | None = None


def record_request() -> None:
    """Buffer one API request (cheap, thread-safe, no I/O)."""
    with _lock:
        _pending["requests"] += 1
        _pending["reads"] += READS_PER_REQUEST
        _pending["writes"] += WRITES_PER_REQUEST


def drain_pending() -> dict[str, int]:
    """Swap out the buffered deltas (used by the flusher and tests)."""
    with _lock:
        snapshot = dict(_pending)
        for key in _pending:
            _pending[key] = 0
    return snapshot


def pending_snapshot() -> dict[str, int]:
    with _lock:
        return dict(_pending)


async def flush_once(platform_repo: Any) -> dict[str, int] | None:
    """Write buffered deltas to Firestore; no-op when nothing is pending."""
    delta = drain_pending()
    if delta["requests"] <= 0:
        return None
    today = datetime.now(UTC).strftime("%Y-%m-%d")
    try:
        await asyncio.to_thread(
            platform_repo.bump_usage,
            today,
            requests=delta["requests"],
            reads=delta["reads"],
            writes=delta["writes"],
        )
    except Exception:  # pragma: no cover - never break serving on flush failure
        logger.warning("usage_flush_failed", extra={"extra_fields": dict(delta)})
        # put the deltas back so the next flush retries them
        with _lock:
            for key in _pending:
                _pending[key] += delta[key]
        return None
    return delta


async def start_flusher(repo_factory: Any) -> None:
    """Run the periodic flusher until the app shuts down.

    `repo_factory` is called lazily on the first flush so app startup never
    constructs a Firestore client (dev boxes without credentials still boot).
    """
    global _flush_task

    async def _loop() -> None:
        repo = None
        while True:
            await asyncio.sleep(FLUSH_INTERVAL_SECONDS)
            if repo is None:
                try:
                    repo = repo_factory()
                except Exception:  # pragma: no cover - no credentials locally
                    logger.warning("usage_repo_unavailable")
                    continue
            await flush_once(repo)

    _flush_task = asyncio.create_task(_loop())


async def stop_flusher() -> None:
    """Flush remaining counters and cancel the loop (shutdown hook)."""
    global _flush_task
    if _flush_task is not None:
        _flush_task.cancel()
        try:
            await _flush_task
        except asyncio.CancelledError:
            pass
        _flush_task = None
