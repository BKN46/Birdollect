# Birdollect Frontend Architecture

## Overview

React 19 SPA with Zustand state management, built with Vite.
Mobile-first responsive design with warm, paper-like visual theme.

## Module Responsibilities

### `src/stores/playerStore.ts`
- Zustand store for player state, recent tick results, connection status, toast notifications
- Updated by API responses and WebSocket messages
- Toast system: `addToast(message, type)` with 3s auto-remove

### `src/services/`
- `api.ts`: Auth endpoints use HTTP; all game actions route through `wsRequest()` over WebSocket, including inventory selling and shop purchases
- `websocket.ts`: WebSocket client with request/response protocol (`wsRequest<T>(action, data)`), exponential-backoff reconnect (1s→30s), heartbeat, auto-sync on (re)connect, and session persistence via localStorage
- Vite dev server proxies `/api`, `/ws`, and `/data` to the backend so card art loads correctly during local development

### `src/pages/`
- `LoginPage`: Registration and login with region selection
- `HomePage`: Current status, supplies, equipment, tick result feed with minute-precision event timestamps
- `RegionsPage`: Hierarchical region→location browser with cross-region travel indicators
- `InventoryPage`: Card stack management with compact hard-drive header, search/filter/sort controls (bird/action/rarity/time), click-to-select batch selling, and a scaled dense card grid
- `DexPage`: Bird collection progress plus clickable species detail modal with behavior sections, owned card thumbnails, large-image preview, and explicit discovered-but-unowned states after selling
- `ShopPage` (EquipmentPage): Dual-tab view — equipped item names plus a data-driven shop fed by backend shop categories, including backpack gear, persistent equipment ownership, direct gear switching, and hard-drive upgrades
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
