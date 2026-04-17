"""Encounter and shooting settlement service.

Implements the per-minute tick settlement logic:
1. Generate bird encounters based on location and weights
2. Calculate approach success
3. Calculate shot success
4. Determine card rarity and rewards
5. Consume supplies on every shooting minute and auto-return when depleted
"""

import random
import math
from dataclasses import dataclass

from app.services.game_data import BirdSpecies, GameData, game_data


@dataclass
class EncounterResult:
    """Result of a single bird encounter within a tick."""

    bird_id: str
    bird_name_cn: str
    behavior_id: str
    behavior_name_cn: str
    approached: bool
    shot_success: bool
    card_rarity: str | None  # None if shot failed
    template_number: int | None
    display_name: str | None
    quality: float
    like_reward: int
    money_reward: int
    file_size: int
    is_group_scene: bool
    flavor_text: str


@dataclass
class TickResult:
    """Complete result of a single minute tick."""

    encounters: list[EncounterResult]
    total_likes: int
    total_money: int
    total_storage_used: int
    battery_consumed: int
    food_consumed: int
    skill_xp: dict[str, float]
    should_return_home: bool
    summary_text: str


def clamp(value: float, min_val: float, max_val: float) -> float:
    """Clamp a value between min and max."""
    return max(min_val, min(max_val, value))


def _get_skill_bonus_levels(skill_level: int) -> int:
    """Treat level 1 as baseline and scale bonuses linearly afterwards."""
    return max(0, skill_level - 1)


def calculate_photo_file_size(quality: float) -> int:
    """Calculate photo file size based solely on photo quality."""
    return int(clamp(round(4 + quality * 39), 1, 200))


def calculate_card_rarity_score(
    card_rarity: str,
    bird_id: str,
    behavior_id: str,
    camera_quality: float,
    data: GameData | None = None,
) -> int:
    """Calculate a 0-1000 rarity score for a captured card.

    Inputs are derived from the design doc's card rarity distribution plus
    the bird's gameplay rarity, conservation status, behavior weight, and
    the capture camera's quality tier.
    """
    if data is None:
        data = game_data

    rarity = data.card_rarities.get(card_rarity)
    bird = data.birds.get(bird_id)
    behavior = data.behaviors.get(behavior_id)
    if rarity is None or bird is None or behavior is None:
        return 0

    rarity_probabilities = [item.base_probability for item in data.card_rarities.values()]
    min_log = min(math.log10(1 / prob) for prob in rarity_probabilities)
    max_log = max(math.log10(1 / prob) for prob in rarity_probabilities)
    rarity_log = math.log10(1 / rarity.base_probability)
    rarity_component = (rarity_log - min_log) / (max_log - min_log) if max_log > min_log else 0.0

    gameplay_component = {
        "common": 0.0,
        "uncommon": 0.35,
        "rare": 0.6,
        "epic": 0.82,
        "legendary": 1.0,
    }.get(bird.gameplay_rarity, 0.0)

    iucn_component = {
        "LC": 0.0,
        "NT": 0.25,
        "VU": 0.55,
        "EN": 0.8,
        "CR": 1.0,
    }.get(bird.iucn_level, 0.0)

    behavior_weights = [item.rarity_weight for item in data.behaviors.values()]
    min_behavior_weight = min(behavior_weights)
    max_behavior_weight = max(behavior_weights)
    behavior_component = (
        (max_behavior_weight - behavior.rarity_weight) / (max_behavior_weight - min_behavior_weight)
        if max_behavior_weight > min_behavior_weight
        else 0.0
    )

    camera_qualities = [
        float(item.stats.get("camera_quality", 0.0))
        for item in data.equipment.values()
        if item.slot == "camera"
    ]
    max_camera_quality = max(camera_qualities, default=1.0)
    camera_component = clamp(camera_quality / max_camera_quality, 0.0, 1.0)

    weighted_total = (
        rarity_component * 35
        + gameplay_component * 20
        + iucn_component * 15
        + behavior_component * 15
        + camera_component * 15
    )
    return int(round(weighted_total * 10))


def calculate_telephoto_xp(
    card_rarity: str | None,
    lens_reach: float,
    data: GameData | None = None,
) -> float:
    """Grant telephoto XP only when a true telephoto setup lands a shot.

    Long-focus practice starts once the equipped lens contributes at least
    +0.3 reach, and the XP amount follows the captured card rarity's data
    multiplier so better shots teach more.
    """
    if card_rarity is None or lens_reach < 0.3:
        return 0.0

    if data is None:
        data = game_data

    rarity = data.card_rarities.get(card_rarity)
    if rarity is None:
        return 0.0

    return float(rarity.value_multiplier)


def _consume_supplies(
    battery_current: int,
    food_current: int,
    storage_remaining: int,
    total_storage_used: int,
    battery_drain: float,
    food_drain_rate: float,
) -> tuple[int, int, bool]:
    """Consume one minute of supplies and determine whether shooting must stop."""
    rounded_drain = max(1.0, battery_drain)
    battery_consumed = max(1, int(math.floor(rounded_drain)))
    fractional = rounded_drain - math.floor(rounded_drain)
    if fractional > 0 and random.random() < fractional:
        battery_consumed += 1
    rounded_food_drain = max(1.0, food_drain_rate)
    food_consumed = max(1, int(math.floor(rounded_food_drain)))
    food_fractional = rounded_food_drain - math.floor(rounded_food_drain)
    if food_fractional > 0 and random.random() < food_fractional:
        food_consumed += 1
    new_battery = battery_current - battery_consumed
    new_food = food_current - food_consumed
    new_storage = storage_remaining - total_storage_used
    should_return = new_battery <= 0 or new_food <= 0 or new_storage <= 0
    return battery_consumed, food_consumed, should_return


def calculate_encounter_weight(
    bird: BirdSpecies,
    region_id: str,
    location_type: str,
    data: GameData | None = None,
) -> float:
    """Calculate encounter weight for a bird at a given location.

    w_encounter = w_region × w_location × w_rarity × w_iucn × w_activity
    """
    if data is None:
        data = game_data

    # Region weight
    w_region = 1.0 if region_id in bird.regions else 0.0
    if w_region == 0.0:
        return 0.0

    # Location type weight
    location_affinity: dict[str, list[str]] = {
        "park": ["park", "village"],
        "wetland": ["wetland", "shore"],
        "forest": ["forest"],
        "shore": ["shore", "wetland"],
        "grassland": ["grassland"],
        "village": ["village", "park"],
    }
    bird_locations = bird.locations if bird.locations else ["park"]
    w_location = 1.0 if location_type in bird_locations else 0.3
    for loc in bird_locations:
        if location_type in location_affinity.get(loc, []):
            w_location = 0.7
            break
    if location_type in bird_locations:
        w_location = 1.0

    # Rarity weight (inverse - rarer birds appear less)
    rarity_weights = {
        "common": 1.0,
        "uncommon": 0.4,
        "rare": 0.12,
        "epic": 0.03,
        "legendary": 0.005,
    }
    w_rarity = rarity_weights.get(bird.gameplay_rarity, 0.1)

    # IUCN weight (slight boost for common conservation status)
    iucn_weights = {
        "LC": 1.0,
        "NT": 0.8,
        "VU": 0.5,
        "EN": 0.25,
        "CR": 0.1,
    }
    w_iucn = iucn_weights.get(bird.iucn_level, 0.5)

    # Activity weight (placeholder for future season/weather system)
    w_activity = 1.0

    return w_region * w_location * w_rarity * w_iucn * w_activity


def calculate_approach_success(
    bird: BirdSpecies,
    stealth_skill: int,
    clothing_bonus: float,
    lens_reach: float,
) -> bool:
    """Calculate whether the player successfully approaches the bird.

    p_approach = clamp(b_a + α·size + β·stealth + γ·clothing + δ·lensReach - ε·alertness, 0.05, 0.98)
    """
    b_a = 0.3  # base approach rate
    alpha = 0.08  # body size factor
    beta = 0.03  # stealth skill factor
    gamma = 0.1  # clothing bonus factor
    delta = 0.05  # lens reach factor
    epsilon = 0.4  # alertness penalty factor
    stealth_bonus_levels = _get_skill_bonus_levels(stealth_skill)

    p_approach = clamp(
        b_a
        + alpha * bird.body_size
        + beta * stealth_bonus_levels
        + gamma * clothing_bonus
        + delta * lens_reach
        - epsilon * bird.alertness,
        0.05,
        0.98,
    )
    return random.random() < p_approach


def calculate_shot_success(
    bird: BirdSpecies,
    behavior_agility: float,
    snap_skill: int,
    telephoto_skill: int,
    lens_handling_penalty: float,
    agility_bonus: float,
) -> bool:
    """Calculate whether the player successfully takes a photo.

    p_shot = clamp(b_s + η·snap + θ·telephotoSkill - ι·behaviorAgility - κ·lensHandlingPenalty, 0.02, 0.97)
    """
    b_s = 0.4  # base shot rate
    eta = 0.04  # snap skill factor
    theta = 0.03  # telephoto skill factor
    iota = 0.35  # behavior agility penalty
    kappa = 0.15  # lens handling penalty factor
    lambd = 0.25  # gear agility bonus factor
    snap_bonus_levels = _get_skill_bonus_levels(snap_skill)
    telephoto_bonus_levels = _get_skill_bonus_levels(telephoto_skill)

    p_shot = clamp(
        b_s
        + eta * snap_bonus_levels
        + theta * telephoto_bonus_levels
        + lambd * agility_bonus
        - iota * behavior_agility
        - kappa * lens_handling_penalty,
        0.02,
        0.97,
    )
    return random.random() < p_shot


def roll_card_rarity(aesthetics_level: int) -> str:
    """Roll card-level rarity based on aesthetics skill.

    Base distribution: Normal 90%, Silver 8%, Gold 1.5%, Competition 0.45%, Collection 0.05%
    Aesthetics skill scales the high-rarity pool from 10% up to 30% (3x multiplier at max).
    """
    # Level 1 keeps the base distribution; level 50 reaches the original 3x cap.
    max_multiplier = 3.0
    aesthetics_progress = min(_get_skill_bonus_levels(aesthetics_level) / 49.0, 1.0)
    multiplier = 1.0 + (max_multiplier - 1.0) * aesthetics_progress

    # Base high-rarity probabilities
    base_silver = 0.08
    base_gold = 0.015
    base_competition = 0.0045
    base_collection = 0.0005

    # Scale high-rarity pool
    silver = base_silver * multiplier
    gold = base_gold * multiplier
    competition = base_competition * multiplier
    collection = base_collection * multiplier

    # Normal fills the rest
    high_total = silver + gold + competition + collection
    normal = 1.0 - high_total

    roll = random.random()
    cumulative = 0.0

    for rarity, prob in [
        ("collection", collection),
        ("competition", competition),
        ("gold", gold),
        ("silver", silver),
        ("normal", normal),
    ]:
        cumulative += prob
        if roll < cumulative:
            return rarity

    return "normal"


def generate_flavor_text(approached: bool, shot_success: bool, bird_name: str, behavior: str) -> str:
    """Generate a short flavor text for the encounter."""
    if not approached:
        miss_texts = [
            f"远处似乎有{bird_name}的身影，但还没靠近就飞走了。",
            f"听见了{bird_name}的鸣声，但未能定位。",
            f"灌丛中有动静，可能是{bird_name}，但它太警觉了。",
        ]
        return random.choice(miss_texts)

    if not shot_success:
        fail_texts = [
            f"成功接近了一只{bird_name}，但它{behavior}的动作太快，没能成片。",
            f"发现{bird_name}正在{behavior}，可惜对焦没跟上。",
            f"{bird_name}就在眼前{behavior}，但快门时机差了一点。",
        ]
        return random.choice(fail_texts)

    success_texts = [
        f"完美捕捉到{bird_name}{behavior}的瞬间！",
        f"一只{bird_name}正在{behavior}，成功拍下了精彩一刻。",
        f"耐心等待终于有了回报——{bird_name}{behavior}的画面收入囊中。",
    ]
    return random.choice(success_texts)


def process_tick(
    region_id: str,
    location_id: str,
    location_type: str,
    is_home_nearby: bool,
    player_skills: dict[str, int],
    equipment_stats: dict[str, float],
    battery_current: int,
    food_current: int,
    storage_remaining: int,
    food_drain_rate: float = 1.0,
    data: GameData | None = None,
) -> TickResult:
    """Process a single minute tick for a player in shooting state.

    This is the core settlement function called every minute.
    Nearby shooting uses the home bird pool, but still consumes supplies.
    """
    if data is None:
        data = game_data

    encounters: list[EncounterResult] = []
    total_likes = 0
    total_money = 0
    total_storage = 0
    skill_xp: dict[str, float] = {}

    # Determine number of encounters this tick (0-3)
    scouting = player_skills.get("scouting", 1)
    base_encounter_chance = 0.6 + 0.01 * _get_skill_bonus_levels(scouting)
    num_encounters = 0
    for _ in range(3):
        if random.random() < base_encounter_chance:
            num_encounters += 1
        base_encounter_chance *= 0.4  # Diminishing returns

    # Build encounter pool for this location
    encounter_pool: list[tuple[BirdSpecies, float]] = []
    for bird in data.birds.values():
        weight = calculate_encounter_weight(bird, region_id, location_type, data)
        if weight > 0:
            encounter_pool.append((bird, weight))

    if not encounter_pool:
        battery_consumed, food_consumed, should_return = _consume_supplies(
            battery_current,
            food_current,
            storage_remaining,
            0,
            equipment_stats.get("battery_drain", 1.0),
            food_drain_rate,
        )
        return TickResult(
            encounters=[],
            total_likes=0,
            total_money=0,
            total_storage_used=0,
            battery_consumed=battery_consumed,
            food_consumed=food_consumed,
            skill_xp={"scouting": 1.0},
            should_return_home=should_return,
            summary_text="这片区域似乎很安静，没有发现任何鸟类活动。",
        )

    # Weighted random selection
    total_weight = sum(w for _, w in encounter_pool)
    normalized_pool = [(bird, w / total_weight) for bird, w in encounter_pool]

    for _ in range(num_encounters):
        # Select a bird
        roll = random.random()
        cumulative = 0.0
        selected_bird: BirdSpecies | None = None
        for bird, prob in normalized_pool:
            cumulative += prob
            if roll < cumulative:
                selected_bird = bird
                break
        if selected_bird is None:
            selected_bird = encounter_pool[0][0]

        # Select a behavior
        available_behaviors = [
            data.behaviors[bid]
            for bid in selected_bird.behaviors
            if bid in data.behaviors
        ]
        if not available_behaviors:
            continue

        behavior = random.choice(available_behaviors)
        is_group = behavior.group_capable and selected_bird.group_capable and random.random() < 0.15

        # Approach check
        stealth = player_skills.get("stealth", 1)
        clothing_bonus = equipment_stats.get("clothing_stealth", 0.0)
        lens_reach = equipment_stats.get("lens_reach", 0.0)
        approached = calculate_approach_success(selected_bird, stealth, clothing_bonus, lens_reach)

        shot_success = False
        card_rarity: str | None = None
        template_number: int | None = None
        display_name: str | None = None
        quality = 0.0
        like_reward = 0
        money_reward = 0
        file_size = 0

        if approached:
            # Shot check
            snap = player_skills.get("snap", 1)
            telephoto = player_skills.get("telephoto", 1)
            lens_penalty = equipment_stats.get("lens_handling_penalty", 0.0)
            lens_reach = equipment_stats.get("lens_reach", 0.0)
            agility_bonus = equipment_stats.get("agility_bonus", 0.0)
            shot_success = calculate_shot_success(
                selected_bird,
                behavior.agility_modifier,
                snap,
                telephoto,
                lens_penalty,
                agility_bonus,
            )

            if shot_success:
                # Card rarity
                aesthetics = player_skills.get("aesthetics", 1)
                card_rarity = roll_card_rarity(aesthetics)
                template_number = random.randint(1, 3)
                display_name = f"{selected_bird.name_cn}-{behavior.name_cn}-{'I' * template_number if template_number <= 3 else 'III'}"

                # Fix template display
                template_labels = {1: "I", 2: "II", 3: "III"}
                display_name = f"{selected_bird.name_cn}-{behavior.name_cn}-{template_labels[template_number]}"

                # Quality and rewards
                rarity_multipliers = {
                    "normal": 1.0,
                    "silver": 1.5,
                    "gold": 3.0,
                    "competition": 6.0,
                    "collection": 15.0,
                }
                multiplier = rarity_multipliers.get(card_rarity, 1.0)
                group_bonus = 1.5 if is_group else 1.0

                quality = clamp(random.gauss(0.7, 0.15) * multiplier, 0.1, 5.0)
                like_reward = max(1, int(selected_bird.base_like_value * multiplier * group_bonus))
                # Money is the card's future sale value and is not granted immediately.
                money_reward = max(0, int(selected_bird.base_money_value * multiplier * group_bonus))

                file_size = calculate_photo_file_size(quality)

                total_likes += like_reward
                total_storage += file_size

        # Generate flavor text
        flavor = generate_flavor_text(
            approached, shot_success, selected_bird.name_cn, behavior.name_cn
        )

        encounters.append(EncounterResult(
            bird_id=selected_bird.id,
            bird_name_cn=selected_bird.name_cn,
            behavior_id=behavior.id,
            behavior_name_cn=behavior.name_cn,
            approached=approached,
            shot_success=shot_success,
            card_rarity=card_rarity,
            template_number=template_number,
            display_name=display_name,
            quality=quality,
            like_reward=like_reward,
            money_reward=money_reward,
            file_size=file_size,
            is_group_scene=is_group,
            flavor_text=flavor,
        ))

        # Skill XP
        skill_xp["scouting"] = skill_xp.get("scouting", 0) + 1.0
        if approached:
            xp_bonus = 2.0 if selected_bird.alertness > 0.6 else 1.0
            skill_xp["stealth"] = skill_xp.get("stealth", 0) + xp_bonus
        if shot_success:
            snap_bonus = 2.0 if behavior.agility_modifier > 0.6 else 1.0
            skill_xp["snap"] = skill_xp.get("snap", 0) + snap_bonus
            skill_xp["aesthetics"] = skill_xp.get("aesthetics", 0) + quality * 0.5
            telephoto_xp = calculate_telephoto_xp(card_rarity, lens_reach, data)
            if telephoto_xp > 0:
                skill_xp["telephoto"] = skill_xp.get("telephoto", 0) + telephoto_xp

    battery_consumed, food_consumed, should_return = _consume_supplies(
        battery_current,
        food_current,
        storage_remaining,
        total_storage,
        equipment_stats.get("battery_drain", 1.0),
        food_drain_rate,
    )

    # Summary text
    if not encounters:
        summary = "安静的一分钟，周围没有发现鸟类活动。"
    else:
        success_count = sum(1 for e in encounters if e.shot_success)
        summary = f"观察到 {len(encounters)} 次鸟类活动"
        if success_count > 0:
            summary += f"，成功拍摄 {success_count} 张照片"
        summary += "。"

    return TickResult(
        encounters=encounters,
        total_likes=total_likes,
        total_money=total_money,
        total_storage_used=total_storage,
        battery_consumed=battery_consumed,
        food_consumed=food_consumed,
        skill_xp=skill_xp,
        should_return_home=should_return,
        summary_text=summary,
    )
