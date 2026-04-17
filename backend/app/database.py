"""Database engine and session management."""

from collections.abc import AsyncGenerator
from importlib import import_module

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
    def _configure_sqlite_connection(dbapi_connection: object, _connection_record: object) -> None:
        cursor = dbapi_connection.cursor()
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
) -> None:
    if await _sqlite_column_exists(conn, table_name, column_name):
        return
    await conn.exec_driver_sql(f"ALTER TABLE {table_name} ADD COLUMN {ddl}")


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
        await conn.execute(
            text(
                "UPDATE player_card_stacks "
                "SET file_size = CAST(MIN(200, MAX(1, ROUND(4 + quality * 39))) AS INTEGER)"
            )
        )
