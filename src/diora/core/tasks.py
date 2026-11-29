"""Background work without freezing the UI.

Every slow call (a yt-dlp search takes one or two seconds, resolving a stream
takes as long) goes through a small thread pool. Tk stays responsive because
only the main thread touches widgets.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any

logger = logging.getLogger(__name__)


class TaskRunner:
    def __init__(self, max_workers: int = 3, name: str = "diora-worker") -> None:
        # Two to three workers are enough: search, stream resolution and the
        # rare cookie import. More would just cost memory.
        self._pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix=name)

    def submit(self, fn: Callable[..., Any], *args: Any, name: str = "task", **kwargs: Any) -> Future:
        def guarded() -> Any:
            try:
                return fn(*args, **kwargs)
            except Exception:  # noqa: BLE001 - safety net, services log their own errors
                logger.exception("Background task %r crashed", name)
                return None

        return self._pool.submit(guarded)

    def shutdown(self, wait: bool = False) -> None:
        self._pool.shutdown(wait=wait, cancel_futures=True)
