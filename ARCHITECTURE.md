# Birdollect! Architecture Overview

## Project Structure

```text
Birdollect/
├── design.md                    # Game design document
├── ARCHITECTURE.md              # This file
├── backend/
│   ├── pyproject.toml           # Python project config (pyright strict)
│   ├── requirements.txt         # Python dependencies
│   └── app/
│       ├── main.py              # FastAPI entry point, lifespan, tick loop, reward-event pushes
│       ├── config.py            # Pydantic settings
│       ├── database.py          # Async SQLAlchemy engine & sessions
│       ├── models/
│       │   ├── base.py          # SQLAlchemy declarative base
│       │   ├── player.py        # Player, skills/cards/dex, photo-capture history, achievement/daily-bird reward claim tables
│       │   └── events.py        # PendingEvent, card/equipment art asset + render-job models
│       ├── services/
│       │   ├── game_data.py     # Static JSON data loader (birds, regions, equipment...)
│       │   ├── encounter.py     # Per-minute tick settlement engine
│       │   ├── event_scheduler.py # Min-heap event scheduler
│       │   ├── tick_state.py    # Shared next-tick clock for frontend countdowns
│       │   ├── ws_manager.py    # WebSocket connection manager
│       │   ├── skills.py        # Shared skill XP / level-up helpers
│       │   ├── card_art.py      # Doubao Seedream card art generation service
│       │   ├── equipment_art.py # Doubao Seedream equipment art generation service
│       │   ├── llm_engine.py    # Generic OpenAI-compatible LLM client
│       │   ├── progression.py   # Daily bird, achievements, immutable capture history, daily top-card payloads
│       │   └── bird_art_reports.py # Bird-art correction workflow and info.json updates
│       └── routers/
│           ├── auth.py          # Register / Login endpoints
│           ├── game.py          # Travel, shoot, return, sell, dex, regions, home-data reads
│           └── ws.py            # WebSocket endpoint, including home/regions/rankings reads and admin-only testing actions
├── frontend/
│   ├── package.json
│   ├── tsconfig.json
│   ├── vite.config.ts
│   ├── index.html
│   └── src/
│       ├── main.tsx             # React entry point
│       ├── App.tsx              # Router, auth gate, and login-notice launcher
│       ├── types/index.ts       # Shared TypeScript contracts for player, home, travel, rankings, and reward payloads
│       ├── stores/playerStore.ts # Zustand player state
│       ├── services/
│       │   ├── api.ts           # HTTP API client
│       │   └── websocket.ts     # WebSocket client with auto-reconnect, request dedupe, and tick reward toasts
│       ├── components/
│       │   ├── Layout.tsx       # App shell with top bar & bottom nav
│       │   ├── Layout.css
│       │   ├── BirdArtIssueDialog.tsx # Reusable bird-art report form
│       │   ├── BirdArtIssueDialog.css
│       │   ├── LoginNoticeDialog.tsx # Login-time notice modal loaded from static/tmp manifest
│       │   └── LoginNoticeDialog.css
│       ├── pages/
│       │   ├── LoginPage.tsx    # Auth page
│       │   ├── HomePage.tsx     # Shooting status, daily bird, and tick results
│       │   ├── HelpPage.tsx     # Gameplay help and BKN-only admin tools
│       │   ├── RegionsPage.tsx  # Region browser with multi-mode travel options
│       │   ├── InventoryPage.tsx # Card inventory
│       │   ├── DexPage.tsx      # Bird collection progress + achievements tab
│       │   ├── ShopPage.tsx     # Equipment, shop, and embedded skills tabs
│       │   ├── RankingsPage.tsx # Global player leaderboard plus today's top-five cards
│       │   └── SkillsPage.tsx   # Skill progression
│       └── styles/
│           └── global.css       # Design system & theme
└── data/
    ├── achievements.json       # Achievement definitions and one-time money rewards
    ├── birds.json               # 230 bird species with taxonomy metadata and encyclopedia links
    ├── regions.json             # 7 regions with locations
    ├── behaviors.json           # 8 behavior types
    ├── equipment.json           # Cameras, lenses, clothing, backpacks, vehicles, storage-card/hard-drive upgrades, supplies
    ├── card_rarities.json       # 5 card rarity tiers
    ├── skills.json              # 7 skill definitions
    ├── shop.json                # Shop categories, including backpacks and vehicles
    └── birds/{bird_id}/info.json # Optional AI-correction prompt guidance per bird
```

## Tech Stack

- **Backend**: Python 3.12+ / FastAPI / SQLAlchemy 2 (async) / SQLite
- **Frontend**: React 19 / TypeScript / Zustand / Vite
- **Communication**: HTTP REST + WebSocket (per-minute tick push)
- **Type Safety**: pyright strict (backend), TypeScript strict (frontend)

## Core Loop

1. Player registers → selects home region → gets starter equipment
2. Player shoots nearby with the home bird pool or travels to a location via standard/train/plane; standard travel can be accelerated by equipped vehicles, and all modes consume supplies while shooting
3. Every 60 seconds, the tick loop settles encounters for all shooting players
4. Tick results are pushed via WebSocket with encounter details, reward events, a refreshed player snapshot, and the next global tick timestamp for the header countdown bar
5. Cards are created, immutable photo-capture history is recorded, dex is updated, and daily-bird / achievement rewards can auto-award
6. When supplies run out, shooting ends immediately and players snap back home for packing; only the outbound leg remains a timed travel event
7. At home, player manages inventory: sell, archive, switch unlocked equipment, buy upgrades

## Key Design Decisions

- **Dual rarity system**: Bird gameplay rarity (encounter difficulty) is separate from card rarity (photo quality)
- **Card rarity score**: Each captured stack also stores a composite score derived from configured card-rarity distribution, bird gameplay rarity, IUCN rarity, behavior rarity, and camera quality for use in inventory sorting and rankings
- **Home nearby shooting**: Uses the same supply pool as expeditions, but skips travel time and keeps a simpler home-region bird pool
- **Derived carry-weight model**: Backpacks define carry-capacity, cameras/lenses and carried supplies contribute weight, and high load increases food drain while shooting; bought food can temporarily exceed the nominal cap until consumed or reset at home
- **Min-heap event scheduler**: Efficient processing of outbound travel and other timed events; returning home after a shoot resolves immediately instead of scheduling a second travel leg
- **Async AI card pipeline**: Card art, equipment art, and gold-and-above card descriptions are decoupled from gameplay; UI can render placeholders while generated assets or prose prepare
- **Doubao Seedream integration**: AI images are generated via Doubao API and served from static path conventions under `data/birds/` and `data/equipment/`
- **Player-corrected prompt memory**: Bird-art issue reports can persist per-bird prompt guidance under `data/birds/{bird_id}/info.json`, which future art generations reuse
- **Stacking by 4-tuple**: bird_id + behavior_id + template_number + card_rarity
- **Dex vs inventory separation**: Selling card stacks never removes discovered bird/behavior/template progress from the dex
- **Deterministic daily bird**: A global daily species is chosen from common LC birds present in all four starter regions; the first capture each UTC day grants 50 money
- **One-time achievement grants**: Achievement completion pays fixed money rewards (currently 10-2000) and surfaces `reward_events` through tick, sell, and home-sync flows
- **Layered travel speedups**: Regions expose player-specific travel options; equipped vehicles speed up only `standard` travel, train is 3x speed, plane is 5x speed, plane is disabled within the home region, and ticket prices derive from original distance plus cross-region weighting
- **Daily top-card spotlight**: Rankings include today's top five captured cards ordered by rarity score, breaking ties by later capture time
