"""Shared tick timing state for frontend countdown UI."""

from datetime import UTC, datetime, timedelta

_next_tick_at: datetime = datetime.now(UTC)


def initialize_next_tick(interval_seconds: int) -> datetime:
    """Initialize the next global tick time from now."""
    global _next_tick_at
    _next_tick_at = datetime.now(UTC) + timedelta(seconds=interval_seconds)
    return _next_tick_at


def mark_tick_processed(occurred_at: datetime, interval_seconds: int) -> datetime:
    """Advance the next global tick time after a tick has started processing."""
    global _next_tick_at
    _next_tick_at = occurred_at + timedelta(seconds=interval_seconds)
    return _next_tick_at


def get_next_tick_at() -> datetime:
    """Return the next scheduled global tick timestamp."""
    return _next_tick_at