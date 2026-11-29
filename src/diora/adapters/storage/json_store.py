"""Atomic, forgiving JSON storage.

Writes go to a temporary file then replace the target, so a crash mid-write
never leaves a half-written settings or history file. A corrupted file is
renamed to ``*.broken`` instead of crashing the app.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class JsonStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def read(self, default: Any = None) -> Any:
        if not self.path.is_file():
            return default
        try:
            with self.path.open("r", encoding="utf-8") as handle:
                return json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            logger.error("Cannot read %s: %s", self.path, exc)
            self._quarantine()
            return default

    def write(self, data: Any) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=str(self.path.parent), prefix=".diora-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
            os.replace(tmp_name, self.path)
        except OSError as exc:
            logger.error("Cannot write %s: %s", self.path, exc)
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise

    def _quarantine(self) -> None:
        try:
            self.path.replace(self.path.with_suffix(self.path.suffix + ".broken"))
        except OSError:
            pass
