"""Database engine and session management."""

from collections.abc import AsyncGenerator
from importlib import import_module

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import get_settings

settings = get_settings()

engine = create_async_engine(
    settings.database_url,
    echo=False,
)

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
        await conn.execute(
            text(
                "UPDATE player_card_stacks SET last_obtained_at = first_obtained_at "
                "WHERE last_obtained_at IS NULL"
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
                "UPDATE players SET hard_drive_capacity = 8192 "
                "WHERE hard_drive_capacity = 65536 AND hard_drive_used <= 8192"
            )
        )
        await conn.execute(
            text(
                "UPDATE player_card_stacks "
                "SET file_size = CAST(MIN(200, MAX(1, ROUND(4 + quality * 39))) AS INTEGER)"
            )
        )
