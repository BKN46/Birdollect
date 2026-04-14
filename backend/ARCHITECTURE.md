# Birdollect Backend Architecture

## Overview

The backend is a FastAPI application with async SQLAlchemy 2 and SQLite.
It runs three background loops:

1. **Tick Loop** (every 60s): Processes shooting settlements for all active players
2. **Event Processor** (every 10s): Handles due events from the min-heap scheduler
3. **Art Render Loop** (every 30s by default): Processes queued card/equipment image jobs

## Module Responsibilities

### `app/main.py`

- FastAPI app creation and lifespan management
- Background task orchestration (tick loop + event processor + art render loop)
- Player tick processing logic (encounter → card → dex → rarity score → push)

### `app/models/`

- SQLAlchemy 2 typed ORM models
- `Player`: Core player entity with equipped camera/lens/clothing/backpack, durable unlocked-equipment state, supply bonus fields, and currency (storage in MB; starter defaults: 512 MB storage card, 8 GB hard drive)
- `PlayerSkill`: 7 skill types with level and XP
- `PlayerCardStack`: Stacked card inventory (4-tuple key) with first/last obtained timestamps plus persisted `rarity_score` for leaderboard/inventory sorting
- `PlayerBirdDexEntry`: Collection tracking per bird
- `PendingEvent`: Scheduled events for the min-heap
- `CardArtAsset` / `CardArtRenderJob`: AI card-image pipeline tracking
- `EquipmentArtAsset` / `EquipmentArtRenderJob`: AI equipment-image pipeline tracking

### `app/services/`

- `game_data.py`: Loads static JSON data into typed dataclasses, including equipment and shop category definitions
- `game_actions.py`: Shared game business logic (travel, shoot, return, sell, dex, inventory, shop, rankings, sync) used by both HTTP routes and WebSocket handler; handles starter/backpack normalization, home food refill semantics, backpack capacity summary, leaderboard aggregation, and storage-card / hard-drive upgrade semantics
- `encounter.py`: Core settlement math (weights, approach, shot, rarity, card rarity score, file sizes 1–200 MB based on final photo quality only)
- `event_scheduler.py`: Min-heap scheduler for timed events
- `tick_state.py`: Shared global tick clock so clients can render an accurate countdown to the next minute settlement
- `ws_manager.py`: WebSocket connection registry and push
- `card_art.py`: Async card art generation via Doubao Seedream API
- `equipment_art.py`: Async equipment art generation via Doubao Seedream API

### `app/routers/`

- `auth.py`: Registration and login (SHA-256 prehash + `bcrypt`, with legacy `bcrypt` verification fallback)
- `game.py`: Thin HTTP wrappers around `game_actions` (kept for debugging; primary game communication is WebSocket)
- `ws.py`: WebSocket endpoint — handles both server pushes and client-initiated action requests via `{action, data, req_id}` protocol, with per-action debug traces removed to keep runtime logs quiet

### `app/logging_config.py`

- Structured logging: RotatingFileHandler for info/warning/error in `backend/logs/`
- SQLAlchemy and aiosqlite suppressed to WARNING; engine echo disabled even in debug mode
- Card art (`app.services.card_art`) logs at INFO to surface lifecycle events without debug noise

### `app/database.py`

- Session factory plus lightweight additive SQLite schema migration for newly introduced columns on startup

## Type Safety

pyright is configured at `strict` level. All shared boundary functions
have explicit return types. WebSocket payloads use typed dicts.

## WebSocket Protocol

Client sends: `{"action": "travel", "data": {"location_id": "..."}, "req_id": "uuid"}`
Server responds: `{"type": "action_result", "action": "travel", "req_id": "uuid", "data": {...}, "player": {...}}`
State-changing actions (travel, shoot_nearby, return_home, sell_cards, purchase_item, sync) include a fresh `player` dict.
Read-only actions include `get_inventory`, `get_dex`, `get_regions`, `get_shop`, and `get_rankings`.
`tick_result` pushes include `occurred_at`, `next_tick_at`, storage usage, and backpack-capacity summary so the frontend can render minute-precision timestamps, a live countdown bar, and current supply state.
`travel_arrived` and `returned_home` pushes also include `next_tick_at` so the countdown stays aligned across travel/return transitions.
Action responses are sent directly on the handler's websocket (not via ws_manager) to ensure
request/response correlation survives reconnects. `ws_manager.disconnect()` is identity-aware—
only the matching websocket can remove itself from the registry.

## AI Image Pipeline

- Card art and equipment art generation both use the Doubao Seedream API (async via httpx)
- `CardArtAsset` / `EquipmentArtAsset` track per-image render status (preparing/ready/failed); no URL stored in DB
- Render jobs are queued separately for cards and equipment, then processed by the shared `art_render_loop`
- Images are requested from the provider at a large compatible size, then downscaled with Pillow to 600x400 PNG before saving
- Missing on-disk assets are auto-queued for regeneration during inventory/shop reads and the render loop
- Generated images are saved to `data/birds/{bird_id}/{behavior_id}-{template}.png` and `data/equipment/{equipment_id}.png`
- Served via `/data/` static mount; URLs are derived from path convention, not DB
- On completion, `art_ready` and `equipment_art_ready` WebSocket messages are broadcast to connected players
- Image generation is fully decoupled from card drops, dex unlocks, and shop browsing
