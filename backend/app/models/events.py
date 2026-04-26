"""Event system ORM models for the min-heap scheduler."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class EventType(StrEnum):
    """Types of scheduled events."""

    TRAVEL_ARRIVE = "travel_arrive"
    AUTO_RETURN = "auto_return"
    MANUAL_RETURN = "manual_return"
    SHOOT_TICK = "shoot_tick"
    ART_RENDER = "art_render"


class PendingEvent(Base):
    """Scheduled event in the min-heap event system."""

    __tablename__ = "pending_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id"), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    payload: Mapped[str] = mapped_column(Text, default="{}")  # JSON payload

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )


class BirdArtIssueReport(Base):
    """Tracks accepted player bird-art issue submissions for daily rate limits."""

    __tablename__ = "bird_art_issue_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id"), nullable=False, index=True)
    bird_id: Mapped[str] = mapped_column(String(64), nullable=False)
    behavior_id: Mapped[str] = mapped_column(String(64), nullable=False)
    template_number: Mapped[int] = mapped_column(Integer, nullable=False)
    issue_type: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="queued", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    reported_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False, index=True)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class CardArtAsset(Base):
    """Tracks AI-generated card art assets."""

    __tablename__ = "card_art_assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    bird_id: Mapped[str] = mapped_column(String(64), nullable=False)
    behavior_id: Mapped[str] = mapped_column(String(64), nullable=False)
    template_number: Mapped[int] = mapped_column(Integer, nullable=False)

    # Asset key: "{bird_id}-{behavior_id}-{template_number}"
    asset_key: Mapped[str] = mapped_column(String(192), unique=True, nullable=False, index=True)

    status: Mapped[str] = mapped_column(String(20), default="preparing")  # preparing / ready / failed
    # image_url removed — path derived from convention: data/birds/{bird_id}/{behavior_id}-{template}.png

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class CardArtRenderJob(Base):
    """Async AI image render job tracking."""

    __tablename__ = "card_art_render_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("card_art_assets.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="queued")  # queued / running / done / failed
    prompt: Mapped[str] = mapped_column(Text, default="")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class EquipmentArtAsset(Base):
    """Tracks AI-generated equipment art assets."""

    __tablename__ = "equipment_art_assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    equipment_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    asset_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), default="preparing")

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class EquipmentArtRenderJob(Base):
    """Async AI image render job tracking for equipment images."""

    __tablename__ = "equipment_art_render_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("equipment_art_assets.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="queued")
    prompt: Mapped[str] = mapped_column(Text, default="")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
