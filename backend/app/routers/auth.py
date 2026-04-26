"""Authentication and player registration routes."""

from datetime import UTC, datetime
import hashlib

import bcrypt
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.player import HomeRegion, Player, PlayerSkill, PlayerState, SkillType
from app.services.game_actions import build_player_dict

router = APIRouter(prefix="/api/auth", tags=["auth"])

PASSWORD_HASH_PREFIX = "bcrypt_sha256$"


class RegisterRequest(BaseModel):
    """Registration request body."""

    username: str = Field(min_length=2, max_length=32)
    password: str = Field(min_length=6, max_length=128)
    home_region: HomeRegion


class LoginRequest(BaseModel):
    """Login request body."""

    username: str
    password: str


class ShootingProfileAttributeResponse(BaseModel):
    section: str
    key: str
    label: str
    value_text: str
    effect_text: str
    tone: str


class ShootingProfileRarityResponse(BaseModel):
    rarity: str
    label: str
    probability: float
    probability_text: str


class ShootingProfileResponse(BaseModel):
    attributes: list[ShootingProfileAttributeResponse]
    rarity_distribution: list[ShootingProfileRarityResponse]


class PlayerResponse(BaseModel):
    """Player data response."""

    id: int
    username: str
    home_region: str
    current_state: str
    current_location_id: str | None
    current_location_name: str | None
    transit_started_at: str | None
    transit_arrival_at: str | None
    likes: int
    money: int
    camera_id: str | None
    lens_id: str | None
    clothing_id: str | None
    backpack_id: str | None
    vehicle_id: str | None
    owned_equipment: list[str]
    storage_card_capacity: int
    storage_card_used: int
    battery_max: int
    battery_current: int
    battery_loadout: int
    food_max: int
    food_current: int
    carry_weight: float
    carry_capacity: float
    carry_load_ratio: float
    food_drain_rate: float
    hard_drive_capacity: int
    hard_drive_used: int
    last_tick_at: str
    next_tick_at: str
    skills: dict[str, dict[str, float]]
    shooting_profile: ShootingProfileResponse


class AuthResponse(BaseModel):
    """Auth response with player data."""

    message: str
    player: PlayerResponse


def _prehash_password(password: str) -> bytes:
    """Pre-hash a password so bcrypt never sees input longer than 72 bytes."""
    return hashlib.sha256(password.encode("utf-8")).hexdigest().encode("ascii")


def _hash_password(password: str) -> str:
    """Hash a password using SHA-256 prehashing plus bcrypt."""
    hashed = bcrypt.hashpw(_prehash_password(password), bcrypt.gensalt())
    return f"{PASSWORD_HASH_PREFIX}{hashed.decode('utf-8')}"


def _verify_password(password: str, password_hash: str) -> tuple[bool, str | None]:
    """Verify a password and return an upgraded hash when applicable.

    New hashes use SHA-256 prehashing plus bcrypt and are prefixed with
    `bcrypt_sha256$`. Legacy plain bcrypt hashes are still accepted and are
    upgraded on successful login.
    """
    if password_hash.startswith(PASSWORD_HASH_PREFIX):
        stored_hash = password_hash.removeprefix(PASSWORD_HASH_PREFIX).encode("utf-8")
        verified = bcrypt.checkpw(_prehash_password(password), stored_hash)
        return verified, None

    try:
        verified = bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False, None

    if not verified:
        return False, None

    return True, _hash_password(password)


def _build_player_response(player: Player) -> PlayerResponse:
    """Build a PlayerResponse from a Player ORM object."""
    return PlayerResponse(**build_player_dict(player))


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register(
    req: RegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> AuthResponse:
    """Register a new player."""
    # Check if username exists
    existing = await db.execute(
        select(Player).where(Player.username == req.username)
    )
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username already taken",
        )

    # Create player with starter equipment
    player = Player(
        username=req.username,
        password_hash=_hash_password(req.password),
        home_region=req.home_region.value,
        current_state=PlayerState.HOME,
        camera_id="cellphone_basic",
        lens_id="lens_starter",
        clothing_id="clothing_starter",
        backpack_id="backpack_starter",
        vehicle_id=None,
        owned_equipment="backpack_starter,cellphone_basic,clothing_starter,lens_starter",
    )
    db.add(player)
    await db.flush()

    # Initialize all 7 skills
    for skill_type in SkillType:
        skill = PlayerSkill(
            player_id=player.id,
            skill_type=skill_type.value,
            level=1,
            experience=0.0,
        )
        db.add(skill)

    await db.flush()

    # Reload with relationships
    result = await db.execute(
        select(Player).where(Player.id == player.id)
    )
    player = result.scalar_one()

    return AuthResponse(
        message="Registration successful",
        player=_build_player_response(player),
    )


@router.post("/login", response_model=AuthResponse)
async def login(
    req: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> AuthResponse:
    """Login an existing player."""
    result = await db.execute(
        select(Player).where(Player.username == req.username)
    )
    player = result.scalar_one_or_none()

    if player is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )

    verified, upgraded_hash = _verify_password(req.password, player.password_hash)
    if not verified:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )

    if upgraded_hash is not None:
        player.password_hash = upgraded_hash

    # Update last tick time on login
    player.last_tick_at = datetime.now(UTC)

    return AuthResponse(
        message="Login successful",
        player=_build_player_response(player),
    )
