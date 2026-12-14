# Birdollect Frontend Architecture

## Overview

React 19 SPA with Zustand state management, built with Vite.
Mobile-first responsive design with warm, paper-like visual theme.

## Module Responsibilities

### `src/stores/playerStore.ts`

- Zustand store for player state, recent tick results, connection status, manual reconnect prompts, toast notifications, and route-persistent inventory/dex/shop caches
- Updated by API responses and WebSocket messages
- `art_ready` / `equipment_art_ready` / `card_story_ready` patch cached card art, equipment art, and high-rarity card prose in place so revisiting pages does not refetch to see fresh content
- Toast system: `addToast(message, type)` with 3s auto-remove

### `src/types/index.ts`

- Shared frontend contracts for player snapshots, WebSocket payloads, and page-level API data
- Player snapshots now include `vehicle_id` plus `current_location_name`, and `food_current` may temporarily exceed `food_max` so UI can render overcap food correctly
- Player snapshots also include persisted `battery_loadout` so the shop can edit next-departure battery packing without mutating the currently charged-at-home value
- Inventory stack payloads include `capture_location_name` for the inventory lightbox
- Includes `RewardEvent`, `HomeData`, `DailyBirdData` (now including terrain labels and starter-location hints), `AchievementProgressData`, `TravelOptionData`, `TodayTopCardEntry`, and inventory-only high-rarity `capture_story` state used by home, regions, rankings, and sell/tick reward flows

### `src/services/`

- `api.ts`: Auth endpoints use HTTP; all game actions route through `wsRequest()` over WebSocket, including `get_home_data`, travel with `travel_mode`, player-aware region reads with `travel_options`, leaderboard reads with `today_top_cards`, inventory selling with `reward_events`, persisted inventory lock toggles via `toggle_card_lock`, shop purchases plus half-price gear resale via `sell_item`, battery departure-loadout updates via `set_battery_loadout`, and bird-art issue reports
- `websocket.ts`: WebSocket client with request/response protocol (`wsRequest<T>(action, data)`), exponential-backoff reconnect (1s→30s), heartbeat, auto-sync on (re)connect, in-flight deduplication for identical read-only `get_*` requests including `get_home_data` so StrictMode does not double-send them during development, session persistence via localStorage, duplicate-session prompts that refuse automatic takeover unless the user clicks manual reconnect, reward toasts for `tick_result.reward_events`, and shared cache patching for newly ready card/equipment art, gold-and-above card descriptions, plus background travel/return player refreshes
- Vite dev server proxies `/api`, `/ws`, and `/data` to the backend so card art loads correctly during local development

### `src/components/`

- `Layout`: App shell with fixed header, countdown ring, and bottom navigation
- `BirdArtIssueDialog`: Reusable body-portal report form used by inventory and dex flows to choose a generated image, classify the problem, and submit it for backend correction/regeneration without inheriting parent modal clipping
- `LoginNoticeDialog`: Login-time announcement modal that loads the tracked shutdown notice from `frontend/static/tmp/notices.json` at `/tmp/notices.json`, supports accompanying images, and persists per-notice "don't show again" dismissals in localStorage

### `src/pages/`

- `LoginPage`: Registration and login with region selection
- `HomePage`: Current status, timed outbound-travel ETA progress, explicit destination / current shooting-location labels, supplies, carry-weight / load-pressure display, a two-layer food bar that shows overcap purchased food as an extra yellow strip above the normal track, deterministic daily-bird panel with habitat / starter-location hints, tick result feed with minute-precision event timestamps, instant return-home controls, home-data reward toasts, and the in-card entry to the regions browser
- `HelpPage`: Gameplay reference for loop/rarity/IUCN/equipment/skills, plus a BKN-only admin panel for money tweaks, direct card add/remove, and manual art regeneration requests
- `RankingsPage`: Global leaderboard with a composite ranking plus switchable single-metric boards for skill totals, likes, wealth, collection ratio, and highest-rated card, plus a today's top-five high-score card section that refreshes on an interval
- `RegionsPage`: Hierarchical region→location browser with cross-region travel indicators, multi-mode travel options (`standard` / `train` / `plane`), vehicle-adjusted standard travel times, ticket pricing hints, and messaging that return-home cleanup is instant
- `InventoryPage`: Card stack management with compact hard-drive header, collapsible filter/sort toolbar, localStorage-persisted sort/filter preferences, search/filter/sort controls (bird/action/card-rarity/taxonomy/time/score plus threshold-based score filtering), click-to-select batch selling with a default keep-one rule for duplicate stacks and bulk-select protection that skips the current highest-score card, per-stack lock protection that hides locked stacks from bulk-sell selection and can be toggled directly from the lightbox, a `NEW` badge on stacks that represent the species' first-ever discovery, image-only large-preview interaction, bird-name copy shortcut, bird-art issue report entry, visible card rarity scores plus bird gameplay-rarity labels, taxonomy metadata / encyclopedia links and capture-location labels in the lightbox, async-generated gold-and-above capture descriptions in the lightbox meta area, achievement reward toasts on sell responses, and a scaled dense card grid backed by store cache
- `DexPage`: Two-tab collection hub with a bird dex tab and an achievements tab; the dex tab keeps localStorage-persisted search/filter/sort preferences (including gameplay-rarity and taxonomy filters), species detail modal, owned card thumbnails, rarity-score display, taxonomy metadata / encyclopedia links, large-image preview, bird-name copy shortcut, selectable bird-art issue reporting for any ready card under the current species, and explicit discovered-but-unowned states after selling, while the achievements tab reads `get_home_data` progress and renders one-time reward milestones
- `ShopPage` (EquipmentPage): Triple-tab view — equipped item names and thumbnails, backend-derived current shooting-attribute / probability breakdowns plus live card-rarity odds under the My Equipment tab, embedded skills progression, and a data-driven shop fed by backend shop categories, including first-level gear vs. supplies/storage browsing, second-level subcategory switching, a battery loadout slider in the field-supplies shelf, backpack gear, vehicle gear, persistent equipment ownership, direct gear switching, half-price resale for owned unequipped non-starter gear via a confirmation modal, live carry-weight / capacity summary plus food-drain pressure, staged hard-drive upgrades, and real-time equipment-art refresh from `equipment_art_ready`
- `SkillsPage`: 7 skill progression display

### `src/styles/global.css`

- Design system with CSS custom properties
- Custom font: `BirdollectFont` loaded from `/cwyjkas.ttf` (served via `static/` publicDir)
- Warm cream/moss/brown palette
- Bird SVG pattern background: dual-layer small bird silhouettes with visible opposing drift animations via `body::before` and `body::after`
- Card rarity border styles
- Responsive utilities

## Visual Design

- Primary: cream (#FFF8E7), moss green (#7A9E7E), light brown (#B8956A)
- Paper-like backgrounds with subtle shadows
- Rounded corners, gentle animations
- Mobile-first with centered desktop layout
- Icons: Phosphor Bold Icons (`@phosphor-icons/react`) — no emoji

## Layout Notes

- `Layout.tsx` keeps the top bar fixed at the viewport top, renders the next-tick countdown as a circular progress ring beside the logo using `player.next_tick_at` plus WebSocket push updates, shows a persistent manual-reconnect banner when the account is taken over elsewhere, and reserves bottom-nav slots for core destinations while regions/skills now live inside home/equipment flows
