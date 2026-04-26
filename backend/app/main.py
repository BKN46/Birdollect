"""Birdollect! FastAPI application entry point."""

import asyncio
import logging
from contextlib import asynccontextmanager
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.logging_config import setup_logging
from app.database import init_db, async_session_factory
from app.routers import auth, game, ws
from app.services.event_scheduler import event_scheduler
from app.services.game_data import game_data
from app.services.progression import (
    award_daily_bird_reward,
    get_achievement_payload,
    record_photo_capture,
)
from app.services.tick_state import get_next_tick_at, initialize_next_tick, mark_tick_processed
from app.services.ws_manager import ws_manager
from app.services.encounter import calculate_card_rarity_score, process_tick
from app.services.card_art import ensure_card_art, process_render_jobs, retry_failed_jobs, retry_stale_jobs
from app.services.bird_art_reports import process_bird_art_issue_reports, retry_failed_bird_art_issue_reports
from app.services.card_story import ensure_card_story_state, process_card_story_jobs, retry_failed_card_story_jobs
from app.services.equipment_art import process_equipment_render_jobs, retry_failed_equipment_jobs
from app.services.game_actions import (
    build_equipment_stats,
    build_player_runtime_dict,
    calculate_return_time_minutes,
    calculate_travel_time_minutes,
    get_carry_weight_summary,
    refill_home_supplies,
)
from app.services.skills import (
    add_skill_experience,
    add_skill_experience_map,
    build_skill_gain_payload,
    calculate_packing_xp,
    calculate_travel_xp,
)
from app.models.player import Player, PlayerCardStack, PlayerBirdDexEntry, PlayerState
from app.models.events import EventType

from sqlalchemy import select

logger = logging.getLogger(__name__)


def _normalize_sqlite_datetime(value: datetime) -> datetime:
    """Normalize timestamps to naive UTC for SQLite DateTime columns."""
    if value.tzinfo is None:
        return value
    return value.astimezone(UTC).replace(tzinfo=None)


async def tick_loop() -> None:
    """Background task: process shooting ticks every 60 seconds."""
    settings = get_settings()
    initialize_next_tick(settings.tick_interval_seconds)
    while True:
        await asyncio.sleep(settings.tick_interval_seconds)
        tick_occurred_at = datetime.now(UTC)
        mark_tick_processed(tick_occurred_at, settings.tick_interval_seconds)
        try:
            async with async_session_factory() as session:
                # Find all players in shooting state
                result = await session.execute(
                    select(Player).where(Player.current_state == PlayerState.SHOOTING)
                )
                players = result.scalars().all()

                for player in players:
                    await _process_player_tick(player, session, tick_occurred_at)

                await session.commit()
        except Exception:
            logger.exception("Tick loop error")


async def _process_player_tick(player: Player, session: Any, tick_occurred_at: datetime) -> None:
    """Process a single tick for one player."""
    db_tick_occurred_at = _normalize_sqlite_datetime(tick_occurred_at)
    location_id = player.current_location_id or ""
    is_home = location_id.endswith("_home")

    # Determine location type
    location = game_data.locations.get(location_id)
    location_type = location.location_type if location else "park"
    region_id = location.region_id if location else player.home_region

    # Build skill dict
    skills: dict[str, int] = {}
    for skill in player.skills:
        skills[skill.skill_type] = skill.level

    # Build equipment stats
    equipment_stats = build_equipment_stats(player)

    # Process tick
    tick_result = process_tick(
        region_id=region_id,
        location_id=location_id,
        location_type=location_type,
        is_home_nearby=is_home,
        player_skills=skills,
        equipment_stats=equipment_stats,
        battery_current=player.battery_current,
        food_current=player.food_current,
        storage_remaining=player.storage_card_capacity - player.storage_card_used,
        food_drain_rate=get_carry_weight_summary(player)[3],
    )

    # Apply results to player
    player.likes += tick_result.total_likes
    player.hard_drive_used += tick_result.total_storage_used
    player.last_tick_at = db_tick_occurred_at

    player.battery_current = max(0, player.battery_current - tick_result.battery_consumed)
    player.food_current = max(0, player.food_current - tick_result.food_consumed)
    player.storage_card_used += tick_result.total_storage_used

    # Apply skill XP
    add_skill_experience_map(player, tick_result.skill_xp)

    # Create card stacks for successful shots
    captured_bird_ids: list[str] = []
    for enc in tick_result.encounters:
        if enc.shot_success and enc.card_rarity and enc.template_number:
            rarity_score = calculate_card_rarity_score(
                enc.card_rarity,
                enc.bird_id,
                enc.behavior_id,
                equipment_stats.get("camera_quality", 1.0),
            )

            # Check for existing stack
            existing = await session.execute(
                select(PlayerCardStack).where(
                    PlayerCardStack.player_id == player.id,
                    PlayerCardStack.bird_id == enc.bird_id,
                    PlayerCardStack.behavior_id == enc.behavior_id,
                    PlayerCardStack.template_number == enc.template_number,
                    PlayerCardStack.card_rarity == enc.card_rarity,
                )
            )
            stack = existing.scalar_one_or_none()

            if stack:
                stack.quantity += 1
                stack.last_obtained_at = db_tick_occurred_at
                ensure_card_story_state(stack)
            else:
                new_stack = PlayerCardStack(
                    player_id=player.id,
                    bird_id=enc.bird_id,
                    behavior_id=enc.behavior_id,
                    template_number=enc.template_number,
                    card_rarity=enc.card_rarity,
                    display_name=enc.display_name or "",
                    region_id=region_id,
                    location_id=location_id,
                    quality=enc.quality,
                    rarity_score=rarity_score,
                    like_value=enc.like_reward,
                    money_value=enc.money_reward,
                    file_size=enc.file_size,
                    capture_story_status=("queued" if enc.card_rarity in {"gold", "competition", "collection"} else "not_needed"),
                    first_obtained_at=db_tick_occurred_at,
                    last_obtained_at=db_tick_occurred_at,
                )
                ensure_card_story_state(new_stack)
                session.add(new_stack)

            if stack and enc.card_rarity:
                stack.rarity_score = max(
                    stack.rarity_score,
                    rarity_score,
                )

            record_photo_capture(
                session,
                player,
                enc.bird_id,
                enc.behavior_id,
                enc.template_number,
                enc.card_rarity,
                enc.display_name or "",
                rarity_score,
                db_tick_occurred_at,
            )
            captured_bird_ids.append(enc.bird_id)

            # Ensure card art asset exists (triggers render job if new)
            await ensure_card_art(session, enc.bird_id, enc.behavior_id, enc.template_number)

            # Update bird dex
            dex_result = await session.execute(
                select(PlayerBirdDexEntry).where(
                    PlayerBirdDexEntry.player_id == player.id,
                    PlayerBirdDexEntry.bird_id == enc.bird_id,
                )
            )
            dex_entry = dex_result.scalar_one_or_none()

            if dex_entry is None:
                dex_entry = PlayerBirdDexEntry(
                    player_id=player.id,
                    bird_id=enc.bird_id,
                    discovered_behaviors=enc.behavior_id,
                    discovered_templates=f"{enc.behavior_id}-{enc.template_number}",
                    discovered_rarities=enc.card_rarity,
                    first_seen_at=db_tick_occurred_at,
                )
                session.add(dex_entry)
            else:
                # Update discovered behaviors
                behaviors: set[str] = set(dex_entry.discovered_behaviors.split(",")) if dex_entry.discovered_behaviors else set()
                behaviors.add(enc.behavior_id)
                dex_entry.discovered_behaviors = ",".join(behaviors)

                # Update discovered templates
                templates: set[str] = set(dex_entry.discovered_templates.split(",")) if dex_entry.discovered_templates else set()
                templates.add(f"{enc.behavior_id}-{enc.template_number}")
                dex_entry.discovered_templates = ",".join(templates)

                # Update discovered rarities
                rarities: set[str] = set(dex_entry.discovered_rarities.split(",")) if dex_entry.discovered_rarities else set()
                rarities.add(enc.card_rarity)
                dex_entry.discovered_rarities = ",".join(rarities)

                if db_tick_occurred_at < _normalize_sqlite_datetime(dex_entry.first_seen_at):
                    dex_entry.first_seen_at = db_tick_occurred_at

    reward_events: list[dict[str, Any]] = []
    daily_bird_reward = await award_daily_bird_reward(
        session,
        player,
        captured_bird_ids,
        db_tick_occurred_at,
    )
    if daily_bird_reward is not None:
        reward_events.append(daily_bird_reward)

    _, achievement_reward_events = await get_achievement_payload(session, player, award_new=True)
    reward_events.extend(achievement_reward_events)

    carry_weight, carry_capacity, carry_load_ratio, food_drain_rate = get_carry_weight_summary(player)
    player_payload = await build_player_runtime_dict(session, player)

    # Push tick result via WebSocket
    await ws_manager.send_to_player(player.id, {
        "type": "tick_result",
        "data": {
            "encounters": [
                {
                    "bird_name": e.bird_name_cn,
                    "behavior": e.behavior_name_cn,
                    "approached": e.approached,
                    "shot_success": e.shot_success,
                    "card_rarity": e.card_rarity,
                    "display_name": e.display_name,
                    "likes": e.like_reward,
                    "money": e.money_reward,
                    "is_group": e.is_group_scene,
                    "flavor_text": e.flavor_text,
                }
                for e in tick_result.encounters
            ],
            "summary": tick_result.summary_text,
            "occurred_at": tick_occurred_at.isoformat(),
            "next_tick_at": get_next_tick_at().isoformat(),
            "total_likes": tick_result.total_likes,
            "total_money": tick_result.total_money,
            "battery": player.battery_current,
            "food": player.food_current,
            "storage_card_used": player.storage_card_used,
            "storage_remaining": player.storage_card_capacity - player.storage_card_used,
            "carry_weight": carry_weight,
            "carry_capacity": carry_capacity,
            "carry_load_ratio": carry_load_ratio,
            "food_drain_rate": food_drain_rate,
            "should_return": tick_result.should_return_home,
            "reward_events": reward_events,
        },
        "player": player_payload,
    })

    if tick_result.should_return_home:
        packing_result = add_skill_experience(player, "packing", calculate_packing_xp(player))
        player.current_state = PlayerState.HOME
        player.current_location_id = None
        refill_home_supplies(player)
        home_carry_weight, home_carry_capacity, home_carry_load_ratio, home_food_drain_rate = get_carry_weight_summary(player)
        await ws_manager.send_to_player(player.id, {
            "type": "returned_home",
            "data": {
                "message": (
                    "家附近拍摄已自动结束，补给已在家中整理完毕。"
                    if is_home
                    else "补给已耗尽，已立即收工回家。"
                ),
                "battery": player.battery_current,
                "food": player.food_current,
                "storage_card_used": player.storage_card_used,
                "carry_weight": home_carry_weight,
                "carry_capacity": home_carry_capacity,
                "carry_load_ratio": home_carry_load_ratio,
                "food_drain_rate": home_food_drain_rate,
                "next_tick_at": get_next_tick_at().isoformat(),
                "skill_gains": build_skill_gain_payload([packing_result] if packing_result else []),
            },
            "player": await build_player_runtime_dict(session, player),
        })


async def event_processor_loop() -> None:
    """Background task: process due events from the scheduler."""
    while True:
        await asyncio.sleep(10)  # Check every 10 seconds
        try:
            due_events = event_scheduler.get_due_events()
            if not due_events:
                continue

            async with async_session_factory() as session:
                for _scheduled_at, event_id, event_type, player_id in due_events:
                    await _handle_event(event_type, player_id, session)

                    # Remove processed event from DB
                    from app.models.events import PendingEvent
                    result = await session.execute(
                        select(PendingEvent).where(PendingEvent.id == event_id)
                    )
                    event = result.scalar_one_or_none()
                    if event:
                        await session.delete(event)

                await session.commit()
        except Exception:
            logger.exception("Event processor error")


async def art_render_loop() -> None:
    """Background task: process queued AI art jobs and high-rarity card stories."""
    settings = get_settings()
    last_failed_retry_at: datetime | None = None
    while True:
        await asyncio.sleep(settings.ai_render_interval_seconds)
        if not settings.ai_image_enabled and not settings.llm_enabled:
            continue
        try:
            async with async_session_factory() as session:
                now = datetime.now(UTC)
                if (
                    last_failed_retry_at is None
                    or (now - last_failed_retry_at).total_seconds() >= settings.ai_failed_retry_interval_seconds
                ):
                    if settings.ai_image_enabled:
                        await retry_stale_jobs(session)
                        await retry_failed_jobs(session)
                        await retry_failed_equipment_jobs(session)
                    if settings.llm_enabled:
                        await retry_failed_bird_art_issue_reports(session)
                        await retry_failed_card_story_jobs(session)
                    last_failed_retry_at = now
                if settings.llm_enabled:
                    await process_bird_art_issue_reports(session)
                if settings.ai_image_enabled:
                    await process_render_jobs(session)
                    await process_equipment_render_jobs(session)
                if settings.llm_enabled:
                    await process_card_story_jobs(session)
                await session.commit()
        except Exception as e:
            logger.error("Art render loop error: %s", e)


async def _handle_event(event_type: str, player_id: int, session: Any) -> None:
    """Handle a single due event."""
    result = await session.execute(
        select(Player).where(Player.id == player_id)
    )
    player = result.scalar_one_or_none()
    if player is None:
        return

    if event_type == EventType.TRAVEL_ARRIVE:
        route_minutes = 0
        reward_events: list[dict[str, Any]] = []
        location = None
        if player.current_location_id and not player.current_location_id.endswith("_home"):
            route_minutes = calculate_travel_time_minutes(player, player.current_location_id)
            location = game_data.locations.get(player.current_location_id)
        travel_result = add_skill_experience(player, "travel", calculate_travel_xp(route_minutes))
        if location is not None:
            player.travel_arrivals_total += 1
            if location.region_id != player.home_region:
                player.cross_region_arrivals_total += 1

        player.current_state = PlayerState.SHOOTING
        _, reward_events = await get_achievement_payload(session, player, award_new=True)
        await ws_manager.send_to_player(player_id, {
            "type": "travel_arrived",
            "data": {
                "location_id": player.current_location_id,
                "next_tick_at": get_next_tick_at().isoformat(),
                "skill_gains": build_skill_gain_payload([travel_result] if travel_result else []),
                "reward_events": reward_events,
            },
            "player": await build_player_runtime_dict(session, player),
        })

    elif event_type in (EventType.AUTO_RETURN, EventType.MANUAL_RETURN):
        route_minutes = 0
        if player.current_location_id and not player.current_location_id.endswith("_home"):
            route_minutes = calculate_return_time_minutes(player, player.current_location_id)
        packing_result = add_skill_experience(player, "packing", calculate_packing_xp(player))
        travel_result = add_skill_experience(player, "travel", calculate_travel_xp(route_minutes))
        player.current_state = PlayerState.HOME
        player.current_location_id = None
        refill_home_supplies(player)
        carry_weight, carry_capacity, carry_load_ratio, food_drain_rate = get_carry_weight_summary(player)
        await ws_manager.send_to_player(player_id, {
            "type": "returned_home",
            "data": {
                "message": "已安全返回家中！",
                "battery": player.battery_current,
                "food": player.food_current,
                "storage_card_used": player.storage_card_used,
                "carry_weight": carry_weight,
                "carry_capacity": carry_capacity,
                "carry_load_ratio": carry_load_ratio,
                "food_drain_rate": food_drain_rate,
                "next_tick_at": get_next_tick_at().isoformat(),
                "skill_gains": build_skill_gain_payload(
                    [result for result in (packing_result, travel_result) if result is not None]
                ),
            },
            "player": await build_player_runtime_dict(session, player),
        })


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan: startup and shutdown."""
    # Startup
    settings = get_settings()
    setup_logging(debug=settings.debug)
    game_data.load_all()
    await init_db()

    # Ensure birds art directory exists
    settings = get_settings()
    (settings.data_dir / "birds").mkdir(parents=True, exist_ok=True)
    (settings.data_dir / "equipment").mkdir(parents=True, exist_ok=True)

    async with async_session_factory() as session:
        await event_scheduler.load_pending(session)

    # Start background tasks
    tick_task = asyncio.create_task(tick_loop())
    event_task = asyncio.create_task(event_processor_loop())
    art_task = asyncio.create_task(art_render_loop())

    yield

    # Shutdown
    tick_task.cancel()
    event_task.cancel()
    art_task.cancel()


app = FastAPI(
    title="Birdollect!",
    description="A bird photography idle web game",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Restrict in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(auth.router)
app.include_router(game.router)
app.include_router(ws.router)

# Serve data/ directory as static files (includes birds/ card art)
_data_dir = get_settings().data_dir
app.mount("/data", StaticFiles(directory=str(_data_dir)), name="data")


@app.get("/")
async def root() -> dict[str, str]:
    """Health check endpoint."""
    return {"message": "Birdollect! API is running 🐦"}
