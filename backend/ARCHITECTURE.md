# Birdollect Backend Architecture

## Overview

The backend is a FastAPI application with async SQLAlchemy 2 and SQLite.
Use a unique `BIRDOLLECT_SECRET_KEY` in deployment. The fallback is generated per process for local use.
It runs three background loops:

1. **Tick Loop** (every 60s): Processes shooting settlements for all active players, records immutable photo captures, auto-awards daily-bird / achievement rewards, and pushes reward events plus refreshed player snapshots
2. **Event Processor** (every 10s): Handles due events from the min-heap scheduler
3. **AI Asset Loop** (every 30s by default): Processes queued bird-art correction reports, card/equipment image jobs, and gold-and-above card-story generation

## Module Responsibilities

### `app/main.py`

- FastAPI app creation and lifespan management
- Background task orchestration (tick loop + event processor + art render loop)
- Player tick processing logic (encounter → card → photo-capture history → dex → rarity score → push), including automatic nearby packing XP, instant return-home cleanup on supply depletion, travel/packing XP pushes, daily-bird / achievement reward evaluation, reward-event payloads, full player snapshots on pushes, and hourly failed-art retry scheduling

### `app/models/`

- SQLAlchemy 2 typed ORM models
- `Player`: Core player entity with equipped camera/lens/clothing/backpack, durable unlocked-equipment state, supply bonus fields, persistent travel-arrival counters for achievement progress, and currency (storage in MB; starter defaults: 512 MB storage card, 8 GB hard drive)
- `PlayerSkill`: 7 skill types with level and XP
- `PlayerCardStack`: Stacked card inventory (4-tuple key) with first/last obtained timestamps, persisted `rarity_score` for leaderboard/inventory sorting, and async-generated `capture_story` / status fields for gold-and-above cards
- `PlayerBirdDexEntry`: Collection tracking per bird
- `PlayerPhotoCapture`: Immutable per-photo capture history used for lifetime progression metrics and today's top-five card board
- `PlayerAchievementReward`: One-time achievement reward claims per player
- `PlayerDailyBirdReward`: Per-player UTC claim records for the deterministic daily bird bonus
- `PendingEvent`: Scheduled events for the min-heap
- `BirdArtIssueReport`: Accepted player bird-art issue submissions, used to enforce the daily per-player correction quota
- `CardArtAsset` / `CardArtRenderJob`: AI card-image pipeline tracking
- `EquipmentArtAsset` / `EquipmentArtRenderJob`: AI equipment-image pipeline tracking

### `app/services/`

- `game_data.py`: Loads static JSON data into typed dataclasses, including bird taxonomy / encyclopedia metadata plus equipment and shop category definitions
- `game_actions.py`: Shared game business logic (travel, shoot, return, sell, dex, inventory, shop, rankings, home-data sync, player-submitted bird-art issue reports, plus BKN-only admin testing actions) used by both HTTP routes and WebSocket handler; handles starter/backpack normalization, home food refill semantics, persistent battery-departure loadout preferences, derived carry-weight fields (`carry_weight`, `carry_capacity`, `carry_load_ratio`, `food_drain_rate`), player-aware region payloads with `cross_region` and `travel_options`, travel modes (`standard` / `train` / `plane`) with `ticket_price`, leaderboard aggregation plus `today_top_cards`, home payload assembly (`daily_bird`, `achievements`, `reward_events`), sell-triggered achievement rewards, storage-card / hard-drive upgrade semantics, inventory/dex payload enrichment such as bird gameplay rarity, taxonomy metadata, species-first-discovery badges, and human-readable capture-location names, runtime player payload enrichment with active timed-transit ETA timestamps, a human-readable current location label, and a formula-derived `shooting_profile`, direct admin card grants/removals, and admin-triggered art regeneration jobs
- `encounter.py`: Core settlement math (weights, approach, shot, rarity, card rarity score, file sizes 1–200 MB based on final photo quality only), now consuming equipment `battery_drain`, `agility_bonus`, and load-adjusted `food_drain_rate` directly in settlement calculations, with telephoto XP granted only for successful shots taken through reach-boosted lenses and scaled by card rarity
- `event_scheduler.py`: Min-heap scheduler for timed events
- `tick_state.py`: Shared global tick clock so clients can render an accurate countdown to the next minute settlement
- `ws_manager.py`: WebSocket connection registry and push
- `skills.py`: Shared XP application and level-up helpers for tick, travel, and return flows
- `card_art.py`: Async card art generation via Doubao Seedream API, with short job-claim transactions so SQLite writes are not held during slow external renders, versioned art URLs for cache busting, optional per-bird info.json prompt enrichment, and duplicate-safe failed-job retries
- `card_story.py`: Async gold-and-above card-description generation via the shared LLM engine; stores per-stack text/state and pushes `card_story_ready` when prose is ready for inventory preview
- `equipment_art.py`: Async equipment art generation via Doubao Seedream API, with short job-claim transactions so SQLite writes are not held during slow external renders, versioned art URLs, and duplicate-safe failed-job retries
- `llm_engine.py`: Generic OpenAI-compatible chat-completions client that supports text-only and inline-image prompts for future model features, accepts either a base provider URL or a full `/chat/completions` endpoint from `backend/.env`, and omits optional parameters like `temperature` unless explicitly requested for provider compatibility
- `progression.py`: Progression helpers for immutable photo-capture writes, achievement progress/reward grants (including completed-behavior, endangered-species, and successful-travel milestones), deterministic daily-bird selection and claims, daily-bird habitat / starter-location summaries for the home payload, and the rankings `today_top_cards` payload
- `bird_art_reports.py`: Multimodal bird-art correction workflow that accepts player issue reports immediately, enforces a max-5 accepted reports/day/player quota, stores async processing state, updates `data/birds/{bird_id}/info.json`, and queues regenerated art from the AI loop

### `app/routers/`

- `auth.py`: Registration and login (SHA-256 prehash + `bcrypt`, with legacy `bcrypt` verification fallback)
- `game.py`: Thin HTTP wrappers around `game_actions`, including `get_home_data` plus player-aware `get_regions` / travel-mode requests (kept for debugging; primary game communication is WebSocket)
- `ws.py`: WebSocket endpoint — handles both server pushes and client-initiated action requests via `{action, data, req_id}` protocol, including `get_home_data`, player-aware `get_regions`, and travel-mode aware `travel`, with per-action debug traces removed to keep runtime logs quiet

### `app/logging_config.py`

- Structured logging: RotatingFileHandler for info/warning/error in `backend/logs/`
- SQLAlchemy and aiosqlite suppressed to WARNING; engine echo disabled even in debug mode
- Card art (`app.services.card_art`) logs at INFO to surface lifecycle events without debug noise

### `app/database.py`

- Session factory plus lightweight additive SQLite schema migration for newly introduced tables and columns on startup; SQLite connections enable WAL mode, `busy_timeout`, and `synchronous=NORMAL` to reduce lock contention during background loops

## Type Safety

pyright is configured at `strict` level. All shared boundary functions
have explicit return types. WebSocket payloads use typed dicts.

## WebSocket Protocol

Client sends: `{"action": "travel", "data": {"location_id": "...", "travel_mode": "train"}, "req_id": "uuid"}`
Server responds: `{"type": "action_result", "action": "travel", "req_id": "uuid", "data": {...}, "player": {...}}`
State-changing actions (travel, shoot_nearby, return_home, sell_cards, purchase_item, sync) include a fresh `player` dict.
Read-only actions include `get_inventory`, `get_dex`, `get_regions`, `get_shop`, and `get_rankings`.
`get_home_data` is intentionally treated as state-changing because it can award newly completed achievements and returns `daily_bird`, `achievements`, `reward_events`, plus a refreshed `player` snapshot.
`travel` accepts `standard`, `train`, and `plane`; responses carry the chosen `travel_mode` and `ticket_price`, while `get_regions` returns player-specific `cross_region` flags and `travel_options` for each location. `set_battery_loadout` stores the preferred battery amount to pack on future departures, and player snapshots now include `battery_loadout` alongside the actual current battery.
`get_rankings` includes `today_top_cards`, a top-five board assembled from immutable same-day capture records.
`get_inventory` returns per-stack `capture_story`, `capture_story_status`, and a human-readable `capture_location_name`; gold-and-above stacks transition from preparing to ready asynchronously after capture.
Player-facing corrective action `report_bird_art_issue` accepts a bird/behavior/template plus issue description, rejects submissions after 5 accepted reports per player per UTC day, returns success immediately after enqueueing the report, and lets the AI loop asynchronously analyze the image, persist bird guidance, and queue a rerender.
Admin-only actions available to the `BKN` account include `get_admin_data`, `admin_adjust_money`, `admin_add_card`, `admin_remove_card`, `admin_regenerate_card_art`, and `admin_regenerate_equipment_art`.
`tick_result` pushes include `occurred_at`, `next_tick_at`, storage usage, carry-weight summary (`carry_weight`, `carry_capacity`, `carry_load_ratio`, `food_drain_rate`), `reward_events`, and a full `player` snapshot so the frontend can render minute-precision timestamps, a live countdown bar, current supply state, and newly granted rewards.
`travel_arrived` and `returned_home` pushes also include `next_tick_at`, refreshed `player` payloads, carry-weight state, and serialized skill-gain summaries so travel/packing progression stays in sync with background events; `travel_arrived` may additionally include achievement `reward_events` when first-arrival milestones complete.
`card_story_ready` pushes patch cached inventory stacks in place when a gold-and-above card description finishes generating.
When the player is in a timed transit state, the shared `player` dict also carries `transit_started_at` and `transit_arrival_at`, derived from the active pending event rather than a separate player column; all player snapshots also include `current_location_name` so the frontend can show destination / shooting-place labels without reloading static region data.
Action responses are sent directly on the handler's websocket (not via ws_manager) to ensure
request/response correlation survives reconnects. `ws_manager.disconnect()` is identity-aware—
only the matching websocket can remove itself from the registry. Duplicate-session handling uses application close codes: newcomers without `takeover=true` are rejected with `4002` / `session_active_elsewhere`, while explicit manual takeovers replace the older socket with `4001` / `session_replaced` so the frontend can stop auto-reconnect and ask the user whether to reconnect manually.

## AI Generation Pipeline

- Card art and equipment art generation both use Doubao Seedream 4.0 (async via httpx), requesting 2K images with multi-image generation disabled
- `BIRDOLLECT_AI_IMAGE_ENABLED=false` stops card and equipment rendering and pauses image correction submissions and processing. Existing images remain available.
- `CardArtAsset` / `EquipmentArtAsset` track per-image render status (preparing/ready/failed); no URL stored in DB
- Render jobs are queued separately for cards and equipment, then processed by the shared AI loop
- Gold-and-above card stacks also queue a short LLM-written capture vignette; text is stored directly on `PlayerCardStack` rather than in a separate asset table
- Images are requested from the provider at a large compatible size, then downscaled with Pillow to 600x400 PNG before saving
- Missing on-disk assets are auto-queued for regeneration during inventory/shop reads and the render loop
- Card-art jobs that stay queued/running for over five minutes are requeued during the hourly retry pass so `preparing` assets do not stall indefinitely
- Failed card and equipment jobs are retried automatically every hour; card-story failures are also requeued on the same cadence
- Generated images are saved to `data/birds/{bird_id}/{behavior_id}-{template}.png` and `data/equipment/{equipment_id}.png`
- Served via `/data/` static mount; URLs are derived from path convention, not DB, and include file-mtime cache-busting query strings when ready
- On completion, `art_ready`, `equipment_art_ready`, and `card_story_ready` WebSocket messages are broadcast to connected players
- Image and prose generation are fully decoupled from card drops, dex unlocks, and shop browsing
