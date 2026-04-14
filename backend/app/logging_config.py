"""Logging configuration for Birdollect backend.

Sets up structured logging with:
- Console output (INFO+)
- Rotating file handlers per level in backend/logs/
- Suppressed sqlalchemy.engine INFO noise
- Enhanced card_art logging for AI render monitoring
"""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOG_DIR = Path(__file__).parent.parent / "logs"

_FORMAT = "%(asctime)s [%(levelname)s] %(name)s (%(filename)s:%(lineno)d): %(message)s"
_CONSOLE_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"


def setup_logging(*, debug: bool = False) -> None:
    """Configure application logging.

    Args:
        debug: If True, console handler outputs DEBUG level.
    """
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    root = logging.getLogger()
    root.setLevel(logging.DEBUG)

    # Remove default handlers (uvicorn may add its own)
    # We keep uvicorn's handlers and add ours
    fmt = logging.Formatter(_FORMAT)
    console_fmt = logging.Formatter(_CONSOLE_FORMAT, datefmt="%H:%M:%S")

    # ── Console handler ──
    console = logging.StreamHandler()
    console.setLevel(logging.DEBUG if debug else logging.INFO)
    console.setFormatter(console_fmt)
    root.addHandler(console)

    # ── Rotating file handlers per level ──
    _file_levels: list[tuple[int, str]] = [
        (logging.DEBUG, "debug.log"),
        (logging.INFO, "info.log"),
        (logging.WARNING, "warning.log"),
        (logging.ERROR, "error.log"),
    ]
    for level, filename in _file_levels:
        handler = RotatingFileHandler(
            LOG_DIR / filename,
            maxBytes=10 * 1024 * 1024,  # 10 MB
            backupCount=5,
            encoding="utf-8",
        )
        handler.setLevel(level)
        handler.setFormatter(fmt)
        root.addHandler(handler)

    # ── Suppress noisy loggers ──
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.pool").setLevel(logging.WARNING)

    # ── Ensure AI render logs are captured at DEBUG ──
    logging.getLogger("app.services.card_art").setLevel(logging.DEBUG)
    logging.getLogger("httpx").setLevel(logging.WARNING)

    logging.info("Logging configured → %s", LOG_DIR)
