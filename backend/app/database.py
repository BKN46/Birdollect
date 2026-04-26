"""Database engine and session management."""

from collections.abc import AsyncGenerator
from importlib import import_module
import sqlite3
from typing import cast

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import get_settings

settings = get_settings()


def _is_sqlite_database_url(database_url: str) -> bool:
    return database_url.startswith("sqlite")


_SQLITE_ENGINE_CONNECT_ARGS: dict[str, int] = (
    {"timeout": 30}
    if _is_sqlite_database_url(settings.database_url)
    else {}
)

engine = create_async_engine(
    settings.database_url,
    echo=False,
    connect_args=_SQLITE_ENGINE_CONNECT_ARGS,
)


if _is_sqlite_database_url(settings.database_url):
    @event.listens_for(engine.sync_engine, "connect")
    def _configure_sqlite_connection(dbapi_connection: object, _connection_record: object) -> None:  # pyright: ignore[reportUnusedFunction]
        connection = cast(sqlite3.Connection, dbapi_connection)
        cursor = connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.execute("PRAGMA busy_timeout=30000")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def _sqlite_column_exists(
    conn: AsyncConnection,
    table_name: str,
    column_name: str,
) -> bool:
    rows = await conn.exec_driver_sql(f"PRAGMA table_info({table_name})")
    return any(row[1] == column_name for row in rows.fetchall())


async def _ensure_sqlite_column(
    conn: AsyncConnection,
    table_name: str,
    column_name: str,
    ddl: str,
) -> bool:
    if await _sqlite_column_exists(conn, table_name, column_name):
        return False
    await conn.exec_driver_sql(f"ALTER TABLE {table_name} ADD COLUMN {ddl}")
    return True


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async database session."""
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def init_db() -> None:
    """Create all tables (development only)."""
    import_module("app.models.events")
    import_module("app.models.player")
    from app.models.base import Base  # noqa: F811

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await _ensure_sqlite_column(conn, "players", "backpack_id", "backpack_id VARCHAR(64)")
        await _ensure_sqlite_column(conn, "players", "vehicle_id", "vehicle_id VARCHAR(64)")
        await _ensure_sqlite_column(
            conn,
            "players",
            "owned_equipment",
            "owned_equipment VARCHAR(2048) DEFAULT '' NOT NULL",
        )
        await _ensure_sqlite_column(
            conn,
            "players",
            "storage_card_bonus",
            "storage_card_bonus INTEGER DEFAULT 0 NOT NULL",
        )
        await _ensure_sqlite_column(
            conn,
            "players",
            "battery_capacity_bonus",
            "battery_capacity_bonus INTEGER DEFAULT 0 NOT NULL",
        )
        battery_loadout_added = await _ensure_sqlite_column(
            conn,
            "players",
            "battery_loadout",
            "battery_loadout INTEGER",
        )
        await _ensure_sqlite_column(
            conn,
            "players",
            "food_capacity_bonus",
            "food_capacity_bonus INTEGER DEFAULT 0 NOT NULL",
        )
        await _ensure_sqlite_column(
            conn,
            "players",
            "travel_arrivals_total",
            "travel_arrivals_total INTEGER DEFAULT 0 NOT NULL",
        )
        await _ensure_sqlite_column(
            conn,
            "players",
            "cross_region_arrivals_total",
            "cross_region_arrivals_total INTEGER DEFAULT 0 NOT NULL",
        )
        await _ensure_sqlite_column(
            conn,
            "player_card_stacks",
            "last_obtained_at",
            "last_obtained_at DATETIME",
        )
        await _ensure_sqlite_column(
            conn,
            "player_card_stacks",
            "rarity_score",
            "rarity_score INTEGER DEFAULT 0 NOT NULL",
        )
        await _ensure_sqlite_column(
            conn,
            "player_card_stacks",
            "capture_story",
            "capture_story TEXT DEFAULT '' NOT NULL",
        )
        await _ensure_sqlite_column(
            conn,
            "player_card_stacks",
            "capture_story_status",
            "capture_story_status VARCHAR(20) DEFAULT 'not_needed' NOT NULL",
        )
        await _ensure_sqlite_column(
            conn,
            "player_card_stacks",
            "capture_story_error",
            "capture_story_error VARCHAR(500)",
        )
        await _ensure_sqlite_column(
            conn,
            "bird_art_issue_reports",
            "status",
            "status VARCHAR(20) DEFAULT 'done' NOT NULL",
        )
        await _ensure_sqlite_column(
            conn,
            "bird_art_issue_reports",
            "error_message",
            "error_message TEXT",
        )
        await _ensure_sqlite_column(
            conn,
            "bird_art_issue_reports",
            "processed_at",
            "processed_at DATETIME",
        )
        await conn.execute(
            text(
                "UPDATE player_card_stacks SET last_obtained_at = first_obtained_at "
                "WHERE last_obtained_at IS NULL"
            )
        )
        await conn.execute(
            text(
                "UPDATE player_card_stacks "
                "SET capture_story_status = 'queued', capture_story_error = NULL "
                "WHERE card_rarity IN ('gold', 'competition', 'collection') "
                "AND (capture_story IS NULL OR TRIM(capture_story) = '') "
                "AND (capture_story_status IS NULL OR capture_story_status = '' OR capture_story_status = 'not_needed')"
            )
        )
        await conn.execute(
            text(
                "UPDATE player_card_stacks "
                "SET capture_story_status = 'ready', capture_story_error = NULL "
                "WHERE capture_story IS NOT NULL AND TRIM(capture_story) != ''"
            )
        )
        await conn.execute(
            text(
                "UPDATE player_card_stacks "
                "SET capture_story_status = 'not_needed', capture_story = '', capture_story_error = NULL "
                "WHERE card_rarity NOT IN ('gold', 'competition', 'collection')"
            )
        )
        await conn.execute(
            text(
                "UPDATE players SET storage_card_capacity = 512, storage_card_bonus = 0 "
                "WHERE storage_card_bonus = 0 AND storage_card_capacity = 65536"
            )
        )
        await conn.execute(
            text(
                "UPDATE players SET travel_arrivals_total = COALESCE(travel_arrivals_total, 0), "
                "cross_region_arrivals_total = COALESCE(cross_region_arrivals_total, 0)"
            )
        )
        if battery_loadout_added:
            await conn.execute(
                text(
                    "UPDATE players SET battery_loadout = COALESCE(battery_max, 60)"
                )
            )
        else:
            await conn.execute(
                text(
                    "UPDATE players "
                    "SET battery_loadout = COALESCE(battery_loadout, battery_max, 60) "
                    "WHERE battery_loadout IS NULL"
                )
            )
        await conn.execute(
            text(
                "UPDATE players "
                "SET battery_loadout = CASE "
                "WHEN battery_loadout < 0 THEN 0 "
                "WHEN battery_loadout > COALESCE(battery_max, 60) THEN COALESCE(battery_max, 60) "
                "ELSE battery_loadout END"
            )
        )
        await conn.execute(
            text(
                "UPDATE bird_art_issue_reports "
                "SET status = COALESCE(NULLIF(status, ''), 'done')"
            )
        )
        await conn.execute(
            text(
                "UPDATE bird_art_issue_reports "
                "SET processed_at = COALESCE(processed_at, reported_at) "
                "WHERE status = 'done'"
            )
        )
        await conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_bird_art_issue_reports_status_reported_at "
                "ON bird_art_issue_reports (status, reported_at)"
            )
        )
        await conn.execute(
            text(
                "UPDATE player_card_stacks "
                "SET file_size = CAST(MIN(200, MAX(1, ROUND(4 + quality * 39))) AS INTEGER)"
            )
        )
