from __future__ import annotations

import logging
import os
import sys


def setup_logging(level: str = "INFO") -> None:
    """Configure root logger.

    Under systemd journald gives us level + message; on a TTY we want
    timestamps too.
    """
    fmt = "%(asctime)s %(levelname)s %(name)s: %(message)s"
    if os.environ.get("INVOCATION_ID"):
        fmt = "%(levelname)s %(name)s: %(message)s"

    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format=fmt,
        stream=sys.stderr,
        force=True,
    )
    logging.getLogger("faster_whisper").setLevel(logging.WARNING)
    logging.getLogger("openwakeword").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
