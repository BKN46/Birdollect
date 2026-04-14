# Birdollect Frontend Architecture

## Overview

React 19 SPA with Zustand state management, built with Vite.
Mobile-first responsive design with warm, paper-like visual theme.

## Module Responsibilities

### `src/stores/playerStore.ts`

- Zustand store for player state, recent tick results, connection status, toast notifications, and route-persistent inventory/dex/shop caches
- Updated by API responses and WebSocket messages
- `art_ready` / `equipment_art_ready` patch cached card and equipment image URLs in place so revisiting pages does not refetch to see fresh art
- Toast system: `addToast(message, type)` with 3s auto-remove

### `src/services/`

- `api.ts`: Auth endpoints use HTTP; all game actions route through `wsRequest()` over WebSocket, including inventory selling, leaderboard reads, and shop purchases
- `websocket.ts`: WebSocket client with request/response protocol (`wsRequest<T>(action, data)`), exponential-backoff reconnect (1s→30s), heartbeat, auto-sync on (re)connect, session persistence via localStorage, live tick-clock alignment from `next_tick_at`, and shared cache patching for newly ready card/equipment art
- Vite dev server proxies `/api`, `/ws`, and `/data` to the backend so card art loads correctly during local development

### `src/pages/`

- `LoginPage`: Registration and login with region selection
- `HomePage`: Current status, supplies, equipment, tick result feed with minute-precision event timestamps
- `RankingsPage`: Global leaderboard with composite ranking score, skill totals, likes, wealth, collection ratio, and highest-rated card
- `RegionsPage`: Hierarchical region→location browser with cross-region travel indicators
- `InventoryPage`: Card stack management with compact hard-drive header, search/filter/sort controls (bird/action/rarity/time/score), click-to-select batch selling, image-only large-preview interaction, visible card rarity scores, and a scaled dense card grid backed by store cache
- `DexPage`: Bird collection progress with search/filter/sort controls, plus a clickable species detail modal with behavior sections, owned card thumbnails, rarity-score display, large-image preview, and explicit discovered-but-unowned states after selling
- `ShopPage` (EquipmentPage): Dual-tab view — equipped item names and thumbnails plus a data-driven shop fed by backend shop categories, including backpack gear, persistent equipment ownership, direct gear switching, live backpack remaining/total capacity summary, staged hard-drive upgrades, and real-time equipment-art refresh from `equipment_art_ready`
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

- `Layout.tsx` keeps the top bar fixed at the viewport top and renders the next-tick countdown as a circular progress ring beside the logo using `player.next_tick_at` plus WebSocket push updates
