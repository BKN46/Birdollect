"""Game action business logic shared by HTTP routes and WebSocket handler.

Each function takes an AsyncSession + parameters and returns a result dict.
Raises GameActionError on validation failures.
"""

import math
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.events import EventType
from app.models.player import Player, PlayerBirdDexEntry, PlayerCardStack, PlayerState
from app.services.card_art import ensure_card_art, get_art_url_if_ready
from app.services.encounter import calculate_card_rarity_score
from app.services.equipment_art import ensure_equipment_art, get_equipment_art_url_if_ready
from app.services.event_scheduler import event_scheduler
from app.services.game_data import game_data
from app.services.tick_state import get_next_tick_at

DEFAULT_STORAGE_CARD_CAPACITY = 512
LEGACY_DEFAULT_STORAGE_CARD_CAPACITY = 65536
MAX_STORAGE_CARD_UPGRADE_CAPACITY = 131072
DEFAULT_BATTERY_MAX = 60
DEFAULT_FOOD_MAX = 60
DEFAULT_HARD_DRIVE_CAPACITY = 8192
LEGACY_DEFAULT_HARD_DRIVE_CAPACITY = 65536
BASE_HOME_FOOD_REFILL = 60
TEMPLATES_PER_BEHAVIOR = 3
STARTER_BACKPACK_ID = "backpack_starter"
EQUIPMENT_SLOTS = {"camera", "lens", "clothing", "backpack"}
BACKPACK_STORAGE_UNIT_MB = 4096
BACKPACK_BATTERY_UNIT = 5
BACKPACK_FOOD_UNIT = 5
STARTER_EQUIPMENT_IDS = {
    "cellphone_basic",
    "lens_starter",
    "clothing_starter",
    STARTER_BACKPACK_ID,
}


class GameActionError(Exception):
    """Raised when a game action fails validation."""

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


# ── Helpers ──────────────────────────────────────────────


async def _get_player(player_id: int, session: AsyncSession) -> Player:
    result = await session.execute(select(Player).where(Player.id == player_id))
    player = result.scalar_one_or_none()
    if player is None:
        raise GameActionError("Player not found")
    _normalize_player_state(player)
    return player


def _split_csv_values(raw: str) -> set[str]:
    return {value for value in raw.split(",") if value}


def _serialize_csv_values(values: set[str]) -> str:
    return ",".join(sorted(values))


def _get_owned_equipment_ids(player: Player) -> set[str]:
    return _split_csv_values(player.owned_equipment)


def _get_equipped_item_id(player: Player, slot: str) -> str | None:
    if slot == "camera":
        return player.camera_id
    if slot == "lens":
        return player.lens_id
    if slot == "clothing":
        return player.clothing_id
    if slot == "backpack":
        return player.backpack_id
    return None


def _set_equipped_item_id(player: Player, slot: str, item_id: str) -> None:
    if slot == "camera":
        player.camera_id = item_id
    elif slot == "lens":
        player.lens_id = item_id
    elif slot == "clothing":
        player.clothing_id = item_id
    elif slot == "backpack":
        player.backpack_id = item_id


def _get_backpack_bonuses(player: Player) -> tuple[int, int, int]:
    backpack_id = player.backpack_id or STARTER_BACKPACK_ID
    backpack = game_data.equipment.get(backpack_id)
    if backpack is None:
        return (0, 0, 0)

    return (
        int(backpack.stats.get("storage_bonus", 0)),
        int(backpack.stats.get("battery_bonus", 0)),
        int(backpack.stats.get("food_bonus", 0)),
    )


def _ceil_capacity_units(value: int, step: int) -> int:
    if value <= 0:
        return 0
    return math.ceil(value / step)


def _get_permanent_storage_capacity(player: Player) -> int:
    return DEFAULT_STORAGE_CARD_CAPACITY + player.storage_card_bonus


def get_backpack_capacity_summary(player: Player) -> tuple[int, int]:
    storage_remaining = max(0, player.storage_card_capacity - player.storage_card_used)
    remaining = (
        _ceil_capacity_units(storage_remaining, BACKPACK_STORAGE_UNIT_MB)
        + _ceil_capacity_units(player.battery_current, BACKPACK_BATTERY_UNIT)
        + _ceil_capacity_units(player.food_current, BACKPACK_FOOD_UNIT)
    )
    total = (
        _ceil_capacity_units(player.storage_card_capacity, BACKPACK_STORAGE_UNIT_MB)
        + _ceil_capacity_units(player.battery_max, BACKPACK_BATTERY_UNIT)
        + _ceil_capacity_units(player.food_max, BACKPACK_FOOD_UNIT)
    )
    return remaining, total


def _recalculate_supply_limits(player: Player) -> None:
    storage_bonus, battery_bonus, food_bonus = _get_backpack_bonuses(player)
    player.storage_card_capacity = (
        DEFAULT_STORAGE_CARD_CAPACITY + player.storage_card_bonus + storage_bonus
    )
    player.battery_max = DEFAULT_BATTERY_MAX + player.battery_capacity_bonus + battery_bonus
    player.food_max = DEFAULT_FOOD_MAX + player.food_capacity_bonus + food_bonus
    player.battery_current = min(player.battery_current, player.battery_max)
    player.food_current = min(player.food_current, player.food_max)


def refill_home_supplies(player: Player) -> None:
    player.battery_current = player.battery_max
    player.food_current = min(player.food_max, max(player.food_current, BASE_HOME_FOOD_REFILL))
    player.storage_card_used = 0


def _normalize_player_state(player: Player) -> None:
    if not player.backpack_id:
        player.backpack_id = STARTER_BACKPACK_ID

    owned_equipment = {
        equipment_id
        for equipment_id in _get_owned_equipment_ids(player)
        if equipment_id in game_data.equipment and game_data.equipment[equipment_id].slot in EQUIPMENT_SLOTS
    }
    owned_equipment.update(STARTER_EQUIPMENT_IDS)
    for equipped_item_id in (
        player.camera_id,
        player.lens_id,
        player.clothing_id,
        player.backpack_id,
    ):
        if equipped_item_id:
            owned_equipment.add(equipped_item_id)

    player.owned_equipment = _serialize_csv_values(owned_equipment)

    backpack_storage_bonus, backpack_battery_bonus, backpack_food_bonus = _get_backpack_bonuses(player)
    if (
        player.storage_card_bonus == 0
        and player.storage_card_capacity == LEGACY_DEFAULT_STORAGE_CARD_CAPACITY + backpack_storage_bonus
    ):
        player.storage_card_capacity = DEFAULT_STORAGE_CARD_CAPACITY + backpack_storage_bonus
    if player.storage_card_bonus == 0 and player.storage_card_capacity > 0:
        player.storage_card_bonus = max(
            0,
            player.storage_card_capacity - DEFAULT_STORAGE_CARD_CAPACITY - backpack_storage_bonus,
        )
    if player.battery_capacity_bonus == 0 and player.battery_max > 0:
        player.battery_capacity_bonus = max(
            0,
            player.battery_max - DEFAULT_BATTERY_MAX - backpack_battery_bonus,
        )
    if player.food_capacity_bonus == 0 and player.food_max > 0:
        player.food_capacity_bonus = max(
            0,
            player.food_max - DEFAULT_FOOD_MAX - backpack_food_bonus,
        )

    if (
        player.hard_drive_capacity == LEGACY_DEFAULT_HARD_DRIVE_CAPACITY
        and player.hard_drive_used <= DEFAULT_HARD_DRIVE_CAPACITY
    ):
        player.hard_drive_capacity = DEFAULT_HARD_DRIVE_CAPACITY
    player.hard_drive_capacity = max(player.hard_drive_capacity, player.hard_drive_used, DEFAULT_HARD_DRIVE_CAPACITY)

    _recalculate_supply_limits(player)


def build_player_dict(player: Player) -> dict[str, Any]:
    """Build a plain dict from a Player ORM object (matches frontend Player type)."""
    _normalize_player_state(player)
    backpack_capacity_remaining, backpack_capacity_total = get_backpack_capacity_summary(player)
    skills: dict[str, dict[str, float]] = {}
    for skill in player.skills:
        skills[skill.skill_type] = {
            "level": float(skill.level),
            "experience": skill.experience,
        }
    return {
        "id": player.id,
        "username": player.username,
        "home_region": player.home_region,
        "current_state": player.current_state,
        "current_location_id": player.current_location_id,
        "likes": player.likes,
        "money": player.money,
        "camera_id": player.camera_id,
        "lens_id": player.lens_id,
        "clothing_id": player.clothing_id,
        "backpack_id": player.backpack_id,
        "owned_equipment": sorted(_get_owned_equipment_ids(player)),
        "storage_card_capacity": player.storage_card_capacity,
        "storage_card_used": player.storage_card_used,
        "battery_max": player.battery_max,
        "battery_current": player.battery_current,
        "food_max": player.food_max,
        "food_current": player.food_current,
        "backpack_capacity_remaining": backpack_capacity_remaining,
        "backpack_capacity_total": backpack_capacity_total,
        "hard_drive_capacity": player.hard_drive_capacity,
        "hard_drive_used": player.hard_drive_used,
        "last_tick_at": player.last_tick_at.isoformat(),
        "next_tick_at": get_next_tick_at().isoformat(),
        "skills": skills,
    }


def _format_mb_label(size_mb: int) -> str:
    """Format a storage size in MB into a compact GB/TB label."""
    if size_mb >= 1024 * 1024:
        tb = size_mb / (1024 * 1024)
        return f"{tb:.0f}TB" if tb.is_integer() else f"{tb:.1f}TB"

    if size_mb < 1024:
        return f"{size_mb}MB"

    gb = size_mb / 1024
    return f"{gb:.0f}GB" if gb.is_integer() else f"{gb:.1f}GB"


def _get_skill_level(player: Player, skill_type: str) -> int:
    """Read a player's level for a named skill."""
    for skill in player.skills:
        if skill.skill_type == skill_type:
            return skill.level
    return 1


def _ensure_stack_rarity_score(stack: PlayerCardStack) -> int:
    if stack.rarity_score > 0:
        return stack.rarity_score

    stack.rarity_score = calculate_card_rarity_score(
        stack.card_rarity,
        stack.bird_id,
        stack.behavior_id,
        1.0,
    )
    return stack.rarity_score


def _get_player_discovered_species_ids(player: Player) -> set[str]:
    discovered = {entry.bird_id for entry in player.dex_entries}
    discovered.update(stack.bird_id for stack in player.card_stacks)
    return discovered


def _get_collection_ratio(player: Player, total_species: int) -> float:
    if total_species <= 0:
        return 0.0
    return round(len(_get_player_discovered_species_ids(player)) / total_species * 100, 1)


def _get_best_card_summary(player: Player) -> dict[str, Any] | None:
    best_stack: PlayerCardStack | None = None
    best_score = -1
    for stack in player.card_stacks:
        score = _ensure_stack_rarity_score(stack)
        if score > best_score:
            best_stack = stack
            best_score = score
            continue
        if best_stack is not None and score == best_score and stack.last_obtained_at > best_stack.last_obtained_at:
            best_stack = stack

    if best_stack is None:
        return None

    return {
        "display_name": best_stack.display_name,
        "card_rarity": best_stack.card_rarity,
        "rarity_score": best_score,
    }


def _calculate_leaderboard_score(
    skill_total_level: int,
    likes: int,
    money: int,
    collection_ratio: float,
    best_card_score: int,
) -> int:
    return int(round(
        skill_total_level * 12
        + collection_ratio * 25
        + best_card_score * 2
        + math.log10(likes + 1) * 120
        + math.log10(money + 1) * 90
    ))


def _build_shop_item_dict(player: Player, item_id: str) -> dict[str, Any] | None:
    """Build a frontend-facing shop item payload from static equipment data."""
    item = game_data.equipment.get(item_id)
    if item is None:
        return None

    _normalize_player_state(player)

    requirements: list[str] = []
    affordable = player.money >= item.price
    requirements_met = True
    can_purchase = affordable
    owned_equipment_ids = _get_owned_equipment_ids(player)
    is_owned = item.id in owned_equipment_ids

    money_requirement = item.unlock_requirements.get("money")
    if isinstance(money_requirement, int) and player.money < money_requirement:
        can_purchase = False

    skill_requirement_map = {
        "aesthetics_level": "aesthetics",
        "telephoto_level": "telephoto",
        "stealth_level": "stealth",
        "packing_level": "packing",
    }
    for req_key, skill_type in skill_requirement_map.items():
        raw_level = item.unlock_requirements.get(req_key)
        if isinstance(raw_level, int):
            current_level = _get_skill_level(player, skill_type)
            if current_level < raw_level:
                requirements_met = False
                can_purchase = False
            skill_name = game_data.skills.get(skill_type)
            skill_label = skill_name.name_cn if skill_name is not None else skill_type
            requirements.append(f"{skill_label} Lv.{raw_level}")

    current_storage_capacity = _get_permanent_storage_capacity(player)
    stat_descriptions: list[str] = []
    if "camera_quality" in item.stats:
        stat_descriptions.append(f"画质 {item.stats['camera_quality']:.1f}")
    if "lens_reach" in item.stats:
        stat_descriptions.append(f"远距 {item.stats['lens_reach']:.1f}")
    if "clothing_stealth" in item.stats:
        stat_descriptions.append(f"隐匿 +{item.stats['clothing_stealth']:.1f}")
    if "storage_capacity" in item.stats:
        target_capacity = min(int(item.stats["storage_capacity"]), MAX_STORAGE_CARD_UPGRADE_CAPACITY)
        stat_descriptions.append(f"扩容至 {_format_mb_label(target_capacity)} 存储卡容量")
        if current_storage_capacity >= target_capacity:
            can_purchase = False
    if "storage_bonus" in item.stats:
        label = "携带存储上限" if item.slot == "backpack" else "存储卡容量"
        stat_descriptions.append(f"+{_format_mb_label(int(item.stats['storage_bonus']))} {label}")
    if "battery_bonus" in item.stats:
        label = "携带电量上限" if item.slot == "backpack" else "电池上限"
        stat_descriptions.append(f"+{int(item.stats['battery_bonus'])} {label}")
    if "food_bonus" in item.stats:
        if item.slot == "backpack":
            stat_descriptions.append(f"+{int(item.stats['food_bonus'])} 食物携带上限")
        elif item.slot == "supply":
            stat_descriptions.append(f"补充 {int(item.stats['food_bonus'])} 食物")
        else:
            stat_descriptions.append(f"+{int(item.stats['food_bonus'])} 食物上限")
    if "hard_drive_capacity" in item.stats:
        target_capacity = int(item.stats["hard_drive_capacity"])
        stat_descriptions.append(f"扩容至 {_format_mb_label(target_capacity)} 硬盘空间")
        if player.hard_drive_capacity >= target_capacity:
            can_purchase = False
    if "hard_drive_bonus" in item.stats:
        stat_descriptions.append(f"+{_format_mb_label(int(item.stats['hard_drive_bonus']))} 硬盘空间")

    equipped = _get_equipped_item_id(player, item.slot) == item.id if item.slot in EQUIPMENT_SLOTS else False
    if equipped:
        can_purchase = False
    elif item.slot in EQUIPMENT_SLOTS:
        can_purchase = requirements_met and (is_owned or affordable)

    return {
        "id": item.id,
        "name_cn": item.name_cn,
        "slot": item.slot,
        "tier": item.tier,
        "price": item.price,
        "description": " · ".join(stat_descriptions),
        "requirements": requirements,
        "is_equipped": equipped,
        "is_owned": is_owned,
        "affordable": affordable,
        "requirements_met": requirements_met,
        "can_purchase": can_purchase,
    }


# ── Actions ──────────────────────────────────────────────


async def do_travel(
    session: AsyncSession, player_id: int, location_id: str
) -> dict[str, Any]:
    """Start traveling to a new location. Returns travel info dict."""
    player = await _get_player(player_id, session)

    if player.current_state != PlayerState.HOME:
        raise GameActionError("Must be at home to start travel")

    location = game_data.locations.get(location_id)
    if location is None:
        raise GameActionError("Location not found")

    # Travel skill modifier
    travel_skill = 1
    for skill in player.skills:
        if skill.skill_type == "travel":
            travel_skill = skill.level
            break

    travel_modifier = max(0.5, 1.0 - 0.02 * travel_skill)
    travel_minutes = max(1, int(location.travel_minutes * travel_modifier))

    # Cross-region penalty
    if location.region_id != player.home_region:
        travel_minutes = travel_minutes * 3

    player.current_state = PlayerState.TRAVELING
    player.current_location_id = location_id

    await event_scheduler.schedule_event(
        session=session,
        player_id=player.id,
        event_type=EventType.TRAVEL_ARRIVE,
        delay_minutes=travel_minutes,
        payload={"location_id": location_id},
    )

    return {
        "message": f"正在前往{location.name_cn}...",
        "destination": location.name_cn,
        "travel_minutes": travel_minutes,
    }


async def do_shoot_nearby(
    session: AsyncSession, player_id: int
) -> dict[str, str]:
    """Start shooting at home. Returns message dict."""
    player = await _get_player(player_id, session)

    if player.current_state != PlayerState.HOME:
        raise GameActionError("Must be at home to start nearby shooting")

    player.current_state = PlayerState.SHOOTING
    player.current_location_id = f"{player.home_region}_home"

    return {"message": "开始在家附近拍摄。"}


async def do_return_home(
    session: AsyncSession, player_id: int
) -> dict[str, str]:
    """Manually return home. Returns message dict."""
    player = await _get_player(player_id, session)

    if player.current_state == PlayerState.HOME:
        raise GameActionError("Already at home")

    await event_scheduler.cancel_player_events(session, player.id)

    if player.current_location_id and not player.current_location_id.endswith("_home"):
        location = game_data.locations.get(player.current_location_id)
        if location:
            return_minutes = max(1, location.travel_minutes // 2)
            player.current_state = PlayerState.RETURNING
            await event_scheduler.schedule_event(
                session=session,
                player_id=player.id,
                event_type=EventType.MANUAL_RETURN,
                delay_minutes=return_minutes,
            )
            return {"message": f"正在返回家中，预计 {return_minutes} 分钟到达。"}

    # Nearby or unknown → instant return
    player.current_state = PlayerState.HOME
    player.current_location_id = None
    refill_home_supplies(player)

    return {"message": "已返回家中，电池已充满，食物已补给。"}


async def do_get_status(
    session: AsyncSession, player_id: int
) -> dict[str, Any]:
    """Get player shooting status."""
    player = await _get_player(player_id, session)
    return {
        "state": player.current_state,
        "location_id": player.current_location_id,
        "battery": player.battery_current,
        "food": player.food_current,
        "storage_remaining": player.storage_card_capacity - player.storage_card_used,
    }


def do_get_regions() -> list[dict[str, object]]:
    """Get all regions and locations."""
    regions: list[dict[str, object]] = []
    for region in game_data.regions.values():
        locations = [
            {
                "id": loc.id,
                "name": loc.name,
                "name_cn": loc.name_cn,
                "location_type": loc.location_type,
                "travel_minutes": loc.travel_minutes,
                "scene_tags": loc.scene_tags,
            }
            for loc in region.locations
        ]
        regions.append({
            "id": region.id,
            "name": region.name,
            "name_cn": region.name_cn,
            "is_starter": region.is_starter,
            "locations": locations,
        })
    return regions


async def do_get_shop(
    session: AsyncSession, player_id: int
) -> dict[str, Any]:
    """Get shop categories and items for the current player."""
    player = await _get_player(player_id, session)

    categories: list[dict[str, Any]] = []
    for category in game_data.shop_categories.values():
        items: list[dict[str, Any]] = []
        for item_id in category.items:
            item_dict = _build_shop_item_dict(player, item_id)
            if item_dict is not None:
                image_url = get_equipment_art_url_if_ready(item_id)
                if image_url is None:
                    await ensure_equipment_art(session, item_id)
                item_dict["image_url"] = image_url
                item_dict["image_status"] = "ready" if image_url else "preparing"
                items.append(item_dict)
        categories.append({
            "id": category.id,
            "name_cn": category.name_cn,
            "items": items,
        })

    return {"categories": categories}


async def do_purchase_item(
    session: AsyncSession,
    player_id: int,
    item_id: str,
) -> dict[str, Any]:
    """Purchase and apply an equipment/shop item."""
    player = await _get_player(player_id, session)
    item = game_data.equipment.get(item_id)
    if item is None:
        raise GameActionError("Item not found")

    item_dict = _build_shop_item_dict(player, item_id)
    if item_dict is None:
        raise GameActionError("Item not found")
    if item_dict["is_equipped"]:
        raise GameActionError("该装备已在使用中")
    if not item_dict["can_purchase"]:
        raise GameActionError("当前无法购买该物品")
    should_charge = not item_dict["is_owned"] or item.slot not in EQUIPMENT_SLOTS
    if should_charge and player.money < item.price:
        raise GameActionError("金钱不足")

    if should_charge:
        player.money -= item.price

    if item.slot in EQUIPMENT_SLOTS:
        owned_equipment_ids = _get_owned_equipment_ids(player)
        owned_equipment_ids.add(item.id)
        player.owned_equipment = _serialize_csv_values(owned_equipment_ids)
        _set_equipped_item_id(player, item.slot, item.id)
        if item.slot == "backpack":
            _recalculate_supply_limits(player)

        message = f"已购买并装备 {item.name_cn}" if should_charge else f"已切换至 {item.name_cn}"
        return {
            "message": message,
            "item_id": item.id,
        }

    elif item.slot == "supply":
        if "storage_capacity" in item.stats:
            target_capacity = min(int(item.stats["storage_capacity"]), MAX_STORAGE_CARD_UPGRADE_CAPACITY)
            if target_capacity > _get_permanent_storage_capacity(player):
                player.storage_card_bonus = target_capacity - DEFAULT_STORAGE_CARD_CAPACITY
                _recalculate_supply_limits(player)
        if "storage_bonus" in item.stats:
            player.storage_card_bonus += int(item.stats["storage_bonus"])
            _recalculate_supply_limits(player)
        if "battery_bonus" in item.stats:
            bonus = int(item.stats["battery_bonus"])
            player.battery_capacity_bonus += bonus
            _recalculate_supply_limits(player)
            player.battery_current = min(player.battery_max, player.battery_current + bonus)
        if "food_bonus" in item.stats:
            player.food_current = min(
                player.food_max,
                player.food_current + int(item.stats["food_bonus"]),
            )
    elif item.slot == "hard_drive":
        target_capacity = int(item.stats.get("hard_drive_capacity", 0))
        player.hard_drive_capacity = max(player.hard_drive_capacity, target_capacity)
    else:
        raise GameActionError("Unsupported item type")

    return {
        "message": f"已购买 {item.name_cn}",
        "item_id": item.id,
    }


async def do_get_dex(
    session: AsyncSession, player_id: int
) -> dict[str, Any]:
    """Get bird dex data."""
    player = await _get_player(player_id, session)

    existing_entries = {entry.bird_id: entry for entry in player.dex_entries}
    discovered_from_stacks: dict[str, dict[str, set[str]]] = {}
    first_seen_from_stacks: dict[str, str] = {}
    checked_assets: set[str] = set()
    cards_by_bird_behavior: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for stack in player.card_stacks:
        bird_discovery = discovered_from_stacks.setdefault(
            stack.bird_id,
            {"behaviors": set(), "templates": set(), "rarities": set()},
        )
        bird_discovery["behaviors"].add(stack.behavior_id)
        bird_discovery["templates"].add(f"{stack.behavior_id}-{stack.template_number}")
        bird_discovery["rarities"].add(stack.card_rarity)

        first_seen = stack.first_obtained_at.isoformat()
        saved_first_seen = first_seen_from_stacks.get(stack.bird_id)
        if saved_first_seen is None or first_seen < saved_first_seen:
            first_seen_from_stacks[stack.bird_id] = first_seen

        asset_key = f"{stack.bird_id}-{stack.behavior_id}-{stack.template_number}"
        if asset_key not in checked_assets:
            await ensure_card_art(
                session,
                stack.bird_id,
                stack.behavior_id,
                stack.template_number,
            )
            checked_assets.add(asset_key)

        image_url = get_art_url_if_ready(
            stack.bird_id,
            stack.behavior_id,
            stack.template_number,
        )
        cards_by_bird_behavior.setdefault((stack.bird_id, stack.behavior_id), []).append({
            "id": stack.id,
            "template_number": stack.template_number,
            "card_rarity": stack.card_rarity,
            "display_name": stack.display_name,
            "image_url": image_url,
            "image_status": "ready" if image_url else "preparing",
            "rarity_score": _ensure_stack_rarity_score(stack),
            "file_size": stack.file_size,
            "quantity": stack.quantity,
            "like_value": stack.like_value,
            "money_value": stack.money_value,
        })

    for bird_id, derived in discovered_from_stacks.items():
        if bird_id in existing_entries:
            continue

        synthesized = PlayerBirdDexEntry(
            player_id=player.id,
            bird_id=bird_id,
            discovered_behaviors=",".join(sorted(derived["behaviors"])),
            discovered_templates=",".join(sorted(derived["templates"])),
            discovered_rarities=",".join(sorted(derived["rarities"])),
        )
        session.add(synthesized)
        existing_entries[bird_id] = synthesized

    total_species = len(game_data.birds)
    discovered = len(existing_entries)
    entries: list[dict[str, Any]] = []
    for bird_id, entry in existing_entries.items():
        bird = game_data.birds.get(bird_id)
        if bird is None:
            continue

        discovered_behaviors = sorted(_split_csv_values(entry.discovered_behaviors)) or sorted(discovered_from_stacks.get(bird_id, {}).get("behaviors", set()))
        discovered_templates = sorted(_split_csv_values(entry.discovered_templates)) or sorted(discovered_from_stacks.get(bird_id, {}).get("templates", set()))
        discovered_rarities = sorted(_split_csv_values(entry.discovered_rarities)) or sorted(discovered_from_stacks.get(bird_id, {}).get("rarities", set()))

        behaviors: list[dict[str, Any]] = []
        owned_card_count = 0
        for behavior_id in bird.behaviors:
            behavior = game_data.behaviors.get(behavior_id)
            if behavior is None:
                continue

            cards: list[dict[str, Any]] = list(
                cards_by_bird_behavior.get((entry.bird_id, behavior_id), [])
            )
            cards.sort(key=lambda card: (card["template_number"], card["card_rarity"], card["id"]))
            owned_quantity = sum(int(card["quantity"]) for card in cards)
            unlocked_templates = sum(
                1 for template_key in discovered_templates if template_key.startswith(f"{behavior_id}-")
            )
            owned_card_count += owned_quantity
            behaviors.append({
                "behavior_id": behavior_id,
                "name_cn": behavior.name_cn,
                "name_en": behavior.name,
                "discovered": behavior_id in discovered_behaviors,
                "owned_card_count": owned_quantity,
                "unlocked_template_count": unlocked_templates,
                "total_template_count": TEMPLATES_PER_BEHAVIOR,
                "cards": cards,
            })

        total_behavior_count = len(bird.behaviors)
        total_unlock_count = total_behavior_count * TEMPLATES_PER_BEHAVIOR

        entries.append({
            "bird_id": bird_id,
            "name_cn": bird.name_cn,
            "name_en": bird.name_en,
            "scientific_name": bird.scientific_name,
            "iucn_level": bird.iucn_level,
            "gameplay_rarity": bird.gameplay_rarity,
            "discovered_behaviors": discovered_behaviors,
            "discovered_templates": discovered_templates,
            "discovered_rarities": discovered_rarities,
            "discovered_behavior_count": len(discovered_behaviors),
            "total_behavior_count": total_behavior_count,
            "unlocked_card_count": len(discovered_templates),
            "total_unlock_count": total_unlock_count,
            "owned_card_count": owned_card_count,
            "behaviors": behaviors,
            "first_seen_at": entry.first_seen_at.isoformat() if entry.first_seen_at else first_seen_from_stacks.get(bird_id, ""),
        })

    entries.sort(key=_dex_entry_sort_key)

    return {
        "total_species": total_species,
        "discovered": discovered,
        "completion_rate": round(discovered / total_species * 100, 1) if total_species > 0 else 0,
        "entries": entries,
    }


async def do_sell_cards(
    session: AsyncSession,
    player_id: int,
    card_stack_ids: list[int],
    quantities: list[int],
) -> dict[str, int]:
    """Sell card stacks. Returns sell summary."""
    player = await _get_player(player_id, session)

    if player.current_state != PlayerState.HOME:
        raise GameActionError("Must be at home to sell cards")

    if len(card_stack_ids) != len(quantities):
        raise GameActionError("card_stack_ids and quantities must have same length")

    total_likes = 0
    total_money = 0
    cards_sold = 0
    storage_freed = 0

    for stack_id, qty in zip(card_stack_ids, quantities, strict=True):
        result = await session.execute(
            select(PlayerCardStack).where(
                PlayerCardStack.id == stack_id,
                PlayerCardStack.player_id == player_id,
            )
        )
        stack = result.scalar_one_or_none()
        if stack is None or stack.is_locked:
            continue

        sell_qty = min(qty, stack.quantity)
        if sell_qty <= 0:
            continue

        total_likes += stack.like_value * sell_qty
        total_money += stack.money_value * sell_qty
        storage_freed += stack.file_size * sell_qty
        cards_sold += sell_qty

        stack.quantity -= sell_qty
        if stack.quantity <= 0:
            await session.delete(stack)

    player.likes += total_likes
    player.money += total_money
    player.hard_drive_used = max(0, player.hard_drive_used - storage_freed)

    return {
        "total_likes": total_likes,
        "total_money": total_money,
        "cards_sold": cards_sold,
        "storage_freed": storage_freed,
    }


async def do_get_inventory(
    session: AsyncSession, player_id: int
) -> dict[str, Any]:
    """Get player card inventory with art URLs."""
    player = await _get_player(player_id, session)

    stacks: list[dict[str, Any]] = []
    checked_assets: set[str] = set()
    for stack in player.card_stacks:
        asset_key = f"{stack.bird_id}-{stack.behavior_id}-{stack.template_number}"
        if asset_key not in checked_assets:
            await ensure_card_art(
                session,
                stack.bird_id,
                stack.behavior_id,
                stack.template_number,
            )
            checked_assets.add(asset_key)

        image_url = get_art_url_if_ready(
            stack.bird_id, stack.behavior_id, stack.template_number
        )
        bird = game_data.birds.get(stack.bird_id)
        behavior = game_data.behaviors.get(stack.behavior_id)
        stacks.append({
            "id": stack.id,
            "bird_id": stack.bird_id,
            "bird_name_cn": bird.name_cn if bird else stack.bird_id,
            "behavior_id": stack.behavior_id,
            "behavior_name_cn": behavior.name_cn if behavior else stack.behavior_id,
            "template_number": stack.template_number,
            "card_rarity": stack.card_rarity,
            "display_name": stack.display_name,
            "iucn_level": bird.iucn_level if bird else "LC",
            "region_id": stack.region_id,
            "quality": stack.quality,
            "rarity_score": _ensure_stack_rarity_score(stack),
            "like_value": stack.like_value,
            "money_value": stack.money_value,
            "file_size": stack.file_size,
            "quantity": stack.quantity,
            "is_locked": stack.is_locked,
            "image_url": image_url,
            "image_status": "ready" if image_url else "preparing",
            "first_obtained_at": stack.first_obtained_at.isoformat(),
            "last_obtained_at": stack.last_obtained_at.isoformat(),
        })

    return {
        "stacks": stacks,
        "hard_drive_used": player.hard_drive_used,
        "hard_drive_capacity": player.hard_drive_capacity,
    }


async def do_get_rankings(
    session: AsyncSession, player_id: int
) -> dict[str, Any]:
    """Get the global player leaderboard."""
    result = await session.execute(select(Player).order_by(Player.id))
    players = result.scalars().all()
    total_species = len(game_data.birds)

    entries: list[dict[str, Any]] = []
    for player in players:
        _normalize_player_state(player)
        skill_total_level = sum(skill.level for skill in player.skills)
        collection_ratio = _get_collection_ratio(player, total_species)
        best_card = _get_best_card_summary(player)
        best_card_score = int(best_card["rarity_score"]) if best_card is not None else 0
        leaderboard_score = _calculate_leaderboard_score(
            skill_total_level,
            player.likes,
            player.money,
            collection_ratio,
            best_card_score,
        )

        entries.append({
            "player_id": player.id,
            "username": player.username,
            "skill_total_level": skill_total_level,
            "likes": player.likes,
            "wealth": player.money,
            "collection_ratio": collection_ratio,
            "best_card": best_card,
            "leaderboard_score": leaderboard_score,
        })

    entries.sort(
        key=lambda entry: (
            int(entry["leaderboard_score"]),
            float(entry["collection_ratio"]),
            int(entry["skill_total_level"]),
            int(entry["likes"]),
            int(entry["wealth"]),
            int(entry["best_card"]["rarity_score"]) if entry["best_card"] is not None else 0,
        ),
        reverse=True,
    )

    player_rank = 0
    for index, entry in enumerate(entries, start=1):
        entry["rank"] = index
        entry["is_self"] = entry["player_id"] == player_id
        if entry["player_id"] == player_id:
            player_rank = index

    return {
        "player_rank": player_rank,
        "total_players": len(entries),
        "entries": entries,
    }


async def do_sync(
    session: AsyncSession, player_id: int
) -> dict[str, Any]:
    """Return full player state for session restore / sync."""
    player = await _get_player(player_id, session)
    return build_player_dict(player)


def _dex_entry_sort_key(item: dict[str, Any]) -> str:
    value = item.get("first_seen_at")
    return value if isinstance(value, str) else ""
