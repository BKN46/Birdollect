"""Player progression helpers for achievements, daily bird rewards, and daily top cards."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import desc, func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.player import (
    HomeRegion,
    Player,
    PlayerAchievementReward,
    PlayerDailyBirdReward,
    PlayerPhotoCapture,
)
from app.services.card_art import get_art_url_if_ready
from app.services.encounter import calculate_card_rarity_score
from app.services.game_data import BirdSpecies, game_data

DAILY_BIRD_REWARD_MONEY = 50
VULNERABLE_IUCN_LEVELS = {"VU", "EN", "CR"}
ENDANGERED_IUCN_LEVELS = {"EN", "CR"}
CRITICALLY_ENDANGERED_IUCN_LEVELS = {"CR"}
LOCATION_TYPE_LABELS = {
    "park": "公园",
    "wetland": "湿地",
    "forest": "林地",
    "shore": "海岸",
    "grassland": "草地",
    "village": "村落",
}


@dataclass(frozen=True)
class ProgressMetricSnapshot:
    """Aggregated progression metrics derived from the player's persistent state."""

    captured_cards_total: int
    distinct_birds_total: int
    completed_behavior_species_total: int
    travel_arrivals_total: int
    cross_region_arrivals_total: int
    likes_total: int
    vulnerable_species_total: int
    endangered_species_total: int
    critically_endangered_species_total: int
    best_card_score: int
    unlocked_card_rarities: set[str]


def _split_csv_values(raw: str) -> set[str]:
    return {value for value in raw.split(",") if value}


def _normalize_timestamp(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value
    return value.astimezone(UTC).replace(tzinfo=None)


def _utc_now_naive() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _get_today_key(now: datetime | None = None) -> str:
    timestamp = now or _utc_now_naive()
    return _normalize_timestamp(timestamp).date().isoformat()


def _get_today_bounds(now: datetime | None = None) -> tuple[datetime, datetime]:
    timestamp = _normalize_timestamp(now or _utc_now_naive())
    start = datetime.combine(timestamp.date(), datetime.min.time())
    return start, start + timedelta(days=1)


def _get_daily_bird_candidates() -> list[BirdSpecies]:
    starter_regions = {
        HomeRegion.NORTHEAST.value,
        HomeRegion.NORTH_CHINA.value,
        HomeRegion.CENTRAL.value,
        HomeRegion.SOUTH.value,
    }
    return sorted(
        [
            bird
            for bird in game_data.birds.values()
            if bird.gameplay_rarity == "common"
            and bird.iucn_level == "LC"
            and starter_regions.issubset(set(bird.regions))
        ],
        key=lambda bird: bird.id,
    )


def _build_daily_bird_habitat_summary(bird: BirdSpecies) -> tuple[list[str], list[str]]:
    starter_regions = {
        HomeRegion.NORTHEAST.value,
        HomeRegion.NORTH_CHINA.value,
        HomeRegion.CENTRAL.value,
        HomeRegion.SOUTH.value,
    }
    terrain_labels: list[str] = []
    starter_locations: list[str] = []

    for location_id in bird.locations:
        location = game_data.locations.get(location_id)
        if location is None:
            continue

        terrain_label = LOCATION_TYPE_LABELS.get(location.location_type, location.location_type)
        if terrain_label not in terrain_labels:
            terrain_labels.append(terrain_label)

        if location.region_id in starter_regions:
            region = game_data.regions.get(location.region_id)
            region_name = region.name_cn if region is not None else location.region_id
            starter_label = f"{region_name}·{location.name_cn}"
            if starter_label not in starter_locations:
                starter_locations.append(starter_label)

    return terrain_labels, starter_locations


def get_daily_bird_species(target_date: date | None = None) -> BirdSpecies | None:
    """Select the global daily bird deterministically from the eligible starter pool."""
    candidates = _get_daily_bird_candidates()
    if not candidates:
        return None

    day_value = target_date or _utc_now_naive().date()
    index = day_value.toordinal() % len(candidates)
    return candidates[index]


def build_reward_event(
    kind: str,
    title: str,
    description: str,
    reward_money: int,
) -> dict[str, Any]:
    return {
        "kind": kind,
        "title": title,
        "description": description,
        "reward_money": reward_money,
    }


def _get_best_card_score(player: Player) -> int:
    best_score = 0
    for stack in player.card_stacks:
        score = stack.rarity_score
        if score <= 0:
            score = calculate_card_rarity_score(
                stack.card_rarity,
                stack.bird_id,
                stack.behavior_id,
                1.0,
            )
        if score > best_score:
            best_score = score
    return best_score


def _get_unlocked_card_rarities(player: Player) -> set[str]:
    rarities = {stack.card_rarity for stack in player.card_stacks}
    for entry in player.dex_entries:
        rarities.update(_split_csv_values(entry.discovered_rarities))
    return rarities


def _get_distinct_bird_ids(player: Player) -> set[str]:
    discovered = {entry.bird_id for entry in player.dex_entries}
    discovered.update(stack.bird_id for stack in player.card_stacks)
    return discovered


def _count_species_by_iucn_levels(
    bird_ids: set[str],
    levels: set[str],
) -> int:
    return sum(
        1
        for bird_id in bird_ids
        if (bird := game_data.birds.get(bird_id)) is not None and bird.iucn_level in levels
    )


def _get_completed_behavior_species_total(player: Player) -> int:
    completed_total = 0
    for entry in player.dex_entries:
        bird = game_data.birds.get(entry.bird_id)
        if bird is None:
            continue

        required_behaviors = set(bird.behaviors)
        if not required_behaviors:
            continue

        discovered_behaviors = _split_csv_values(entry.discovered_behaviors)
        if required_behaviors.issubset(discovered_behaviors):
            completed_total += 1

    return completed_total


async def _collect_progress_metrics(
    session: AsyncSession,
    player: Player,
) -> ProgressMetricSnapshot:
    capture_count_result = await session.execute(
        select(func.count(PlayerPhotoCapture.id)).where(PlayerPhotoCapture.player_id == player.id)
    )
    recorded_capture_count = int(capture_count_result.scalar_one() or 0)
    distinct_birds = _get_distinct_bird_ids(player)

    return ProgressMetricSnapshot(
        captured_cards_total=recorded_capture_count,
        distinct_birds_total=len(distinct_birds),
        completed_behavior_species_total=_get_completed_behavior_species_total(player),
        travel_arrivals_total=int(player.travel_arrivals_total),
        cross_region_arrivals_total=int(player.cross_region_arrivals_total),
        likes_total=player.likes,
        vulnerable_species_total=_count_species_by_iucn_levels(distinct_birds, VULNERABLE_IUCN_LEVELS),
        endangered_species_total=_count_species_by_iucn_levels(distinct_birds, ENDANGERED_IUCN_LEVELS),
        critically_endangered_species_total=_count_species_by_iucn_levels(
            distinct_birds,
            CRITICALLY_ENDANGERED_IUCN_LEVELS,
        ),
        best_card_score=_get_best_card_score(player),
        unlocked_card_rarities=_get_unlocked_card_rarities(player),
    )


def _resolve_achievement_progress(
    requirement: dict[str, Any],
    metrics: ProgressMetricSnapshot,
) -> tuple[int, int, bool]:
    requirement_type = str(requirement.get("type", ""))
    target = int(requirement.get("target", 1))

    if requirement_type == "captured_cards_total":
        progress = metrics.captured_cards_total
    elif requirement_type == "distinct_birds_total":
        progress = metrics.distinct_birds_total
    elif requirement_type == "completed_behavior_species_total":
        progress = metrics.completed_behavior_species_total
    elif requirement_type == "travel_arrivals_total":
        progress = metrics.travel_arrivals_total
    elif requirement_type == "cross_region_arrivals_total":
        progress = metrics.cross_region_arrivals_total
    elif requirement_type == "likes_total":
        progress = metrics.likes_total
    elif requirement_type == "vulnerable_species_total":
        progress = metrics.vulnerable_species_total
    elif requirement_type == "endangered_species_total":
        progress = metrics.endangered_species_total
    elif requirement_type == "critically_endangered_species_total":
        progress = metrics.critically_endangered_species_total
    elif requirement_type == "best_card_score":
        progress = metrics.best_card_score
    elif requirement_type == "card_rarity_unlocked":
        rarities = {
            value
            for value in requirement.get("rarities", [])
            if isinstance(value, str)
        }
        progress = 1 if metrics.unlocked_card_rarities & rarities else 0
        target = 1
    else:
        progress = 0

    return progress, target, progress >= target


async def get_achievement_payload(
    session: AsyncSession,
    player: Player,
    award_new: bool,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Build the frontend achievement payload and optionally award newly completed entries."""
    metrics = await _collect_progress_metrics(session, player)
    reward_result = await session.execute(
        select(PlayerAchievementReward).where(PlayerAchievementReward.player_id == player.id)
    )
    existing_rewards = {
        reward.achievement_id: reward
        for reward in reward_result.scalars().all()
    }

    items: list[dict[str, Any]] = []
    reward_events: list[dict[str, Any]] = []
    completed_count = 0

    for achievement in game_data.achievements.values():
        progress_value, target_value, is_completed = _resolve_achievement_progress(
            achievement.requirement,
            metrics,
        )
        reward_row = existing_rewards.get(achievement.id)

        if reward_row is None and is_completed and award_new:
            awarded_at = _utc_now_naive()
            insert_stmt = (
                insert(PlayerAchievementReward)
                .values(
                    player_id=player.id,
                    achievement_id=achievement.id,
                    reward_money=achievement.reward_money,
                    awarded_at=awarded_at,
                )
                .prefix_with("OR IGNORE")
            )
            insert_result = await session.execute(insert_stmt)
            if insert_result.rowcount and insert_result.rowcount > 0:
                player.money += achievement.reward_money
                reward_events.append(build_reward_event(
                    "achievement",
                    achievement.name_cn,
                    achievement.description,
                    achievement.reward_money,
                ))
                reward_row = PlayerAchievementReward(
                    player_id=player.id,
                    achievement_id=achievement.id,
                    reward_money=achievement.reward_money,
                    awarded_at=awarded_at,
                )
                existing_rewards[achievement.id] = reward_row

        if is_completed:
            completed_count += 1

        items.append({
            "id": achievement.id,
            "name_cn": achievement.name_cn,
            "description": achievement.description,
            "reward_money": achievement.reward_money,
            "progress_value": progress_value,
            "target_value": target_value,
            "is_completed": is_completed,
            "is_awarded": reward_row is not None,
            "awarded_at": reward_row.awarded_at.isoformat() if reward_row is not None else None,
        })

    return {
        "completed_count": completed_count,
        "total_count": len(items),
        "items": items,
    }, reward_events


async def get_daily_bird_payload(
    session: AsyncSession,
    player: Player,
    now: datetime | None = None,
) -> dict[str, Any] | None:
    bird = get_daily_bird_species((_normalize_timestamp(now or _utc_now_naive())).date())
    if bird is None:
        return None

    today_key = _get_today_key(now)
    reward_result = await session.execute(
        select(PlayerDailyBirdReward).where(
            PlayerDailyBirdReward.player_id == player.id,
            PlayerDailyBirdReward.reward_date == today_key,
        )
    )
    reward_row = reward_result.scalar_one_or_none()
    terrain_labels, starter_locations = _build_daily_bird_habitat_summary(bird)

    return {
        "date": today_key,
        "bird_id": bird.id,
        "name_cn": bird.name_cn,
        "name_en": bird.name_en,
        "scientific_name": bird.scientific_name,
        "encyclopedia_url": bird.encyclopedia_url,
        "iucn_level": bird.iucn_level,
        "gameplay_rarity": bird.gameplay_rarity,
        "terrain_labels": terrain_labels,
        "starter_locations": starter_locations,
        "reward_money": DAILY_BIRD_REWARD_MONEY,
        "claimed_today": reward_row is not None,
        "claimed_at": reward_row.awarded_at.isoformat() if reward_row is not None else None,
    }


async def award_daily_bird_reward(
    session: AsyncSession,
    player: Player,
    captured_bird_ids: list[str],
    captured_at: datetime,
) -> dict[str, Any] | None:
    """Award today's daily bird bonus if the player captured the selected species."""
    if not captured_bird_ids:
        return None

    bird = get_daily_bird_species(_normalize_timestamp(captured_at).date())
    if bird is None or bird.id not in set(captured_bird_ids):
        return None

    today_key = _get_today_key(captured_at)
    insert_stmt = (
        insert(PlayerDailyBirdReward)
        .values(
            player_id=player.id,
            reward_date=today_key,
            bird_id=bird.id,
            reward_money=DAILY_BIRD_REWARD_MONEY,
            awarded_at=_normalize_timestamp(captured_at),
        )
        .prefix_with("OR IGNORE")
    )
    insert_result = await session.execute(insert_stmt)
    if not insert_result.rowcount or insert_result.rowcount <= 0:
        return None

    player.money += DAILY_BIRD_REWARD_MONEY
    return build_reward_event(
        "daily_bird",
        f"今日鸟种：{bird.name_cn}",
        "拍到今日鸟种的首张卡片",
        DAILY_BIRD_REWARD_MONEY,
    )


def record_photo_capture(
    session: AsyncSession,
    player: Player,
    bird_id: str,
    behavior_id: str,
    template_number: int,
    card_rarity: str,
    display_name: str,
    rarity_score: int,
    captured_at: datetime,
) -> None:
    """Persist one immutable capture record for daily rankings and lifetime milestones."""
    session.add(PlayerPhotoCapture(
        player_id=player.id,
        bird_id=bird_id,
        behavior_id=behavior_id,
        template_number=template_number,
        card_rarity=card_rarity,
        display_name=display_name,
        rarity_score=rarity_score,
        captured_at=_normalize_timestamp(captured_at),
    ))


async def build_today_top_cards_payload(session: AsyncSession) -> list[dict[str, Any]]:
    """Build today's top-five captured cards ordered by rarity score."""
    today_start, tomorrow_start = _get_today_bounds()
    result = await session.execute(
        select(PlayerPhotoCapture, Player.username)
        .join(Player, Player.id == PlayerPhotoCapture.player_id)
        .where(PlayerPhotoCapture.captured_at >= today_start)
        .where(PlayerPhotoCapture.captured_at < tomorrow_start)
        .order_by(
            desc(PlayerPhotoCapture.rarity_score),
            desc(PlayerPhotoCapture.captured_at),
            desc(PlayerPhotoCapture.id),
        )
        .limit(5)
    )

    cards: list[dict[str, Any]] = []
    for capture, username in result.all():
        image_url = get_art_url_if_ready(
            capture.bird_id,
            capture.behavior_id,
            capture.template_number,
        )
        cards.append({
            "player_id": capture.player_id,
            "username": username,
            "bird_id": capture.bird_id,
            "behavior_id": capture.behavior_id,
            "template_number": capture.template_number,
            "display_name": capture.display_name,
            "card_rarity": capture.card_rarity,
            "rarity_score": capture.rarity_score,
            "captured_at": capture.captured_at.isoformat(),
            "image_url": image_url,
            "image_status": "ready" if image_url else "preparing",
        })
    return cards
