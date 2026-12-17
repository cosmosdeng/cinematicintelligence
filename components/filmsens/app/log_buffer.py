"""In-memory runtime log ring for the on-page FilmSens Console.

Captures application warnings/errors and the uvicorn error/startup logger.
Access logs are intentionally not duplicated here: the browser Console already
records each fetch call/response, and polling /logs itself would otherwise spam it.
"""

from __future__ import annotations

import logging
import threading
from collections import deque
from datetime import datetime, timezone
from typing import Any


def _iso_utc(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat(timespec="milliseconds")


class RingLogHandler(logging.Handler):
    def __init__(self, max_records: int = 800):
        super().__init__(level=logging.INFO)
        self._records: deque[dict[str, Any]] = deque(maxlen=max_records)
        self._seq = 0
        self._lock = threading.Lock()
        self.setFormatter(logging.Formatter("%(message)s"))

    def emit(self, record: logging.LogRecord) -> None:
        try:
            message = self.format(record)
            # Windows asyncio logs a full traceback when a browser tab is closed
            # or refreshed mid-request; it is a client disconnect, not an app error.
            if record.name == "asyncio" and "_ProactorBasePipeTransport._call_connection_lost" in message:
                return
            if len(message) > 12000:
                message = message[:12000] + "\n…（日志已截断）"
            entry = {
                "seq": 0,
                "timestamp": _iso_utc(record.created),
                "level": record.levelname,
                "logger": record.name,
                "message": message,
            }
            with self._lock:
                self._seq += 1
                entry["seq"] = self._seq
                self._records.append(entry)
        except Exception:
            self.handleError(record)

    def since(self, after: int = 0, limit: int = 300) -> dict[str, Any]:
        with self._lock:
            latest = self._seq
            if after > latest:
                after = 0  # process restarted; client's cursor belongs to old ring
            selected = [dict(item) for item in self._records if item["seq"] > after]
        if len(selected) > limit:
            selected = selected[-limit:]
        return {"logs": selected, "latest": latest}


LOG_RING = RingLogHandler()


def install_log_buffer() -> None:
    """Idempotently attach the ring handler to root and uvicorn.error loggers."""
    logging.getLogger("filmsens.tasks").setLevel(logging.INFO)
    for name in ("", "uvicorn.error"):
        logger = logging.getLogger(name)
        if not any(getattr(handler, "_filmsens_console", False) for handler in logger.handlers):
            LOG_RING._filmsens_console = True
            logger.addHandler(LOG_RING)
