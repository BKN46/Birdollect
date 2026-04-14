# Birdollect Data Architecture

## Static Data Files

All game content is defined in JSON files under `data/`.
The backend loads these at startup via `app/services/game_data.py`.

### Files

| File | Description | Count |
| ------ | ------------- | ------- |
| `birds.json` | Bird species with attributes | 230 |
| `regions.json` | 7 regions with locations | 7 regions, 20 locations |
| `behaviors.json` | Bird behavior types | 8 |
| `equipment.json` | Cameras, lenses, clothing, backpacks, storage-card upgrades, supplies, hard-drive upgrades | 34 |
| `card_rarities.json` | Card rarity tiers | 5 |
| `skills.json` | Skill definitions and curves | 7 |
| `shop.json` | Shop categories | 6 |

## Data Relationships

- Birds reference regions (by ID) and behaviors (by ID)
- Regions contain locations
- Equipment has slot types (`camera`, `lens`, `clothing`, `backpack`, `supply`, `hard_drive`) and stat dictionaries; storage cards and hard drives use absolute capacity targets for progression tiers
- Shop categories reference equipment item ids in storefront order
- Card rarities define probability distributions
- Skills define XP curves and unlock thresholds

## Extension Points

- `season_tags` / `weather_tags` fields reserved in location data
- Equipment `unlock_requirements` supports future gating
- Bird `locations` field supports fine-grained habitat matching

## Card Art Storage

AI-generated card art is stored under `data/birds/{bird_id}/`:

- File naming: `{behavior_id}-{template_number}.png`
- Each "bird + behavior" combo has up to 3 templates (1, 2, 3)
- Path is the single source of truth — no URL stored in database
- Served via static mount at `/data/birds/...`
- Directories created on-demand when render jobs complete
