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
│       ├── main.py              # FastAPI entry point, lifespan, tick loop
│       ├── config.py            # Pydantic settings
│       ├── database.py          # Async SQLAlchemy engine & sessions
│       ├── models/
│       │   ├── base.py          # SQLAlchemy declarative base
│       │   ├── player.py        # Player, PlayerSkill, PlayerCardStack, PlayerBirdDexEntry
│       │   └── events.py        # PendingEvent, card/equipment art asset + render-job models
│       ├── services/
│       │   ├── game_data.py     # Static JSON data loader (birds, regions, equipment...)
│       │   ├── encounter.py     # Per-minute tick settlement engine
│       │   ├── event_scheduler.py # Min-heap event scheduler
│       │   ├── tick_state.py    # Shared next-tick clock for frontend countdowns
│       │   ├── ws_manager.py    # WebSocket connection manager
│       │   ├── card_art.py      # Doubao Seedream card art generation service
│       │   └── equipment_art.py # Doubao Seedream equipment art generation service
│       └── routers/
│           ├── auth.py          # Register / Login endpoints
│           ├── game.py          # Travel, shoot, return, sell, dex, regions
│           └── ws.py            # WebSocket endpoint
├── frontend/
│   ├── package.json
│   ├── tsconfig.json
│   ├── vite.config.ts
│   ├── index.html
│   └── src/
│       ├── main.tsx             # React entry point
│       ├── App.tsx              # Router & auth gate
│       ├── types/index.ts       # TypeScript type definitions
│       ├── stores/playerStore.ts # Zustand player state
│       ├── services/
│       │   ├── api.ts           # HTTP API client
│       │   └── websocket.ts     # WebSocket client with auto-reconnect
│       ├── components/
│       │   ├── Layout.tsx       # App shell with top bar & bottom nav
│       │   └── Layout.css
│       ├── pages/
│       │   ├── LoginPage.tsx    # Auth page
│       │   ├── HomePage.tsx     # Shooting status & tick results
│       │   ├── RegionsPage.tsx  # Region & location browser
│       │   ├── InventoryPage.tsx # Card inventory
│       │   ├── DexPage.tsx      # Bird collection progress
│       │   ├── ShopPage.tsx     # Equipment & supply shop
│       │   ├── RankingsPage.tsx # Global player leaderboard
│       │   └── SkillsPage.tsx   # Skill progression
│       └── styles/
│           └── global.css       # Design system & theme
└── data/
    ├── birds.json               # 230 bird species
    ├── regions.json             # 7 regions with locations
    ├── behaviors.json           # 8 behavior types
    ├── equipment.json           # Cameras, lenses, clothing, backpacks, storage-card/hard-drive upgrades, supplies
    ├── card_rarities.json       # 5 card rarity tiers
    ├── skills.json              # 7 skill definitions
    └── shop.json                # Shop categories, including backpacks
```

## Tech Stack

- **Backend**: Python 3.12+ / FastAPI / SQLAlchemy 2 (async) / SQLite
- **Frontend**: React 19 / TypeScript / Zustand / Vite
- **Communication**: HTTP REST + WebSocket (per-minute tick push)
- **Type Safety**: pyright strict (backend), TypeScript strict (frontend)

## Core Loop

1. Player registers → selects home region → gets starter equipment
2. Player shoots nearby with the home bird pool or travels to a location; both modes consume supplies while shooting
3. Every 60 seconds, the tick loop settles encounters for all shooting players
4. Tick results are pushed via WebSocket with encounter details plus the next global tick timestamp for the header countdown bar
5. Cards are created, dex is updated, skills gain XP
6. When supplies run out, players away from home schedule a return event and nearby shooters snap back home immediately
7. At home, player manages inventory: sell, archive, switch unlocked equipment, buy upgrades

## Key Design Decisions

- **Dual rarity system**: Bird gameplay rarity (encounter difficulty) is separate from card rarity (photo quality)
- **Card rarity score**: Each captured stack also stores a composite score derived from configured card-rarity distribution, bird gameplay rarity, IUCN rarity, behavior rarity, and camera quality for use in inventory sorting and rankings
- **Home nearby shooting**: Uses the same supply pool as expeditions, but skips travel time and keeps a simpler home-region bird pool
- **Min-heap event scheduler**: Efficient processing of travel, return, and timed events
- **Async AI art pipeline**: Card art and equipment art generation are decoupled from gameplay; UI can render placeholders while assets prepare
- **Doubao Seedream integration**: AI images are generated via Doubao API and served from static path conventions under `data/birds/` and `data/equipment/`
- **Stacking by 4-tuple**: bird_id + behavior_id + template_number + card_rarity
- **Dex vs inventory separation**: Selling card stacks never removes discovered bird/behavior/template progress from the dex
