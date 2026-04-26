"""Game action routes: travel, shoot, return home, inventory management.

Business logic lives in app.services.game_actions; these are thin HTTP wrappers.
Primary game communication is via WebSocket (see ws.py).
"""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.services.card_art import retry_failed_jobs
from app.services.equipment_art import retry_failed_equipment_jobs
from app.services.game_actions import (
    GameActionError,
    do_get_dex,
    do_get_home_data,
    do_get_inventory,
    do_get_rankings,
    do_get_regions,
    do_get_status,
    do_set_battery_loadout,
    do_sell_item,
    do_return_home,
    do_sell_cards,
    do_shoot_nearby,
    do_toggle_card_lock,
    do_travel,
)

router = APIRouter(prefix="/api/game", tags=["game"])


class TravelRequest(BaseModel):
    """Request to travel to a location."""

    location_id: str
    travel_mode: str = "standard"


class SellCardsRequest(BaseModel):
    """Request to sell card stacks."""

    card_stack_ids: list[int]
    quantities: list[int]


class ToggleCardLockRequest(BaseModel):
    """Request to update a card stack lock state."""

    stack_id: int
    is_locked: bool


class SellItemRequest(BaseModel):
    """Request to sell an owned equipment item."""

    item_id: str


class BatteryLoadoutRequest(BaseModel):
    """Request to update the preferred departure battery amount."""

    battery_loadout: int


class TravelResponse(BaseModel):
    """Response after initiating travel."""

    message: str
    destination: str
    travel_minutes: int
    travel_mode: str
    ticket_price: int


class ShootingStatusResponse(BaseModel):
    """Current shooting status."""

    state: str
    location_id: str | None
    battery: int
    food: int
    storage_remaining: int


class SellResponse(BaseModel):
    """Response after selling cards."""

    total_likes: int
    total_money: int
    cards_sold: int
    storage_freed: int


class ToggleCardLockResponse(BaseModel):
    """Response after locking or unlocking a card stack."""

    message: str
    stack_id: int
    is_locked: bool


class SellItemResponse(BaseModel):
    """Response after selling an equipment item."""

    message: str
    item_id: str
    sell_price: int


class BatteryLoadoutResponse(BaseModel):
    """Response after updating the preferred battery loadout."""

    message: str
    battery_loadout: int


@router.post("/travel", response_model=TravelResponse)
async def start_travel(
    req: TravelRequest,
    player_id: int = 1,  # TODO: Replace with auth dependency
    db: AsyncSession = Depends(get_db),
) -> TravelResponse:
    """Start traveling to a new location."""
    try:
        result = await do_travel(db, player_id, req.location_id, req.travel_mode)
        return TravelResponse(**result)
    except GameActionError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=e.message) from e


@router.post("/shoot-nearby")
async def start_shooting_nearby(
    player_id: int = 1,  # TODO: Replace with auth dependency
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Start shooting at home nearby location."""
    try:
        return await do_shoot_nearby(db, player_id)
    except GameActionError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=e.message) from e


@router.post("/return-home")
async def return_home(
    player_id: int = 1,  # TODO: Replace with auth dependency
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Manually return home."""
    try:
        return await do_return_home(db, player_id)
    except GameActionError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=e.message) from e


@router.get("/status", response_model=ShootingStatusResponse)
async def get_status(
    player_id: int = 1,  # TODO: Replace with auth dependency
    db: AsyncSession = Depends(get_db),
) -> ShootingStatusResponse:
    """Get current player shooting status."""
    try:
        result = await do_get_status(db, player_id)
        return ShootingStatusResponse(**result)
    except GameActionError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=e.message) from e


@router.post("/sell-cards", response_model=SellResponse)
async def sell_cards(
    req: SellCardsRequest,
    player_id: int = 1,  # TODO: Replace with auth dependency
    db: AsyncSession = Depends(get_db),
) -> SellResponse:
    """Sell card stacks (must be at home)."""
    try:
        result = await do_sell_cards(db, player_id, req.card_stack_ids, req.quantities)
        return SellResponse(**result)
    except GameActionError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=e.message) from e


@router.post("/toggle-card-lock", response_model=ToggleCardLockResponse)
async def toggle_card_lock(
    req: ToggleCardLockRequest,
    player_id: int = 1,  # TODO: Replace with auth dependency
    db: AsyncSession = Depends(get_db),
) -> ToggleCardLockResponse:
    """Lock or unlock a card stack so batch selling skips it."""
    try:
        result = await do_toggle_card_lock(db, player_id, req.stack_id, req.is_locked)
        return ToggleCardLockResponse(**result)
    except GameActionError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=e.message) from e


@router.post("/sell-item", response_model=SellItemResponse)
async def sell_item(
    req: SellItemRequest,
    player_id: int = 1,  # TODO: Replace with auth dependency
    db: AsyncSession = Depends(get_db),
) -> SellItemResponse:
    """Sell an owned unequipped equipment item back to the shop for half price."""
    try:
        result = await do_sell_item(db, player_id, req.item_id)
        return SellItemResponse(**result)
    except GameActionError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=e.message) from e


@router.post("/battery-loadout", response_model=BatteryLoadoutResponse)
async def set_battery_loadout(
    req: BatteryLoadoutRequest,
    player_id: int = 1,  # TODO: Replace with auth dependency
    db: AsyncSession = Depends(get_db),
) -> BatteryLoadoutResponse:
    """Update the player's preferred battery amount for the next departure."""
    try:
        result = await do_set_battery_loadout(db, player_id, req.battery_loadout)
        return BatteryLoadoutResponse(**result)
    except GameActionError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=e.message) from e


@router.get("/regions")
async def get_regions(
    player_id: int = 1,  # TODO: Replace with auth dependency
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, object]]:
    """Get all available regions and their locations."""
    return await do_get_regions(db, player_id)


@router.get("/home")
async def get_home_data(
    player_id: int = 1,  # TODO: Replace with auth dependency
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    """Get daily bird and achievement progress for the home page."""
    try:
        return await do_get_home_data(db, player_id)
    except GameActionError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=e.message) from e


@router.get("/dex")
async def get_bird_dex(
    player_id: int = 1,  # TODO: Replace with auth dependency
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    """Get the player's bird dex."""
    try:
        return await do_get_dex(db, player_id)
    except GameActionError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=e.message) from e


@router.get("/inventory")
async def get_inventory(
    player_id: int = 1,  # TODO: Replace with auth dependency
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    """Get player's card inventory with art URLs."""
    try:
        return await do_get_inventory(db, player_id)
    except GameActionError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=e.message) from e


@router.get("/rankings")
async def get_rankings(
    player_id: int = 1,  # TODO: Replace with auth dependency
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    """Get the global player leaderboard."""
    try:
        return await do_get_rankings(db, player_id)
    except GameActionError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=e.message) from e


@router.post("/art/retry-failed")
async def retry_failed_art(
    db: AsyncSession = Depends(get_db),
) -> dict[str, int]:
    """Reset failed art render jobs back to queued for retry."""
    card_count = await retry_failed_jobs(db)
    equipment_count = await retry_failed_equipment_jobs(db)
    return {
        "retried": card_count + equipment_count,
        "card_jobs": card_count,
        "equipment_jobs": equipment_count,
    }
