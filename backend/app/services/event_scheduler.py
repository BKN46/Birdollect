"""Event scheduler using a min-heap for time-based events."""

import heapq
import json
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.events import EventType, PendingEvent


class EventScheduler:
    """Min-heap based event scheduler.

    Events are stored in the database and loaded into a heap
    for efficient processing of the next due event.
    """

    def __init__(self) -> None:
        self._heap: list[tuple[datetime, int, str, int]] = []  # (time, event_id, type, player_id)

    async def load_pending(self, session: AsyncSession) -> None:
        """Load all pending events from database into the heap."""
        result = await session.execute(
            select(PendingEvent).order_by(PendingEvent.scheduled_at)
        )
        events = result.scalars().all()
        self._heap = [
            (e.scheduled_at, e.id, e.event_type, e.player_id)
            for e in events
        ]
        heapq.heapify(self._heap)

    async def schedule_event(
        self,
        session: AsyncSession,
        player_id: int,
        event_type: EventType,
        delay_minutes: int,
        payload: dict[str, Any] | None = None,
    ) -> PendingEvent:
        """Schedule a new event."""
        scheduled_at = datetime.utcnow() + timedelta(minutes=delay_minutes)
        event = PendingEvent(
            player_id=player_id,
            event_type=event_type.value,
            scheduled_at=scheduled_at,
            payload=json.dumps(payload or {}),
        )
        session.add(event)
        await session.flush()

        heapq.heappush(
            self._heap,
            (event.scheduled_at, event.id, event.event_type, event.player_id),
        )
        return event

    async def cancel_player_events(
        self,
        session: AsyncSession,
        player_id: int,
        event_type: EventType | None = None,
    ) -> int:
        """Cancel pending events for a player."""
        query = select(PendingEvent).where(PendingEvent.player_id == player_id)
        if event_type is not None:
            query = query.where(PendingEvent.event_type == event_type.value)

        result = await session.execute(query)
        events = result.scalars().all()
        count = 0
        for event in events:
            await session.delete(event)
            count += 1

        # Rebuild heap (simpler than selective removal)
        self._heap = [
            item for item in self._heap
            if not (item[3] == player_id and (event_type is None or item[2] == event_type.value))
        ]
        heapq.heapify(self._heap)
        return count

    def peek_next(self) -> tuple[datetime, int, str, int] | None:
        """Peek at the next event without removing it."""
        if not self._heap:
            return None
        return self._heap[0]

    def get_due_events(self, now: datetime | None = None) -> list[tuple[datetime, int, str, int]]:
        """Get all events that are due (scheduled_at <= now)."""
        if now is None:
            now = datetime.utcnow()

        due: list[tuple[datetime, int, str, int]] = []
        while self._heap and self._heap[0][0] <= now:
            due.append(heapq.heappop(self._heap))
        return due


# Singleton scheduler
event_scheduler = EventScheduler()
