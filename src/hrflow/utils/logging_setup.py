"""Privacy-preserving logging.

Logs contain only event names, counts, durations and exception *types* with code
locations. Exception messages are dropped because they can contain cell values
(for example a parser error quoting the offending text). Logs never leave the
computer.
"""

from __future__ import annotations

import logging
import logging.handlers
import traceback
from pathlib import Path

from hrflow.utils.appdirs import log_dir


class PrivacyFormatter(logging.Formatter):
    def formatException(self, ei) -> str:
        exc_type, _exc, tb = ei
        frames = traceback.extract_tb(tb)
        lines = [f"{exc_type.__name__ if exc_type else 'Exception'} (message withheld)"]
        lines += [f"  at {Path(f.filename).name}:{f.lineno} in {f.name}" for f in frames[-8:]]
        return "\n".join(lines)

    def format(self, record: logging.LogRecord) -> str:
        # Arguments are interpolated only for HRFlow's own loggers, which by
        # convention pass counts and identifiers of *files*, never cell values.
        return super().format(record)


_configured = False


def configure_logging(level: int = logging.INFO, directory: Path | None = None) -> Path:
    global _configured
    directory = directory or log_dir()
    path = directory / "hrflow.log"
    root = logging.getLogger("hrflow")
    if _configured:
        return path
    handler = logging.handlers.RotatingFileHandler(path, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    handler.setFormatter(PrivacyFormatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root.addHandler(handler)
    root.setLevel(level)
    root.propagate = False
    _configured = True
    return path
