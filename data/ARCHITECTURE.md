# Birdollect Data Architecture

## Static Data Files

All game content is defined in JSON files under `data/`.
The backend loads these at startup via `app/services/game_data.py`.

### Files

| File | Description | Count |
| ------ | ------------- | ------- |
| `achievements.json` | Achievement definitions with progression requirements and one-time money rewards | 55 |
| `birds.json` | Bird species with attributes, taxonomy metadata, and encyclopedia links | 230 |
| `regions.json` | 7 regions with locations | 7 regions, 20 locations |
| `behaviors.json` | Bird behavior types | 8 |
| `equipment.json` | Cameras, lenses, clothing, backpacks, vehicles, storage-card upgrades, supplies, hard-drive upgrades | 63 |
| `card_rarities.json` | Card rarity tiers | 5 |
| `skills.json` | Skill definitions and curves | 7 |
| `shop.json` | Shop categories | 7 |

## Data Relationships

- Birds reference regions (by ID) and behaviors (by ID)
- Birds also carry taxonomy metadata (`taxonomy_order(_cn)`, `taxonomy_family(_cn)`, `taxonomy_genus`) plus a player-facing `encyclopedia_url` for frontend detail views and filters
- Regions contain locations
- Equipment has slot types (`camera`, `lens`, `clothing`, `backpack`, `vehicle`, `supply`, `hard_drive`) and stat dictionaries; cameras/lenses can contribute `weight`, backpacks can contribute `carry_capacity`, vehicles can contribute `travel_speed_bonus`, and storage cards / hard drives use absolute capacity targets for progression tiers
- Achievements define requirement types plus fixed money rewards; per-player completion and claim state lives in backend ORM tables rather than JSON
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
- Optional prompt-guidance file: `info.json`
- Each "bird + behavior" combo has up to 3 templates (1, 2, 3)
- Path is the single source of truth — no URL stored in database
- Served via static mount at `/data/birds/...`
- Directories created on-demand when render jobs complete

## Optional Bird Prompt Metadata

Each bird directory may also contain `data/birds/{bird_id}/info.json`.

- Purpose: persist LLM-extracted bird traits and behavior-specific correction notes after players report generated-image errors
- Loaded by backend startup and hot-reloaded when a new report updates the file
- Expected fields: `bird_id`, `bird_name_cn`, `appearance_summary`, `key_traits[]`, `prompt_hint`, `behavior_notes`, `updated_at`, `reports[]`
- `reports[]` stores recent report summaries only; it is not gameplay state and does not affect stacking or dex logic except through future art prompts
