"""Static game data loader.

Loads JSON data files from the data/ directory and provides
typed access to bird species, regions, behaviors, equipment, etc.
"""

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.config import get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class BirdBehavior:
    """A behavior a bird can exhibit."""

    id: str
    name: str
    name_cn: str
    agility_modifier: float  # Higher = harder to photograph
    rarity_weight: float  # How common this behavior is
    group_capable: bool  # Can appear in group scenes


@dataclass(frozen=True)
class BirdSpecies:
    """A bird species with all gameplay attributes."""

    id: str
    name_cn: str
    name_en: str
    scientific_name: str
    taxonomy_order: str
    taxonomy_order_cn: str
    taxonomy_family: str
    taxonomy_family_cn: str
    taxonomy_genus: str
    encyclopedia_url: str
    regions: list[str]
    locations: list[str]
    iucn_level: str  # LC, NT, VU, EN, CR
    gameplay_rarity: str  # common, uncommon, rare, epic, legendary
    body_size: float  # 1.0 = small, 5.0 = very large
    alertness: float  # 0.0 - 1.0
    agility: float  # 0.0 - 1.0
    behaviors: list[str]  # behavior IDs
    group_capable: bool
    base_like_value: int
    base_money_value: int


@dataclass(frozen=True)
class BirdInfoReport:
    """Persisted player report summary used to refine future art prompts."""

    reported_at: str
    reporter: str
    issue_type: str
    description: str
    behavior_id: str
    template_number: int
    image_file: str
    analysis_summary: str
    extracted_traits: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class BirdInfo:
    """Optional per-bird prompt guidance derived from player reports."""

    bird_id: str
    bird_name_cn: str
    appearance_summary: str = ""
    key_traits: list[str] = field(default_factory=list)
    prompt_hint: str = ""
    behavior_notes: dict[str, str] = field(default_factory=dict)
    updated_at: str = ""
    reports: list[BirdInfoReport] = field(default_factory=list)


@dataclass(frozen=True)
class Region:
    """A game region."""

    id: str
    name: str
    name_cn: str
    is_starter: bool
    locations: list["Location"]


@dataclass(frozen=True)
class Location:
    """A specific location within a region."""

    id: str
    name: str
    name_cn: str
    region_id: str
    location_type: str  # park, wetland, forest, shore, grassland, village
    travel_minutes: int  # Travel time from home
    unlock_requirements: dict[str, Any] = field(default_factory=dict)
    scene_tags: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Equipment:
    """An equipment item."""

    id: str
    name: str
    name_cn: str
    slot: str  # camera, lens, clothing, backpack, vehicle, supply, hard_drive
    tier: int
    price: int
    stats: dict[str, float] = field(default_factory=dict)
    unlock_requirements: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class CardRarity:
    """Card-level rarity definition."""

    id: str
    name: str
    name_cn: str
    base_probability: float
    value_multiplier: float
    border_style: str


@dataclass(frozen=True)
class SkillDefinition:
    """Skill curve and unlock thresholds."""

    id: str
    name: str
    name_cn: str
    max_level: int
    xp_curve_base: float
    xp_curve_exponent: float
    unlocks: dict[int, str]  # level -> unlock description


@dataclass(frozen=True)
class ShopCategory:
    """A shop category with a list of item ids."""

    id: str
    name: str
    name_cn: str
    items: list[str]


@dataclass(frozen=True)
class AchievementDefinition:
    """Static achievement definition loaded from JSON."""

    id: str
    name_cn: str
    description: str
    reward_money: int
    requirement: dict[str, Any] = field(default_factory=dict)


class GameData:
    """Central access point for all static game data."""

    def __init__(self) -> None:
        self.birds: dict[str, BirdSpecies] = {}
        self.bird_info: dict[str, BirdInfo] = {}
        self.behaviors: dict[str, BirdBehavior] = {}
        self.regions: dict[str, Region] = {}
        self.locations: dict[str, Location] = {}
        self.equipment: dict[str, Equipment] = {}
        self.card_rarities: dict[str, CardRarity] = {}
        self.skills: dict[str, SkillDefinition] = {}
        self.shop_categories: dict[str, ShopCategory] = {}
        self.achievements: dict[str, AchievementDefinition] = {}

    def load_all(self) -> None:
        """Load all static data from JSON files."""
        data_dir = get_settings().data_dir
        self._load_behaviors(data_dir / "behaviors.json")
        self._load_birds(data_dir / "birds.json")
        self._load_regions(data_dir / "regions.json")
        self._load_equipment(data_dir / "equipment.json")
        self._load_card_rarities(data_dir / "card_rarities.json")
        self._load_skills(data_dir / "skills.json")
        self._load_shop(data_dir / "shop.json")
        self._load_achievements(data_dir / "achievements.json")
        self._load_bird_info(data_dir / "birds")

    def _load_json(self, path: Path) -> Any:
        """Load and parse a JSON file."""
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    def _load_behaviors(self, path: Path) -> None:
        raw: list[dict[str, Any]] = self._load_json(path)
        for item in raw:
            b = BirdBehavior(
                id=item["id"],
                name=item["name"],
                name_cn=item["name_cn"],
                agility_modifier=item["agility_modifier"],
                rarity_weight=item["rarity_weight"],
                group_capable=item.get("group_capable", False),
            )
            self.behaviors[b.id] = b

    def _load_birds(self, path: Path) -> None:
        raw: list[dict[str, Any]] = self._load_json(path)
        for item in raw:
            bird = BirdSpecies(
                id=item["id"],
                name_cn=item["name_cn"],
                name_en=item["name_en"],
                scientific_name=item["scientific_name"],
                taxonomy_order=item.get("taxonomy_order", ""),
                taxonomy_order_cn=item.get("taxonomy_order_cn", ""),
                taxonomy_family=item.get("taxonomy_family", ""),
                taxonomy_family_cn=item.get("taxonomy_family_cn", ""),
                taxonomy_genus=item.get("taxonomy_genus", ""),
                encyclopedia_url=item.get("encyclopedia_url", ""),
                regions=item["regions"],
                locations=item.get("locations", []),
                iucn_level=item["iucn_level"],
                gameplay_rarity=item["gameplay_rarity"],
                body_size=item["body_size"],
                alertness=item["alertness"],
                agility=item["agility"],
                behaviors=item["behaviors"],
                group_capable=item.get("group_capable", False),
                base_like_value=item["base_like_value"],
                base_money_value=item["base_money_value"],
            )
            self.birds[bird.id] = bird

    def _parse_bird_info(self, bird_id: str, raw: dict[str, Any]) -> BirdInfo:
        reports = [
            BirdInfoReport(
                reported_at=str(item.get("reported_at", "")),
                reporter=str(item.get("reporter", "")),
                issue_type=str(item.get("issue_type", "")),
                description=str(item.get("description", "")),
                behavior_id=str(item.get("behavior_id", "")),
                template_number=int(item.get("template_number", 0)),
                image_file=str(item.get("image_file", "")),
                analysis_summary=str(item.get("analysis_summary", "")),
                extracted_traits=[
                    value for value in item.get("extracted_traits", []) if isinstance(value, str)
                ],
            )
            for item in raw.get("reports", [])
            if isinstance(item, dict)
        ]
        return BirdInfo(
            bird_id=bird_id,
            bird_name_cn=str(raw.get("bird_name_cn", self.birds.get(bird_id).name_cn if bird_id in self.birds else bird_id)),
            appearance_summary=str(raw.get("appearance_summary", "")),
            key_traits=[value for value in raw.get("key_traits", []) if isinstance(value, str)],
            prompt_hint=str(raw.get("prompt_hint", "")),
            behavior_notes={
                key: value
                for key, value in raw.get("behavior_notes", {}).items()
                if isinstance(key, str) and isinstance(value, str)
            },
            updated_at=str(raw.get("updated_at", "")),
            reports=reports,
        )

    def _load_bird_info(self, birds_dir: Path) -> None:
        self.bird_info = {}
        for bird_id in self.birds:
            info_path = birds_dir / bird_id / "info.json"
            if not info_path.is_file():
                continue
            try:
                raw = self._load_json(info_path)
                if isinstance(raw, dict):
                    self.bird_info[bird_id] = self._parse_bird_info(bird_id, raw)
            except Exception:
                logger.exception("Failed to load bird info: %s", info_path)

    def reload_bird_info(self, bird_id: str) -> BirdInfo | None:
        """Reload one bird's optional prompt-guidance file from disk."""
        info_path = get_settings().data_dir / "birds" / bird_id / "info.json"
        if not info_path.is_file():
            self.bird_info.pop(bird_id, None)
            return None

        raw = self._load_json(info_path)
        if not isinstance(raw, dict):
            raise ValueError(f"Invalid bird info payload for {bird_id}")
        parsed = self._parse_bird_info(bird_id, raw)
        self.bird_info[bird_id] = parsed
        return parsed

    def _load_regions(self, path: Path) -> None:
        raw: list[dict[str, Any]] = self._load_json(path)
        for item in raw:
            locations: list[Location] = []
            for loc in item.get("locations", []):
                location = Location(
                    id=loc["id"],
                    name=loc["name"],
                    name_cn=loc["name_cn"],
                    region_id=item["id"],
                    location_type=loc["location_type"],
                    travel_minutes=loc["travel_minutes"],
                    unlock_requirements=loc.get("unlock_requirements", {}),
                    scene_tags=loc.get("scene_tags", []),
                )
                locations.append(location)
                self.locations[location.id] = location

            region = Region(
                id=item["id"],
                name=item["name"],
                name_cn=item["name_cn"],
                is_starter=item.get("is_starter", False),
                locations=locations,
            )
            self.regions[region.id] = region

    def _load_equipment(self, path: Path) -> None:
        raw: list[dict[str, Any]] = self._load_json(path)
        for item in raw:
            eq = Equipment(
                id=item["id"],
                name=item["name"],
                name_cn=item["name_cn"],
                slot=item["slot"],
                tier=item["tier"],
                price=item["price"],
                stats=item.get("stats", {}),
                unlock_requirements=item.get("unlock_requirements", {}),
            )
            self.equipment[eq.id] = eq

    def _load_card_rarities(self, path: Path) -> None:
        raw: list[dict[str, Any]] = self._load_json(path)
        for item in raw:
            cr = CardRarity(
                id=item["id"],
                name=item["name"],
                name_cn=item["name_cn"],
                base_probability=item["base_probability"],
                value_multiplier=item["value_multiplier"],
                border_style=item.get("border_style", "default"),
            )
            self.card_rarities[cr.id] = cr

    def _load_skills(self, path: Path) -> None:
        raw: list[dict[str, Any]] = self._load_json(path)
        for item in raw:
            sk = SkillDefinition(
                id=item["id"],
                name=item["name"],
                name_cn=item["name_cn"],
                max_level=item["max_level"],
                xp_curve_base=item["xp_curve_base"],
                xp_curve_exponent=item["xp_curve_exponent"],
                unlocks={int(k): v for k, v in item.get("unlocks", {}).items()},
            )
            self.skills[sk.id] = sk

    def _load_shop(self, path: Path) -> None:
        raw: list[dict[str, Any]] = self._load_json(path)
        for item in raw:
            category = ShopCategory(
                id=item["id"],
                name=item["name"],
                name_cn=item["name_cn"],
                items=item.get("items", []),
            )
            self.shop_categories[category.id] = category

    def _load_achievements(self, path: Path) -> None:
        raw: list[dict[str, Any]] = self._load_json(path)
        for item in raw:
            achievement = AchievementDefinition(
                id=item["id"],
                name_cn=item["name_cn"],
                description=item.get("description", ""),
                reward_money=int(item.get("reward_money", 0)),
                requirement=item.get("requirement", {}),
            )
            self.achievements[achievement.id] = achievement


# Singleton instance
game_data = GameData()
