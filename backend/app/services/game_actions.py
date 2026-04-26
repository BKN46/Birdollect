"""Game action business logic shared by HTTP routes and WebSocket handler.

Each function takes an AsyncSession + parameters and returns a result dict.
Raises GameActionError on validation failures.
"""

from datetime import UTC, datetime
import math
from typing import Any, TypedDict

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.events import EventType, PendingEvent
from app.models.player import Player, PlayerBirdDexEntry, PlayerCardStack, PlayerState
from app.services.bird_art_reports import ISSUE_TYPE_LABELS, report_bird_art_issue
from app.services.card_art import ensure_card_art, get_art_url_if_ready, queue_card_art_regeneration
from app.services.card_story import ensure_card_story_state, get_public_card_story_status
from app.services.encounter import calculate_card_rarity_score, calculate_photo_file_size
from app.services.equipment_art import ensure_equipment_art, get_equipment_art_url_if_ready, queue_equipment_art_regeneration
from app.services.event_scheduler import event_scheduler
from app.services.game_data import Location, game_data
from app.services.progression import (
    build_today_top_cards_payload,
    get_achievement_payload,
    get_daily_bird_payload,
)
from app.services.skills import add_skill_experience, calculate_packing_xp
from app.services.tick_state import get_next_tick_at

DEFAULT_STORAGE_CARD_CAPACITY = 512
LEGACY_DEFAULT_STORAGE_CARD_CAPACITY = 65536
MAX_STORAGE_CARD_UPGRADE_CAPACITY = 131072
DEFAULT_BATTERY_MAX = 60
DEFAULT_FOOD_MAX = 60
DEFAULT_HARD_DRIVE_CAPACITY = 8192
BASE_HOME_FOOD_REFILL = 60
TEMPLATES_PER_BEHAVIOR = 3
STARTER_BACKPACK_ID = "backpack_starter"
EQUIPMENT_SLOTS = {"camera", "lens", "clothing", "backpack", "vehicle"}
DEFAULT_CARRY_CAPACITY = 7.5
BATTERY_WEIGHT_PER_UNIT = 0.03
FOOD_WEIGHT_PER_UNIT = 0.025
FOOD_DRAIN_LOAD_THRESHOLD = 0.7
FOOD_DRAIN_LOAD_SCALE = 1.8
MAX_FOOD_DRAIN_RATE = 2.5
ADMIN_USERNAME = "BKN"
TEMPLATE_LABELS = {1: "I", 2: "II", 3: "III"}
CARD_RARITY_MULTIPLIERS = {
    "normal": 1.0,
    "silver": 1.5,
    "gold": 3.0,
    "competition": 6.0,
    "collection": 15.0,
}
TRAVEL_SPEED_MULTIPLIERS = {
    "standard": 1,
    "train": 3,
    "plane": 5,
}
TRAVEL_TICKET_PRICE_FACTORS = {
    "train": 0.75,
    "plane": 1.5,
}
TRAVEL_TICKET_MIN_PRICES = {
    "train": 30,
    "plane": 120,
}
TRAVEL_MODE_LABELS = {
    "standard": "普通出发",
    "train": "车票",
    "plane": "机票",
}
CARD_RARITY_LABELS = {
    "normal": "普通",
    "silver": "银牌",
    "gold": "金牌",
    "competition": "竞赛级",
    "collection": "收藏级",
}
STARTER_EQUIPMENT_IDS = {
    "cellphone_basic",
    "lens_starter",
    "clothing_starter",
    STARTER_BACKPACK_ID,
}
settings = get_settings()


class GameActionError(Exception):
    """Raised when a game action fails validation."""

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


class ShootingProfileAttributeRow(TypedDict):
    section: str
    key: str
    label: str
    value_text: str
    effect_text: str
    tone: str


class ShootingProfileRarityRow(TypedDict):
    rarity: str
    label: str
    probability: float
    probability_text: str


class ShootingProfileData(TypedDict):
    attributes: list[ShootingProfileAttributeRow]
    rarity_distribution: list[ShootingProfileRarityRow]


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


def _get_equipment_sell_price(price: int) -> int:
    return max(0, price // 2)


def _get_equipped_item_id(player: Player, slot: str) -> str | None:
    if slot == "camera":
        return player.camera_id
    if slot == "lens":
        return player.lens_id
    if slot == "clothing":
        return player.clothing_id
    if slot == "backpack":
        return player.backpack_id
    if slot == "vehicle":
        return player.vehicle_id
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
    elif slot == "vehicle":
        player.vehicle_id = item_id


def _get_vehicle_travel_speed_multiplier(player: Player) -> float:
    vehicle_id = player.vehicle_id
    if not vehicle_id:
        return 1.0

    vehicle = game_data.equipment.get(vehicle_id)
    if vehicle is None or vehicle.slot != "vehicle":
        return 1.0

    return max(1.0, 1.0 + float(vehicle.stats.get("travel_speed_bonus", 0.0)))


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


def _get_battery_loadout(player: Player) -> int:
    return max(0, min(player.battery_loadout, player.battery_max))


def _get_effective_battery_weight_units(player: Player) -> int:
    if player.current_state == PlayerState.HOME:
        return _get_battery_loadout(player)
    return max(0, min(player.battery_current, player.battery_max))


def _apply_departure_battery_loadout(player: Player) -> None:
    player.battery_current = _get_battery_loadout(player)


def _round_weight(value: float) -> float:
    return round(max(0.0, value), 1)


def _get_permanent_storage_capacity(player: Player) -> int:
    return DEFAULT_STORAGE_CARD_CAPACITY + player.storage_card_bonus


def _get_skill_bonus_levels(player: Player, skill_type: str) -> int:
    return max(0, _get_skill_level(player, skill_type) - 1)


def build_equipment_stats(player: Player) -> dict[str, float]:
    """Combine numeric equipment stats so multi-slot bonuses use one shared source of truth."""
    equipment_stats: dict[str, float] = {}
    additive_keys = {
        "agility_bonus",
        "battery_drain",
        "clothing_stealth",
        "lens_handling_penalty",
        "lens_reach",
    }

    for item_id in (player.camera_id, player.lens_id, player.clothing_id):
        if not item_id:
            continue
        item = game_data.equipment.get(item_id)
        if item is None:
            continue

        for key, raw_value in item.stats.items():
            value = float(raw_value)
            if key in additive_keys:
                equipment_stats[key] = equipment_stats.get(key, 0.0) + value
            else:
                equipment_stats[key] = value

    if equipment_stats.get("battery_drain", 0.0) <= 0:
        equipment_stats["battery_drain"] = 1.0
    equipment_stats["battery_drain"] = round(
        float(equipment_stats["battery_drain"]) * settings.battery_drain_global_multiplier,
        2,
    )
    return equipment_stats


def _get_packing_capacity_multiplier(player: Player) -> float:
    return 1.0 + _get_skill_bonus_levels(player, "packing") / 100


def _format_percent(value: float) -> str:
    return f"{value * 100:.1f}%"


def _format_signed_percent(value: float) -> str:
    prefix = "+" if value > 0 else ""
    return f"{prefix}{value * 100:.1f}%"


def _describe_expected_drain(rate: float) -> str:
    effective_rate = max(1.0, rate)
    lower = int(math.floor(effective_rate))
    fractional = effective_rate - lower
    if fractional <= 0.0001:
        return f"每分钟固定消耗 {lower} 点"
    return (
        f"每分钟期望消耗 {effective_rate:.2f} 点；"
        f"{fractional * 100:.1f}% 概率消耗 {lower + 1} 点"
    )


def _build_rarity_distribution(aesthetics_level: int) -> list[ShootingProfileRarityRow]:
    base_probabilities = {
        "silver": 0.08,
        "gold": 0.015,
        "competition": 0.0045,
        "collection": 0.0005,
    }
    aesthetics_progress = min(max(0, aesthetics_level - 1) / 49.0, 1.0)
    multiplier = 1.0 + 2.0 * aesthetics_progress

    silver = base_probabilities["silver"] * multiplier
    gold = base_probabilities["gold"] * multiplier
    competition = base_probabilities["competition"] * multiplier
    collection = base_probabilities["collection"] * multiplier
    normal = 1.0 - (silver + gold + competition + collection)

    rarity_rows: list[ShootingProfileRarityRow] = []
    for rarity, probability in [
        ("normal", normal),
        ("silver", silver),
        ("gold", gold),
        ("competition", competition),
        ("collection", collection),
    ]:
        rarity_rows.append({
            "rarity": rarity,
            "label": CARD_RARITY_LABELS[rarity],
            "probability": probability,
            "probability_text": _format_percent(probability),
        })
    return rarity_rows


def get_carry_weight_summary(player: Player) -> tuple[float, float, float, float]:
    backpack_id = player.backpack_id or STARTER_BACKPACK_ID
    backpack = game_data.equipment.get(backpack_id)
    base_capacity = float(backpack.stats.get("carry_capacity", DEFAULT_CARRY_CAPACITY)) if backpack else DEFAULT_CARRY_CAPACITY
    carry_capacity = _round_weight(base_capacity * _get_packing_capacity_multiplier(player))

    equipment_weight = 0.0
    for item_id in (player.camera_id, player.lens_id):
        if not item_id:
            continue
        item = game_data.equipment.get(item_id)
        if item is None:
            continue
        equipment_weight += float(item.stats.get("weight", 0.0))

    supply_weight = (
        _get_effective_battery_weight_units(player) * BATTERY_WEIGHT_PER_UNIT
        + player.food_current * FOOD_WEIGHT_PER_UNIT
    )
    carry_weight = _round_weight(equipment_weight + supply_weight)
    carry_load_ratio = round(carry_weight / max(carry_capacity, 0.1), 3)
    overload_ratio = max(0.0, carry_load_ratio - FOOD_DRAIN_LOAD_THRESHOLD)
    base_food_drain_rate = min(MAX_FOOD_DRAIN_RATE, 1.0 + overload_ratio * FOOD_DRAIN_LOAD_SCALE)
    food_drain_rate = round(base_food_drain_rate * settings.food_drain_global_multiplier, 2)
    return carry_weight, carry_capacity, carry_load_ratio, food_drain_rate


def _build_shooting_profile(
    player: Player,
    carry_summary: tuple[float, float, float, float],
) -> ShootingProfileData:
    carry_weight, carry_capacity, carry_load_ratio, food_drain_rate = carry_summary
    equipment_stats = build_equipment_stats(player)
    backpack_id = player.backpack_id or STARTER_BACKPACK_ID
    backpack = game_data.equipment.get(backpack_id)
    base_carry_capacity = float(backpack.stats.get("carry_capacity", DEFAULT_CARRY_CAPACITY)) if backpack else DEFAULT_CARRY_CAPACITY

    equipment_weight = 0.0
    for item_id in (player.camera_id, player.lens_id):
        if not item_id:
            continue
        item = game_data.equipment.get(item_id)
        if item is None:
            continue
        equipment_weight += float(item.stats.get("weight", 0.0))

    scouting_level = _get_skill_level(player, "scouting")
    stealth_level = _get_skill_level(player, "stealth")
    snap_level = _get_skill_level(player, "snap")
    telephoto_level = _get_skill_level(player, "telephoto")
    aesthetics_level = _get_skill_level(player, "aesthetics")
    packing_level = _get_skill_level(player, "packing")

    scouting_bonus = _get_skill_bonus_levels(player, "scouting")
    stealth_bonus = _get_skill_bonus_levels(player, "stealth")
    snap_bonus = _get_skill_bonus_levels(player, "snap")
    telephoto_bonus = _get_skill_bonus_levels(player, "telephoto")
    packing_bonus = _get_skill_bonus_levels(player, "packing")

    first_encounter_chance = 0.6 + 0.01 * scouting_bonus
    second_encounter_chance = first_encounter_chance * 0.4
    third_encounter_chance = second_encounter_chance * 0.4

    encounter_effect_text = (
        f"三次遭遇判定 {min(first_encounter_chance, 1.0) * 100:.1f}% / "
        f"{second_encounter_chance * 100:.1f}% / {third_encounter_chance * 100:.1f}%"
    )
    if first_encounter_chance > 1.0:
        encounter_effect_text += f"，首次公式值 {first_encounter_chance * 100:.1f}% ，实际视为必遇"
    elif scouting_bonus > 0:
        encounter_effect_text += (
            f"，比 Lv.1 多 {_format_signed_percent(0.01 * scouting_bonus)} / "
            f"{_format_signed_percent(0.004 * scouting_bonus)} / "
            f"{_format_signed_percent(0.0016 * scouting_bonus)}"
        )

    clothing_stealth = float(equipment_stats.get("clothing_stealth", 0.0))
    lens_reach = float(equipment_stats.get("lens_reach", 0.0))
    agility_bonus = float(equipment_stats.get("agility_bonus", 0.0))
    lens_handling_penalty = float(equipment_stats.get("lens_handling_penalty", 0.0))
    battery_drain = float(equipment_stats.get("battery_drain", 1.0))
    camera_quality = float(equipment_stats.get("camera_quality", 1.0))
    battery_loadout = _get_battery_loadout(player)
    effective_battery = _get_effective_battery_weight_units(player)

    max_camera_quality = max(
        (
            float(item.stats.get("camera_quality", 0.0))
            for item in game_data.equipment.values()
            if item.slot == "camera"
        ),
        default=1.0,
    )
    camera_score_points = max(0.0, min(camera_quality / max(max_camera_quality, 0.1), 1.0)) * 150.0

    rarity_distribution = _build_rarity_distribution(aesthetics_level)
    high_rarity_total = sum(
        row["probability"]
        for row in rarity_distribution
        if row["rarity"] != "normal"
    )
    aesthetics_multiplier = 1.0 + 2.0 * min(max(0, aesthetics_level - 1) / 49.0, 1.0)

    if carry_load_ratio <= FOOD_DRAIN_LOAD_THRESHOLD:
        load_effect_text = (
            f"负重占比 {_format_percent(carry_load_ratio)}，尚未超过 "
            f"{_format_percent(FOOD_DRAIN_LOAD_THRESHOLD)} 的耗粮阈值"
        )
        load_tone = "neutral"
    else:
        load_effect_text = (
            f"负重占比 {_format_percent(carry_load_ratio)}，"
            f"已让食物消耗额外 +{(food_drain_rate - 1.0) * 100:.1f}%"
        )
        load_tone = "negative"

    attributes: list[ShootingProfileAttributeRow] = [
        {
            "section": "技能",
            "key": "scouting",
            "label": "寻鸟",
            "value_text": f"Lv.{scouting_level}",
            "effect_text": encounter_effect_text,
            "tone": "positive" if scouting_bonus > 0 else "neutral",
        },
        {
            "section": "技能",
            "key": "stealth",
            "label": "隐匿",
            "value_text": f"Lv.{stealth_level}",
            "effect_text": f"接近成功率 {_format_signed_percent(0.03 * stealth_bonus)}",
            "tone": "positive" if stealth_bonus > 0 else "neutral",
        },
        {
            "section": "技能",
            "key": "snap",
            "label": "抓拍",
            "value_text": f"Lv.{snap_level}",
            "effect_text": f"成片成功率 {_format_signed_percent(0.04 * snap_bonus)}",
            "tone": "positive" if snap_bonus > 0 else "neutral",
        },
        {
            "section": "技能",
            "key": "telephoto",
            "label": "长焦使用",
            "value_text": f"Lv.{telephoto_level}",
            "effect_text": f"成片成功率 {_format_signed_percent(0.03 * telephoto_bonus)}",
            "tone": "positive" if telephoto_bonus > 0 else "neutral",
        },
        {
            "section": "技能",
            "key": "aesthetics",
            "label": "审美",
            "value_text": f"Lv.{aesthetics_level}",
            "effect_text": (
                f"高稀有池倍率 x{aesthetics_multiplier:.2f}，"
                f"总高稀有概率 {_format_percent(high_rarity_total)}"
            ),
            "tone": "positive" if aesthetics_level > 1 else "neutral",
        },
        {
            "section": "技能",
            "key": "packing",
            "label": "收纳",
            "value_text": f"Lv.{packing_level}",
            "effect_text": (
                f"负重上限 {_format_signed_percent(packing_bonus / 100.0)}，"
                f"当前 {carry_capacity:.1f}kg"
            ),
            "tone": "positive" if packing_bonus > 0 else "neutral",
        },
        {
            "section": "装备",
            "key": "camera_quality",
            "label": "画质",
            "value_text": f"{camera_quality:.2f}",
            "effect_text": f"不改成片率；当前相机项最多提供 {camera_score_points:.1f} / 150 分稀有评分",
            "tone": "neutral",
        },
        {
            "section": "装备",
            "key": "agility_bonus",
            "label": "机身敏捷",
            "value_text": f"+{agility_bonus:.2f}",
            "effect_text": f"成片成功率 {_format_signed_percent(0.25 * agility_bonus)}",
            "tone": "positive" if agility_bonus > 0 else "neutral",
        },
        {
            "section": "装备",
            "key": "battery_drain",
            "label": "耗电倍率",
            "value_text": f"x{battery_drain:.2f}",
            "effect_text": _describe_expected_drain(battery_drain),
            "tone": "negative" if battery_drain > 1.0 else "neutral",
        },
        {
            "section": "装备",
            "key": "lens_reach",
            "label": "远距",
            "value_text": f"+{lens_reach:.2f}",
            "effect_text": (
                f"接近成功率 {_format_signed_percent(0.05 * lens_reach)}，"
                f"{('已启用' if lens_reach >= 0.3 else '未达到')}长焦经验阈值"
            ),
            "tone": "positive" if lens_reach > 0 else "neutral",
        },
        {
            "section": "装备",
            "key": "lens_handling_penalty",
            "label": "操控负担",
            "value_text": f"{lens_handling_penalty:.2f}",
            "effect_text": f"成片成功率 {_format_signed_percent(-0.15 * lens_handling_penalty)}",
            "tone": "negative" if lens_handling_penalty > 0 else "neutral",
        },
        {
            "section": "装备",
            "key": "clothing_stealth",
            "label": "服装隐匿",
            "value_text": f"+{clothing_stealth:.2f}",
            "effect_text": f"接近成功率 {_format_signed_percent(0.10 * clothing_stealth)}",
            "tone": "positive" if clothing_stealth > 0 else "neutral",
        },
        {
            "section": "装备",
            "key": "equipment_weight",
            "label": "器材重量",
            "value_text": f"{equipment_weight:.1f}kg",
            "effect_text": "直接计入当前负重，进而影响食物消耗压力",
            "tone": "neutral",
        },
        {
            "section": "负重与补给",
            "key": "current_load",
            "label": "当前负重",
            "value_text": f"{carry_weight:.1f} / {carry_capacity:.1f}kg",
            "effect_text": load_effect_text,
            "tone": load_tone,
        },
        {
            "section": "负重与补给",
            "key": "food_drain_rate",
            "label": "食物消耗",
            "value_text": f"x{food_drain_rate:.2f}",
            "effect_text": _describe_expected_drain(food_drain_rate),
            "tone": "negative" if food_drain_rate > 1.0 else "neutral",
        },
        {
            "section": "负重与补给",
            "key": "battery_max",
            "label": "电池上限",
            "value_text": str(player.battery_max),
            "effect_text": (
                f"{'当前出门装载' if player.current_state == PlayerState.HOME else '当前剩余'} "
                f"{battery_loadout if player.current_state == PlayerState.HOME else effective_battery} 点；"
                "只影响连续拍摄时长，不直接改变成功率"
            ),
            "tone": "neutral",
        },
        {
            "section": "负重与补给",
            "key": "food_max",
            "label": "食物上限",
            "value_text": str(player.food_max),
            "effect_text": "只影响连续拍摄时长，不直接改变成功率",
            "tone": "neutral",
        },
        {
            "section": "负重与补给",
            "key": "base_carry_capacity",
            "label": "背包基础负重",
            "value_text": f"{base_carry_capacity:.1f}kg",
            "effect_text": f"结合收纳技能后，当前可用上限 {carry_capacity:.1f}kg",
            "tone": "positive",
        },
        {
            "section": "存储",
            "key": "storage_card_capacity",
            "label": "存储卡",
            "value_text": _format_mb_label(player.storage_card_capacity),
            "effect_text": (
                f"当前已用 {_format_mb_label(player.storage_card_used)}，"
                f"剩余 {_format_mb_label(max(0, player.storage_card_capacity - player.storage_card_used))}"
            ),
            "tone": "neutral",
        },
        {
            "section": "存储",
            "key": "hard_drive_capacity",
            "label": "硬盘空间",
            "value_text": _format_mb_label(player.hard_drive_capacity),
            "effect_text": (
                f"当前已用 {_format_mb_label(player.hard_drive_used)}，"
                f"剩余 {_format_mb_label(max(0, player.hard_drive_capacity - player.hard_drive_used))}"
            ),
            "tone": "neutral",
        },
    ]

    return {
        "attributes": attributes,
        "rarity_distribution": rarity_distribution,
    }


def _recalculate_supply_limits(player: Player) -> None:
    storage_bonus, battery_bonus, food_bonus = _get_backpack_bonuses(player)
    player.storage_card_capacity = (
        DEFAULT_STORAGE_CARD_CAPACITY + player.storage_card_bonus + storage_bonus
    )
    player.battery_max = DEFAULT_BATTERY_MAX + player.battery_capacity_bonus + battery_bonus
    player.food_max = DEFAULT_FOOD_MAX + player.food_capacity_bonus + food_bonus
    player.battery_current = min(player.battery_current, player.battery_max)
    player.battery_loadout = _get_battery_loadout(player)
    player.food_current = max(player.food_current, 0)


def refill_home_supplies(player: Player) -> None:
    player.battery_current = player.battery_max
    player.food_current = max(player.food_current, player.food_max)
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
        player.vehicle_id,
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

    player.hard_drive_capacity = max(player.hard_drive_capacity, player.hard_drive_used, DEFAULT_HARD_DRIVE_CAPACITY)

    _recalculate_supply_limits(player)


def build_player_dict(player: Player) -> dict[str, Any]:
    """Build a plain dict from a Player ORM object (matches frontend Player type)."""
    _normalize_player_state(player)
    carry_summary = get_carry_weight_summary(player)
    carry_weight, carry_capacity, carry_load_ratio, food_drain_rate = carry_summary
    skills: dict[str, dict[str, float]] = {}
    for skill in player.skills:
        skills[skill.skill_type] = {
            "level": float(skill.level),
            "experience": skill.experience,
        }
    current_location_name = _get_location_display_name(
        player.current_location_id,
        home_region=player.home_region,
    )
    return {
        "id": player.id,
        "username": player.username,
        "home_region": player.home_region,
        "current_state": player.current_state,
        "current_location_id": player.current_location_id,
        "current_location_name": current_location_name,
        "transit_started_at": None,
        "transit_arrival_at": None,
        "likes": player.likes,
        "money": player.money,
        "camera_id": player.camera_id,
        "lens_id": player.lens_id,
        "clothing_id": player.clothing_id,
        "backpack_id": player.backpack_id,
        "vehicle_id": player.vehicle_id,
        "owned_equipment": sorted(_get_owned_equipment_ids(player)),
        "storage_card_capacity": player.storage_card_capacity,
        "storage_card_used": player.storage_card_used,
        "battery_max": player.battery_max,
        "battery_current": player.battery_current,
        "battery_loadout": _get_battery_loadout(player),
        "food_max": player.food_max,
        "food_current": player.food_current,
        "carry_weight": carry_weight,
        "carry_capacity": carry_capacity,
        "carry_load_ratio": carry_load_ratio,
        "food_drain_rate": food_drain_rate,
        "hard_drive_capacity": player.hard_drive_capacity,
        "hard_drive_used": player.hard_drive_used,
        "last_tick_at": player.last_tick_at.isoformat(),
        "next_tick_at": get_next_tick_at().isoformat(),
        "skills": skills,
        "shooting_profile": _build_shooting_profile(player, carry_summary),
    }


def _get_active_transit_event_types(player_state: str) -> tuple[str, ...]:
    if player_state == PlayerState.TRAVELING:
        return (EventType.TRAVEL_ARRIVE.value,)
    if player_state == PlayerState.RETURNING:
        return (EventType.AUTO_RETURN.value, EventType.MANUAL_RETURN.value)
    return ()


async def build_player_runtime_dict(
    session: AsyncSession,
    player: Player,
) -> dict[str, Any]:
    player_dict = build_player_dict(player)
    event_types = _get_active_transit_event_types(player.current_state)
    if not event_types:
        return player_dict

    event_result = await session.execute(
        select(PendingEvent)
        .where(PendingEvent.player_id == player.id)
        .where(PendingEvent.event_type.in_(event_types))
        .order_by(PendingEvent.scheduled_at.asc())
        .limit(1)
    )
    event = event_result.scalar_one_or_none()
    if event is None:
        return player_dict

    player_dict["transit_started_at"] = event.created_at.isoformat()
    player_dict["transit_arrival_at"] = event.scheduled_at.isoformat()
    return player_dict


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


def _get_location_or_raise(location_id: str) -> Location:
    location = game_data.locations.get(location_id)
    if location is None:
        raise GameActionError("Location not found")
    return location


def _get_location_display_name(
    location_id: str | None,
    *,
    home_region: str | None = None,
    region_id: str | None = None,
) -> str | None:
    if not location_id:
        return None

    if location_id.endswith("_home"):
        inferred_region_id = home_region or region_id or location_id.removesuffix("_home")
        region = game_data.regions.get(inferred_region_id) if inferred_region_id else None
        if region is not None:
            return f"{region.name_cn}家附近"
        return "家附近"

    location = game_data.locations.get(location_id)
    if location is not None:
        return location.name_cn

    return location_id


def _get_cross_region_travel_multiplier(player: Player, location_id: str) -> int:
    location = _get_location_or_raise(location_id)
    return 3 if location.region_id != player.home_region else 1


def _validate_travel_mode(player: Player, location_id: str, travel_mode: str) -> None:
    if travel_mode not in TRAVEL_SPEED_MULTIPLIERS:
        raise GameActionError("Unknown travel mode")
    if travel_mode == "plane" and _get_cross_region_travel_multiplier(player, location_id) == 1:
        raise GameActionError("同地区旅行不能购买机票")


def calculate_travel_time_minutes(
    player: Player,
    location_id: str,
    travel_mode: str = "standard",
) -> int:
    """Calculate outbound travel time using skill, cross-region penalties, and ticket speedups."""
    location = _get_location_or_raise(location_id)
    _validate_travel_mode(player, location_id, travel_mode)

    travel_bonus_levels = _get_skill_bonus_levels(player, "travel")
    travel_modifier = max(0.5, 1.0 - 0.02 * travel_bonus_levels)
    standard_minutes = max(1, int(location.travel_minutes * travel_modifier))
    standard_minutes *= _get_cross_region_travel_multiplier(player, location_id)

    if travel_mode == "standard":
        return max(1, math.ceil(standard_minutes / _get_vehicle_travel_speed_multiplier(player)))

    speed_multiplier = TRAVEL_SPEED_MULTIPLIERS[travel_mode]
    return max(1, math.ceil(standard_minutes / speed_multiplier))


def calculate_travel_ticket_price(player: Player, location_id: str, travel_mode: str) -> int:
    """Calculate ticket prices from original distance and cross-region multiplier."""
    _validate_travel_mode(player, location_id, travel_mode)
    if travel_mode == "standard":
        return 0

    location = _get_location_or_raise(location_id)
    weighted_distance = location.travel_minutes * _get_cross_region_travel_multiplier(player, location_id)
    return max(
        TRAVEL_TICKET_MIN_PRICES[travel_mode],
        int(math.ceil(weighted_distance * TRAVEL_TICKET_PRICE_FACTORS[travel_mode])),
    )


def _build_travel_options(player: Player, location_id: str) -> list[dict[str, Any]]:
    cross_region = _get_cross_region_travel_multiplier(player, location_id) > 1
    options: list[dict[str, Any]] = []
    for travel_mode, label in TRAVEL_MODE_LABELS.items():
        enabled = True
        disabled_reason: str | None = None
        if travel_mode == "plane" and not cross_region:
            enabled = False
            disabled_reason = "同地区不能使用机票"

        travel_minutes = calculate_travel_time_minutes(
            player,
            location_id,
            travel_mode if enabled else "standard",
        )
        options.append({
            "mode": travel_mode,
            "label": label,
            "travel_minutes": travel_minutes,
            "price": calculate_travel_ticket_price(player, location_id, travel_mode) if enabled else 0,
            "enabled": enabled,
            "disabled_reason": disabled_reason,
        })
    return options


def calculate_return_time_minutes(player: Player, location_id: str) -> int:
    """Calculate return-home travel time from the player's current destination."""
    return max(1, calculate_travel_time_minutes(player, location_id, "standard") // 2)


def _require_admin(player: Player) -> None:
    if player.username != ADMIN_USERNAME:
        raise GameActionError("Admin access required")


def _build_display_name(bird_name_cn: str, behavior_name_cn: str, template_number: int) -> str:
    template_label = TEMPLATE_LABELS.get(template_number)
    if template_label is None:
        raise GameActionError("template_number must be between 1 and 3")
    return f"{bird_name_cn}-{behavior_name_cn}-{template_label}"


def _normalize_sqlite_datetime(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value
    return value.astimezone(UTC).replace(tzinfo=None)


def _parse_admin_obtained_at(value: str | None) -> datetime:
    if not value:
        return _normalize_sqlite_datetime(datetime.now(UTC))

    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise GameActionError("Invalid obtained_at timestamp") from exc

    return _normalize_sqlite_datetime(parsed)


def _build_admin_card_values(
    bird_id: str,
    card_rarity: str,
) -> tuple[float, int, int, int]:
    bird = game_data.birds.get(bird_id)
    if bird is None:
        raise GameActionError("Unknown bird id")

    multiplier = CARD_RARITY_MULTIPLIERS.get(card_rarity)
    if multiplier is None:
        raise GameActionError("Unknown card rarity")

    quality = min(5.0, max(0.1, 0.7 * multiplier))
    like_value = max(1, int(bird.base_like_value * multiplier))
    money_value = max(0, int(bird.base_money_value * multiplier))
    file_size = calculate_photo_file_size(quality)
    return quality, like_value, money_value, file_size


def _upsert_dex_discovery(
    player: Player,
    bird_id: str,
    behavior_id: str,
    template_number: int,
    card_rarity: str,
    first_seen_at: datetime,
) -> PlayerBirdDexEntry:
    first_seen_at = _normalize_sqlite_datetime(first_seen_at)
    template_key = f"{behavior_id}-{template_number}"
    for entry in player.dex_entries:
        if entry.bird_id != bird_id:
            continue

        behaviors = _split_csv_values(entry.discovered_behaviors)
        behaviors.add(behavior_id)
        entry.discovered_behaviors = _serialize_csv_values(behaviors)

        templates = _split_csv_values(entry.discovered_templates)
        templates.add(template_key)
        entry.discovered_templates = _serialize_csv_values(templates)

        rarities = _split_csv_values(entry.discovered_rarities)
        rarities.add(card_rarity)
        entry.discovered_rarities = _serialize_csv_values(rarities)

        if first_seen_at < _normalize_sqlite_datetime(entry.first_seen_at):
            entry.first_seen_at = first_seen_at
        return entry

    entry = PlayerBirdDexEntry(
        player_id=player.id,
        bird_id=bird_id,
        discovered_behaviors=behavior_id,
        discovered_templates=template_key,
        discovered_rarities=card_rarity,
        first_seen_at=first_seen_at,
    )
    player.dex_entries.append(entry)
    return entry


def _resolve_default_sell_quantity(stack: PlayerCardStack, requested_quantity: int) -> int:
    sell_quantity = min(max(requested_quantity, 0), stack.quantity)
    if stack.quantity > 1 and sell_quantity >= stack.quantity:
        return stack.quantity - 1
    return sell_quantity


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
    sell_price = _get_equipment_sell_price(item.price) if item.slot in EQUIPMENT_SLOTS else 0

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
    if "weight" in item.stats:
        stat_descriptions.append(f"重量 {item.stats['weight']:.1f}kg")
    if "agility_bonus" in item.stats:
        stat_descriptions.append(f"敏捷 +{item.stats['agility_bonus']:.2f}")
    if "battery_drain" in item.stats:
        stat_descriptions.append(f"耗电 x{item.stats['battery_drain']:.1f}")
    if "lens_reach" in item.stats:
        stat_descriptions.append(f"远距 {item.stats['lens_reach']:.1f}")
    if "lens_handling_penalty" in item.stats:
        stat_descriptions.append(f"操控 -{item.stats['lens_handling_penalty']:.2f}")
    if "clothing_stealth" in item.stats:
        stat_descriptions.append(f"隐匿 +{item.stats['clothing_stealth']:.1f}")
    if "travel_speed_bonus" in item.stats:
        stat_descriptions.append(f"普通出发速度 +{item.stats['travel_speed_bonus'] * 100:.0f}%")
    if "carry_capacity" in item.stats:
        stat_descriptions.append(f"负重上限 {item.stats['carry_capacity']:.1f}kg")
    if "storage_capacity" in item.stats:
        target_capacity = min(int(item.stats["storage_capacity"]), MAX_STORAGE_CARD_UPGRADE_CAPACITY)
        stat_descriptions.append(f"扩容至 {_format_mb_label(target_capacity)} 存储卡容量")
        if current_storage_capacity >= target_capacity:
            can_purchase = False
    if "storage_bonus" in item.stats:
        label = "携带存储上限" if item.slot == "backpack" else "存储卡容量"
        stat_descriptions.append(f"+{_format_mb_label(int(item.stats['storage_bonus']))} {label}")
    if "battery_bonus" in item.stats:
        if item.slot == "backpack":
            stat_descriptions.append(f"+{int(item.stats['battery_bonus'])} 携带电量上限")
        else:
            added_weight = float(item.stats["battery_bonus"]) * BATTERY_WEIGHT_PER_UNIT
            stat_descriptions.append(f"+{int(item.stats['battery_bonus'])} 电量上限")
            stat_descriptions.append(f"额外负重 +{added_weight:.1f}kg")
    if "food_bonus" in item.stats:
        if item.slot == "backpack":
            stat_descriptions.append(f"+{int(item.stats['food_bonus'])} 食物携带上限")
        elif item.slot == "supply":
            stat_descriptions.append(f"补充 {int(item.stats['food_bonus'])} 食物")
            stat_descriptions.append(
                f"额外负重 +{float(item.stats['food_bonus']) * FOOD_WEIGHT_PER_UNIT:.1f}kg"
            )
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

    can_sell = (
        item.slot in EQUIPMENT_SLOTS
        and is_owned
        and not equipped
        and item.id not in STARTER_EQUIPMENT_IDS
    )

    return {
        "id": item.id,
        "name_cn": item.name_cn,
        "slot": item.slot,
        "tier": item.tier,
        "price": item.price,
        "sell_price": sell_price,
        "description": " · ".join(stat_descriptions),
        "requirements": requirements,
        "is_equipped": equipped,
        "is_owned": is_owned,
        "affordable": affordable,
        "requirements_met": requirements_met,
        "can_purchase": can_purchase,
        "can_sell": can_sell,
    }


# ── Actions ──────────────────────────────────────────────


async def do_travel(
    session: AsyncSession,
    player_id: int,
    location_id: str,
    travel_mode: str = "standard",
) -> dict[str, Any]:
    """Start traveling to a new location. Returns travel info dict."""
    player = await _get_player(player_id, session)

    if player.current_state != PlayerState.HOME:
        raise GameActionError("Must be at home to start travel")

    location = _get_location_or_raise(location_id)
    _validate_travel_mode(player, location_id, travel_mode)
    ticket_price = calculate_travel_ticket_price(player, location_id, travel_mode)
    if ticket_price > 0 and player.money < ticket_price:
        raise GameActionError("金钱不足，无法购买对应票务")

    travel_minutes = calculate_travel_time_minutes(player, location_id, travel_mode)
    if ticket_price > 0:
        player.money -= ticket_price

    _apply_departure_battery_loadout(player)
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
        "message": (
            f"正在前往{location.name_cn}..."
            if travel_mode == "standard"
            else f"已购买{TRAVEL_MODE_LABELS[travel_mode]}，正在前往{location.name_cn}..."
        ),
        "destination": location.name_cn,
        "travel_minutes": travel_minutes,
        "travel_mode": travel_mode,
        "ticket_price": ticket_price,
    }


async def do_shoot_nearby(
    session: AsyncSession, player_id: int
) -> dict[str, str]:
    """Start shooting at home. Returns message dict."""
    player = await _get_player(player_id, session)

    if player.current_state != PlayerState.HOME:
        raise GameActionError("Must be at home to start nearby shooting")

    _apply_departure_battery_loadout(player)
    player.current_state = PlayerState.SHOOTING
    player.current_location_id = f"{player.home_region}_home"

    return {"message": "开始在家附近拍摄。"}


async def do_set_battery_loadout(
    session: AsyncSession,
    player_id: int,
    battery_loadout: int,
) -> dict[str, Any]:
    """Persist the player's desired battery amount for the next departure."""
    player = await _get_player(player_id, session)
    resolved_loadout = min(max(battery_loadout, 0), player.battery_max)
    player.battery_loadout = resolved_loadout

    message_prefix = "已更新出门电量" if player.current_state == PlayerState.HOME else "已更新下次出门电量"
    return {
        "message": f"{message_prefix}为 {resolved_loadout} 点",
        "battery_loadout": resolved_loadout,
    }


async def do_return_home(
    session: AsyncSession, player_id: int
) -> dict[str, str]:
    """Manually return home. Returns message dict."""
    player = await _get_player(player_id, session)

    if player.current_state == PlayerState.HOME:
        raise GameActionError("Already at home")

    await event_scheduler.cancel_player_events(session, player.id)

    if player.current_state == PlayerState.TRAVELING:
        player.current_state = PlayerState.HOME
        player.current_location_id = None
        refill_home_supplies(player)
        return {"message": "已取消出发并立即回家。"}

    if player.current_state in (PlayerState.SHOOTING, PlayerState.RETURNING):
        add_skill_experience(player, "packing", calculate_packing_xp(player))

    player.current_state = PlayerState.HOME
    player.current_location_id = None
    refill_home_supplies(player)

    return {"message": "已立即回家，电池已充满，食物已补给。"}


async def do_report_bird_art_issue(
    session: AsyncSession,
    player_id: int,
    bird_id: str,
    behavior_id: str,
    template_number: int,
    issue_type: str,
    description: str,
) -> dict[str, Any]:
    """Accept a player report for one generated bird image and queue a fix."""
    player = await _get_player(player_id, session)
    if issue_type not in ISSUE_TYPE_LABELS:
        raise GameActionError("Unknown issue type")

    try:
        return await report_bird_art_issue(
            session,
            player,
            bird_id,
            behavior_id,
            template_number,
            issue_type,
            description,
        )
    except ValueError as exc:
        raise GameActionError(str(exc)) from exc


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


async def do_get_regions(
    session: AsyncSession,
    player_id: int,
) -> list[dict[str, object]]:
    """Get all regions and locations."""
    player = await _get_player(player_id, session)
    regions: list[dict[str, object]] = []
    for region in game_data.regions.values():
        locations = [
            {
                "id": loc.id,
                "name": loc.name,
                "name_cn": loc.name_cn,
                "location_type": loc.location_type,
                "travel_minutes": loc.travel_minutes,
                "cross_region": loc.region_id != player.home_region,
                "travel_options": _build_travel_options(player, loc.id),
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


async def do_get_admin_data(
    session: AsyncSession,
    player_id: int,
) -> dict[str, Any]:
    """Get admin-only metadata for the help page control panel."""
    player = await _get_player(player_id, session)
    _require_admin(player)

    birds: list[dict[str, Any]] = []
    for bird in sorted(game_data.birds.values(), key=lambda item: item.name_cn):
        birds.append({
            "id": bird.id,
            "name_cn": bird.name_cn,
            "behaviors": [
                {
                    "id": behavior_id,
                    "name_cn": game_data.behaviors[behavior_id].name_cn,
                }
                for behavior_id in bird.behaviors
                if behavior_id in game_data.behaviors
            ],
        })

    card_rarities = [
        {
            "id": rarity.id,
            "name_cn": rarity.name_cn,
        }
        for rarity in game_data.card_rarities.values()
    ]

    equipment = [
        {
            "id": item.id,
            "name_cn": item.name_cn,
            "slot": item.slot,
        }
        for item in sorted(
            game_data.equipment.values(),
            key=lambda equipment_item: (equipment_item.slot, equipment_item.tier, equipment_item.name_cn),
        )
    ]

    return {
        "birds": birds,
        "card_rarities": card_rarities,
        "equipment": equipment,
    }


async def do_admin_adjust_money(
    session: AsyncSession,
    player_id: int,
    delta: int,
) -> dict[str, Any]:
    """Adjust the admin player's money balance for testing."""
    player = await _get_player(player_id, session)
    _require_admin(player)

    if delta == 0:
        raise GameActionError("delta must be non-zero")

    before = player.money
    player.money = max(0, player.money + delta)
    applied_delta = player.money - before
    direction = "增加" if applied_delta >= 0 else "减少"
    return {
        "message": f"已{direction} {abs(applied_delta)} 金，当前余额 {player.money}",
        "delta": applied_delta,
        "money": player.money,
    }


async def do_admin_add_card(
    session: AsyncSession,
    player_id: int,
    bird_id: str,
    behavior_id: str,
    template_number: int,
    card_rarity: str,
    quantity: int,
    obtained_at: str | None,
) -> dict[str, Any]:
    """Add cards directly to the admin player's inventory."""
    player = await _get_player(player_id, session)
    _require_admin(player)

    bird = game_data.birds.get(bird_id)
    if bird is None:
        raise GameActionError("Unknown bird id")
    if behavior_id not in bird.behaviors or behavior_id not in game_data.behaviors:
        raise GameActionError("Behavior does not belong to the selected bird")
    if card_rarity not in game_data.card_rarities:
        raise GameActionError("Unknown card rarity")
    if template_number not in TEMPLATE_LABELS:
        raise GameActionError("template_number must be between 1 and 3")

    quantity_to_add = max(1, quantity)
    obtained_at_value = _parse_admin_obtained_at(obtained_at)
    behavior = game_data.behaviors[behavior_id]
    quality, like_value, money_value, file_size = _build_admin_card_values(bird_id, card_rarity)
    rarity_score = calculate_card_rarity_score(card_rarity, bird_id, behavior_id, 1.0)

    result = await session.execute(
        select(PlayerCardStack).where(
            PlayerCardStack.player_id == player.id,
            PlayerCardStack.bird_id == bird_id,
            PlayerCardStack.behavior_id == behavior_id,
            PlayerCardStack.template_number == template_number,
            PlayerCardStack.card_rarity == card_rarity,
        )
    )
    stack = result.scalar_one_or_none()
    storage_delta = 0

    if stack is None:
        stack = PlayerCardStack(
            player_id=player.id,
            bird_id=bird_id,
            behavior_id=behavior_id,
            template_number=template_number,
            card_rarity=card_rarity,
            display_name=_build_display_name(bird.name_cn, behavior.name_cn, template_number),
            region_id=player.home_region,
            location_id=player.current_location_id or "admin_granted",
            quality=quality,
            rarity_score=rarity_score,
            like_value=like_value,
            money_value=money_value,
            file_size=file_size,
            capture_story_status=("queued" if card_rarity in {"gold", "competition", "collection"} else "not_needed"),
            quantity=quantity_to_add,
            first_obtained_at=obtained_at_value,
            last_obtained_at=obtained_at_value,
        )
        ensure_card_story_state(stack)
        session.add(stack)
        await session.flush()
        storage_delta = file_size * quantity_to_add
    else:
        stack.quantity += quantity_to_add
        stack.first_obtained_at = min(_normalize_sqlite_datetime(stack.first_obtained_at), obtained_at_value)
        stack.last_obtained_at = max(_normalize_sqlite_datetime(stack.last_obtained_at), obtained_at_value)
        stack.rarity_score = max(stack.rarity_score, rarity_score)
        ensure_card_story_state(stack)
        storage_delta = stack.file_size * quantity_to_add

    player.hard_drive_used += storage_delta
    _upsert_dex_discovery(
        player,
        bird_id,
        behavior_id,
        template_number,
        card_rarity,
        obtained_at_value,
    )
    await ensure_card_art(session, bird_id, behavior_id, template_number)

    return {
        "message": f"已添加 {quantity_to_add} 张 {stack.display_name}",
        "cards_added": quantity_to_add,
        "stack_id": stack.id,
    }


async def do_admin_remove_card(
    session: AsyncSession,
    player_id: int,
    stack_id: int,
    quantity: int,
) -> dict[str, Any]:
    """Remove cards directly from the admin player's inventory."""
    player = await _get_player(player_id, session)
    _require_admin(player)

    result = await session.execute(
        select(PlayerCardStack).where(
            PlayerCardStack.id == stack_id,
            PlayerCardStack.player_id == player.id,
        )
    )
    stack = result.scalar_one_or_none()
    if stack is None:
        raise GameActionError("Card stack not found")

    quantity_to_remove = min(max(quantity, 1), stack.quantity)
    storage_freed = stack.file_size * quantity_to_remove
    display_name = stack.display_name
    stack.quantity -= quantity_to_remove
    if stack.quantity <= 0:
        await session.delete(stack)

    player.hard_drive_used = max(0, player.hard_drive_used - storage_freed)
    return {
        "message": f"已删除 {quantity_to_remove} 张 {display_name}",
        "cards_removed": quantity_to_remove,
        "storage_freed": storage_freed,
    }


async def do_admin_regenerate_card_art(
    session: AsyncSession,
    player_id: int,
    bird_id: str,
    behavior_id: str,
    template_number: int,
    prompt: str | None,
) -> dict[str, Any]:
    """Queue a card-art regeneration job with an optional custom prompt."""
    player = await _get_player(player_id, session)
    _require_admin(player)

    bird = game_data.birds.get(bird_id)
    if bird is None:
        raise GameActionError("Unknown bird id")
    if behavior_id not in bird.behaviors or behavior_id not in game_data.behaviors:
        raise GameActionError("Behavior does not belong to the selected bird")
    if template_number not in TEMPLATE_LABELS:
        raise GameActionError("template_number must be between 1 and 3")

    asset = await queue_card_art_regeneration(
        session,
        bird_id,
        behavior_id,
        template_number,
        prompt,
    )
    return {
        "message": f"已提交 {asset.asset_key} 的重绘任务",
        "asset_key": asset.asset_key,
    }


async def do_admin_regenerate_equipment_art(
    session: AsyncSession,
    player_id: int,
    equipment_id: str,
    prompt: str | None,
) -> dict[str, Any]:
    """Queue an equipment-art regeneration job with an optional custom prompt."""
    player = await _get_player(player_id, session)
    _require_admin(player)

    if equipment_id not in game_data.equipment:
        raise GameActionError("Unknown equipment id")

    asset = await queue_equipment_art_regeneration(session, equipment_id, prompt)
    return {
        "message": f"已提交 {asset.asset_key} 的重绘任务",
        "equipment_id": equipment_id,
    }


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
            player.food_current += int(item.stats["food_bonus"])
    elif item.slot == "hard_drive":
        target_capacity = int(item.stats.get("hard_drive_capacity", 0))
        player.hard_drive_capacity = max(player.hard_drive_capacity, target_capacity)
    else:
        raise GameActionError("Unsupported item type")

    return {
        "message": f"已购买 {item.name_cn}",
        "item_id": item.id,
    }


async def do_sell_item(
    session: AsyncSession,
    player_id: int,
    item_id: str,
) -> dict[str, Any]:
    """Sell an owned unequipped equipment item back to the shop for half price."""
    player = await _get_player(player_id, session)
    item = game_data.equipment.get(item_id)
    if item is None:
        raise GameActionError("Item not found")
    if item.slot not in EQUIPMENT_SLOTS:
        raise GameActionError("Only equipment items can be sold")
    if item.id in STARTER_EQUIPMENT_IDS:
        raise GameActionError("Starter equipment cannot be sold")

    owned_equipment_ids = _get_owned_equipment_ids(player)
    if item.id not in owned_equipment_ids:
        raise GameActionError("You do not own this item")
    if _get_equipped_item_id(player, item.slot) == item.id:
        raise GameActionError("Equipped items cannot be sold")

    sell_price = _get_equipment_sell_price(item.price)
    owned_equipment_ids.remove(item.id)
    player.owned_equipment = _serialize_csv_values(owned_equipment_ids)
    player.money += sell_price

    return {
        "message": f"已出售 {item.name_cn}，获得 {sell_price} 金",
        "item_id": item.id,
        "sell_price": sell_price,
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
            "taxonomy_order": bird.taxonomy_order,
            "taxonomy_order_cn": bird.taxonomy_order_cn,
            "taxonomy_family": bird.taxonomy_family,
            "taxonomy_family_cn": bird.taxonomy_family_cn,
            "taxonomy_genus": bird.taxonomy_genus,
            "encyclopedia_url": bird.encyclopedia_url,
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
) -> dict[str, Any]:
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

        sell_qty = _resolve_default_sell_quantity(stack, qty)
        if sell_qty <= 0:
            continue

        total_money += stack.money_value * sell_qty
        storage_freed += stack.file_size * sell_qty
        cards_sold += sell_qty

        stack.quantity -= sell_qty
        if stack.quantity <= 0:
            await session.delete(stack)

    player.money += total_money
    player.hard_drive_used = max(0, player.hard_drive_used - storage_freed)

    _, reward_events = await get_achievement_payload(session, player, award_new=True)

    return {
        "total_likes": total_likes,
        "total_money": total_money,
        "cards_sold": cards_sold,
        "storage_freed": storage_freed,
        "reward_events": reward_events,
    }


async def do_toggle_card_lock(
    session: AsyncSession,
    player_id: int,
    stack_id: int,
    is_locked: bool,
) -> dict[str, Any]:
    """Toggle a card stack lock state for inventory protection."""
    await _get_player(player_id, session)

    result = await session.execute(
        select(PlayerCardStack).where(
            PlayerCardStack.id == stack_id,
            PlayerCardStack.player_id == player_id,
        )
    )
    stack = result.scalar_one_or_none()
    if stack is None:
        raise GameActionError("Card stack not found")

    stack.is_locked = is_locked

    return {
        "message": "Card stack locked" if is_locked else "Card stack unlocked",
        "stack_id": stack.id,
        "is_locked": stack.is_locked,
    }


async def do_get_inventory(
    session: AsyncSession, player_id: int
) -> dict[str, Any]:
    """Get player card inventory with art URLs."""
    player = await _get_player(player_id, session)
    first_seen_by_bird = {
        entry.bird_id: entry.first_seen_at
        for entry in player.dex_entries
    }

    stacks: list[dict[str, Any]] = []
    checked_assets: set[str] = set()
    for stack in player.card_stacks:
        ensure_card_story_state(stack)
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
        first_seen_at = first_seen_by_bird.get(stack.bird_id)
        normalized_first_seen_at = _normalize_sqlite_datetime(first_seen_at) if first_seen_at is not None else None
        normalized_first_obtained_at = _normalize_sqlite_datetime(stack.first_obtained_at)
        stacks.append({
            "id": stack.id,
            "bird_id": stack.bird_id,
            "bird_name_cn": bird.name_cn if bird else stack.bird_id,
            "is_new_species_discovery": normalized_first_seen_at == normalized_first_obtained_at if normalized_first_seen_at is not None else False,
            "gameplay_rarity": bird.gameplay_rarity if bird else "common",
            "taxonomy_order": bird.taxonomy_order if bird else "",
            "taxonomy_order_cn": bird.taxonomy_order_cn if bird else "",
            "taxonomy_family": bird.taxonomy_family if bird else "",
            "taxonomy_family_cn": bird.taxonomy_family_cn if bird else "",
            "taxonomy_genus": bird.taxonomy_genus if bird else "",
            "encyclopedia_url": bird.encyclopedia_url if bird else "",
            "behavior_id": stack.behavior_id,
            "behavior_name_cn": behavior.name_cn if behavior else stack.behavior_id,
            "template_number": stack.template_number,
            "card_rarity": stack.card_rarity,
            "display_name": stack.display_name,
            "iucn_level": bird.iucn_level if bird else "LC",
            "region_id": stack.region_id,
            "capture_location_name": _get_location_display_name(
                stack.location_id,
                region_id=stack.region_id,
            ),
            "quality": stack.quality,
            "rarity_score": _ensure_stack_rarity_score(stack),
            "like_value": stack.like_value,
            "money_value": stack.money_value,
            "file_size": stack.file_size,
            "quantity": stack.quantity,
            "is_locked": stack.is_locked,
            "capture_story": stack.capture_story,
            "capture_story_status": get_public_card_story_status(stack),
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
        "today_top_cards": await build_today_top_cards_payload(session),
    }


async def do_get_home_data(
    session: AsyncSession,
    player_id: int,
) -> dict[str, Any]:
    """Get daily bird and achievement progress for the home page."""
    player = await _get_player(player_id, session)
    achievements, reward_events = await get_achievement_payload(session, player, award_new=True)
    daily_bird = await get_daily_bird_payload(session, player)
    return {
        "daily_bird": daily_bird,
        "achievements": achievements,
        "reward_events": reward_events,
    }


async def do_sync(
    session: AsyncSession, player_id: int
) -> dict[str, Any]:
    """Return full player state for session restore / sync."""
    player = await _get_player(player_id, session)
    return await build_player_runtime_dict(session, player)


def _dex_entry_sort_key(item: dict[str, Any]) -> str:
    value = item.get("first_seen_at")
    return value if isinstance(value, str) else ""
