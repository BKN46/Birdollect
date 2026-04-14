# Birdollect Backend Architecture

## Overview

The backend is a FastAPI application with async SQLAlchemy 2 and SQLite.
It runs two background loops:

1. **Tick Loop** (every 60s): Processes shooting settlements for all active players
2. **Event Processor** (every 10s): Handles due events from the min-heap scheduler

## Module Responsibilities

### `app/main.py`
- FastAPI app creation and lifespan management
- Background task orchestration (tick loop + event processor)
- Player tick processing logic (encounter → card → dex → push)

### `app/models/`
- SQLAlchemy 2 typed ORM models
- `Player`: Core player entity with equipped camera/lens/clothing/backpack, durable unlocked-equipment state, supply bonus fields, and currency (storage in MB; defaults: 64 GB = 65536 MB)
- `PlayerSkill`: 7 skill types with level and XP
- `PlayerCardStack`: Stacked card inventory (4-tuple key) with first/last obtained timestamps for warehouse sorting
- `PlayerBirdDexEntry`: Collection tracking per bird
- `PendingEvent`: Scheduled events for the min-heap
- `CardArtAsset` / `CardArtRenderJob`: AI image pipeline tracking

### `app/services/`
- `game_data.py`: Loads static JSON data into typed dataclasses, including equipment and shop category definitions
- `game_actions.py`: Shared game business logic (travel, shoot, return, sell, dex, inventory, shop, sync) used by both HTTP routes and WebSocket handler; handles starter/backpack normalization, home food refill semantics, shop-side equipment switching, and raises `GameActionError` on validation failures
- `encounter.py`: Core settlement math (weights, approach, shot, rarity, file sizes 1–200 MB)
- `event_scheduler.py`: Min-heap scheduler for timed events
- `ws_manager.py`: WebSocket connection registry and push
- `card_art.py`: Async card art generation via Doubao Seedream API

### `app/routers/`
- `auth.py`: Registration and login (SHA-256 prehash + `bcrypt`, with legacy `bcrypt` verification fallback)
- `game.py`: Thin HTTP wrappers around `game_actions` (kept for debugging; primary game communication is WebSocket)
- `ws.py`: WebSocket endpoint — handles both server pushes and client-initiated action requests via `{action, data, req_id}` protocol

### `app/logging_config.py`
- Structured logging: RotatingFileHandler per level (debug/info/warning/error) in `backend/logs/`
- SQLAlchemy engine/pool suppressed to WARNING
- Card art (`app.services.card_art`) at DEBUG for AI render monitoring

### `app/database.py`
- Session factory plus lightweight additive SQLite schema migration for newly introduced columns on startup

## Type Safety

pyright is configured at `strict` level. All shared boundary functions
have explicit return types. WebSocket payloads use typed dicts.

## WebSocket Protocol

Client sends: `{"action": "travel", "data": {"location_id": "..."}, "req_id": "uuid"}`
Server responds: `{"type": "action_result", "action": "travel", "req_id": "uuid", "data": {...}, "player": {...}}`
State-changing actions (travel, shoot_nearby, return_home, sell_cards, purchase_item, sync) include a fresh `player` dict.
Read-only actions include `get_inventory`, `get_dex`, `get_regions`, and `get_shop`.
`tick_result` pushes include `occurred_at` so the frontend can render minute-precision timestamps.
`returned_home` pushes also include refilled battery/food values so the frontend stays aligned with server-side home refill rules.
Action responses are sent directly on the handler's websocket (not via ws_manager) to ensure
request/response correlation survives reconnects. `ws_manager.disconnect()` is identity-aware—
only the matching websocket can remove itself from the registry.

## AI Image Pipeline

- Card art generation uses the Doubao Seedream API (async via httpx)
- `CardArtAsset` tracks per-template render status (preparing/ready/failed); no URL stored
- `CardArtRenderJob` queues and tracks individual render requests
- Background `art_render_loop` polls for queued jobs every 30s (configurable)
- Images are requested from the provider at a large compatible size, then downscaled with Pillow to 600x400 PNG before saving
- If a DB asset exists but `data/birds/...` is missing, the backend auto-queues regeneration on inventory read and during the render loop
- Generated images saved to `data/birds/{bird_id}/{behavior_id}-{template}.png`
- Served via `/data/` static mount; URL derived from path convention, not DB
- On completion, `art_ready` WebSocket message broadcast to all connected players
- Image generation is fully decoupled from card drops and dex unlocks
