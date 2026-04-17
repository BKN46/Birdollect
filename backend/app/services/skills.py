"""Skill progression helpers shared across gameplay flows."""

from dataclasses import dataclass
from typing import Mapping

from app.models.player import Player, PlayerSkill


@dataclass(frozen=True)
class SkillGainResult:
    """Normalized result after applying experience to a single skill."""

    skill_type: str
    xp_gained: float
    old_level: int
    new_level: int


def _get_player_skill(player: Player, skill_type: str) -> PlayerSkill | None:
    for skill in player.skills:
        if skill.skill_type == skill_type:
            return skill
    return None


def add_skill_experience(
    player: Player,
    skill_type: str,
    xp_gain: float,
) -> SkillGainResult | None:
    """Apply experience to one player skill and return the progression result."""
    if xp_gain <= 0:
        return None

    skill = _get_player_skill(player, skill_type)
    if skill is None:
        return None

    old_level = skill.level
    skill.experience += xp_gain
    xp_needed = 100 * (skill.level ** 1.5)
    while skill.experience >= xp_needed:
        skill.experience -= xp_needed
        skill.level += 1
        xp_needed = 100 * (skill.level ** 1.5)

    return SkillGainResult(
        skill_type=skill_type,
        xp_gained=round(xp_gain, 2),
        old_level=old_level,
        new_level=skill.level,
    )


def add_skill_experience_map(
    player: Player,
    xp_by_skill: Mapping[str, float],
) -> list[SkillGainResult]:
    """Apply a batch of skill XP gains to a player."""
    results: list[SkillGainResult] = []
    for skill_type, xp_gain in xp_by_skill.items():
        result = add_skill_experience(player, skill_type, xp_gain)
        if result is not None:
            results.append(result)
    return results


def calculate_packing_xp(player: Player) -> float:
    """Estimate packing XP from how fully the player used carried supplies."""
    storage_ratio = player.storage_card_used / max(player.storage_card_capacity, 1)
    battery_ratio = (player.battery_max - player.battery_current) / max(player.battery_max, 1)
    food_ratio = (player.food_max - player.food_current) / max(player.food_max, 1)
    load_ratio = storage_ratio * 0.5 + battery_ratio * 0.25 + food_ratio * 0.25
    near_capacity_bonus = 1.5 if max(storage_ratio, battery_ratio, food_ratio) >= 0.85 else 0.0
    xp_gain = load_ratio * 6.0 + near_capacity_bonus
    if xp_gain <= 0.2:
        return 0.0
    return round(max(0.5, xp_gain), 2)


def calculate_travel_xp(route_minutes: int) -> float:
    """Scale travel XP by the completed route length."""
    if route_minutes <= 0:
        return 0.0
    return round(max(1.0, route_minutes / 10.0), 2)


def build_skill_gain_payload(results: list[SkillGainResult]) -> list[dict[str, float | int | str]]:
    """Serialize skill gain results for websocket payloads."""
    payload: list[dict[str, float | int | str]] = []
    for result in results:
        payload.append({
            "skill_type": result.skill_type,
            "xp_gained": result.xp_gained,
            "old_level": result.old_level,
            "new_level": result.new_level,
        })
    return payload