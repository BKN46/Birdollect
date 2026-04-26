"""Player-related ORM models."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class PlayerState(StrEnum):
    """Possible states for a player."""

    HOME = "home"
    TRAVELING = "traveling"
    SHOOTING = "shooting"
    RETURNING = "returning"


class HomeRegion(StrEnum):
    """Selectable home regions at registration."""

    NORTHEAST = "northeast"       # 东北区
    NORTH_CHINA = "north_china"   # 华北区
    CENTRAL = "central"           # 华中区
    SOUTH = "south"               # 华南区


class Player(Base):
    """Core player entity."""

    __tablename__ = "players"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    home_region: Mapped[str] = mapped_column(String(32), nullable=False)
    current_state: Mapped[str] = mapped_column(String(20), default=PlayerState.HOME)
    current_location_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    travel_arrivals_total: Mapped[int] = mapped_column(Integer, default=0)
    cross_region_arrivals_total: Mapped[int] = mapped_column(Integer, default=0)

    # Currency
    likes: Mapped[int] = mapped_column(Integer, default=0)
    money: Mapped[int] = mapped_column(Integer, default=0)

    # Equipment slots
    camera_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    lens_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    clothing_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    backpack_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    vehicle_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    owned_equipment: Mapped[str] = mapped_column(String(2048), default="")

    # Supplies (for expeditions) — storage in MB
    storage_card_capacity: Mapped[int] = mapped_column(Integer, default=512)  # 512 MB
    storage_card_used: Mapped[int] = mapped_column(Integer, default=0)
    storage_card_bonus: Mapped[int] = mapped_column(Integer, default=0)
    battery_max: Mapped[int] = mapped_column(Integer, default=60)
    battery_current: Mapped[int] = mapped_column(Integer, default=60)
    battery_loadout: Mapped[int] = mapped_column(Integer, default=60)
    battery_capacity_bonus: Mapped[int] = mapped_column(Integer, default=0)
    food_max: Mapped[int] = mapped_column(Integer, default=60)
    food_current: Mapped[int] = mapped_column(Integer, default=60)
    food_capacity_bonus: Mapped[int] = mapped_column(Integer, default=0)

    # Hard drive (inventory space) — in MB
    hard_drive_capacity: Mapped[int] = mapped_column(Integer, default=8192)  # 8 GB
    hard_drive_used: Mapped[int] = mapped_column(Integer, default=0)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    last_tick_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )

    # Relationships
    skills: Mapped[list["PlayerSkill"]] = relationship(back_populates="player", lazy="selectin")
    card_stacks: Mapped[list["PlayerCardStack"]] = relationship(
        back_populates="player", lazy="selectin"
    )
    dex_entries: Mapped[list["PlayerBirdDexEntry"]] = relationship(
        back_populates="player", lazy="selectin"
    )


class SkillType(StrEnum):
    """Seven core skills as defined in the design doc."""

    SCOUTING = "scouting"           # 寻鸟
    STEALTH = "stealth"             # 隐匿
    SNAP = "snap"                   # 抓拍
    TELEPHOTO = "telephoto"         # 长焦使用
    AESTHETICS = "aesthetics"       # 审美
    PACKING = "packing"             # 收纳
    TRAVEL = "travel"               # 旅行


class PlayerSkill(Base):
    """Player skill levels and experience."""

    __tablename__ = "player_skills"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id"), nullable=False, index=True)
    skill_type: Mapped[str] = mapped_column(String(20), nullable=False)
    level: Mapped[int] = mapped_column(Integer, default=1)
    experience: Mapped[float] = mapped_column(Float, default=0.0)

    player: Mapped["Player"] = relationship(back_populates="skills")


class PlayerCardStack(Base):
    """Stacked card inventory for a player."""

    __tablename__ = "player_card_stacks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id"), nullable=False, index=True)

    bird_id: Mapped[str] = mapped_column(String(64), nullable=False)
    behavior_id: Mapped[str] = mapped_column(String(64), nullable=False)
    template_number: Mapped[int] = mapped_column(Integer, nullable=False)  # 1, 2, or 3
    card_rarity: Mapped[str] = mapped_column(String(20), nullable=False)

    # Display
    display_name: Mapped[str] = mapped_column(String(128), nullable=False)
    region_id: Mapped[str] = mapped_column(String(64), nullable=False)
    location_id: Mapped[str] = mapped_column(String(64), nullable=False)

    # Values
    quality: Mapped[float] = mapped_column(Float, default=1.0)
    rarity_score: Mapped[int] = mapped_column(Integer, default=0)
    like_value: Mapped[int] = mapped_column(Integer, default=0)
    money_value: Mapped[int] = mapped_column(Integer, default=0)
    file_size: Mapped[int] = mapped_column(Integer, default=20)  # size in MB

    # Stack
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    is_locked: Mapped[bool] = mapped_column(default=False)

    # Image
    art_asset_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # Generated high-rarity flavor text
    capture_story: Mapped[str] = mapped_column(Text, default="", nullable=False)
    capture_story_status: Mapped[str] = mapped_column(String(20), default="not_needed", nullable=False)
    capture_story_error: Mapped[str | None] = mapped_column(String(500), nullable=True)

    first_obtained_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    last_obtained_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )

    player: Mapped["Player"] = relationship(back_populates="card_stacks")


class PlayerBirdDexEntry(Base):
    """Bird dex (Pokédex-style) tracking for each player."""

    __tablename__ = "player_bird_dex"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id"), nullable=False, index=True)
    bird_id: Mapped[str] = mapped_column(String(64), nullable=False)

    # Discovered behaviors (comma-separated IDs)
    discovered_behaviors: Mapped[str] = mapped_column(String(512), default="")
    # Discovered templates (comma-separated like "perching-I,perching-II")
    discovered_templates: Mapped[str] = mapped_column(String(1024), default="")
    # Discovered card rarities (comma-separated)
    discovered_rarities: Mapped[str] = mapped_column(String(256), default="")

    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )

    player: Mapped["Player"] = relationship(back_populates="dex_entries")


class PlayerPhotoCapture(Base):
    """Immutable per-photo capture records for daily leaderboards and achievements."""

    __tablename__ = "player_photo_captures"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id"), nullable=False, index=True)
    bird_id: Mapped[str] = mapped_column(String(64), nullable=False)
    behavior_id: Mapped[str] = mapped_column(String(64), nullable=False)
    template_number: Mapped[int] = mapped_column(Integer, nullable=False)
    card_rarity: Mapped[str] = mapped_column(String(20), nullable=False)
    display_name: Mapped[str] = mapped_column(String(128), nullable=False)
    rarity_score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False, index=True
    )


class PlayerAchievementReward(Base):
    """One-time achievement reward grants for a player."""

    __tablename__ = "player_achievement_rewards"
    __table_args__ = (
        UniqueConstraint("player_id", "achievement_id", name="uq_player_achievement_reward"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id"), nullable=False, index=True)
    achievement_id: Mapped[str] = mapped_column(String(64), nullable=False)
    reward_money: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    awarded_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False, index=True
    )


class PlayerDailyBirdReward(Base):
    """Tracks whether a player has claimed the daily bird reward for a given UTC date."""

    __tablename__ = "player_daily_bird_rewards"
    __table_args__ = (
        UniqueConstraint("player_id", "reward_date", name="uq_player_daily_bird_reward"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id"), nullable=False, index=True)
    reward_date: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    bird_id: Mapped[str] = mapped_column(String(64), nullable=False)
    reward_money: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    awarded_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False, index=True
    )
