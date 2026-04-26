/** Zustand store for player state management */

import { create } from 'zustand'
import { createClientId } from '../types'
import type { Player, ShootingProfile, TickResultData, CardStack, DexData, ShopCategoryData, Toast } from '../types'

const SESSION_STORAGE_KEY = 'birdollect_session'

type PlayerWithOptionalShootingProfile = Omit<Player, 'shooting_profile'> & {
  shooting_profile?: Partial<ShootingProfile>
  battery_loadout?: number
}

function normalizePlayer(player: PlayerWithOptionalShootingProfile): Player {
  const shootingProfile = player.shooting_profile

  return {
    ...player,
    battery_loadout: typeof player.battery_loadout === 'number'
      ? player.battery_loadout
      : player.battery_max,
    shooting_profile: {
      attributes: Array.isArray(shootingProfile?.attributes) ? shootingProfile.attributes : [],
      rarity_distribution: Array.isArray(shootingProfile?.rarity_distribution)
        ? shootingProfile.rarity_distribution
        : [],
    },
  }
}

function persistPlayerSession(player: Player | null): void {
  if (typeof window === 'undefined') {
    return
  }

  if (!player) {
    window.localStorage.removeItem(SESSION_STORAGE_KEY)
    return
  }

  window.localStorage.setItem(SESSION_STORAGE_KEY, JSON.stringify({ player }))
}

interface PlayerState {
  player: Player | null
  recentTicks: TickResultData[]
  cardStacks: CardStack[]
  inventoryLoaded: boolean
  dexData: DexData | null
  dexLoaded: boolean
  shopCategories: ShopCategoryData[]
  shopLoaded: boolean
  isConnected: boolean
  reconnectPrompt: string | null
  toasts: Toast[]

  setPlayer: (player: Player | null) => void
  updatePlayer: (updates: Partial<Player>) => void
  addTickResult: (tick: TickResultData) => void
  setConnected: (connected: boolean) => void
  setCardStacks: (stacks: CardStack[]) => void
  setDexData: (dexData: DexData) => void
  setShopCategories: (categories: ShopCategoryData[]) => void
  invalidateInventoryCache: () => void
  invalidateDexCache: () => void
  invalidateShopCache: () => void
  setReconnectPrompt: (message: string | null) => void
  updateCardArt: (assetKey: string, imageUrl: string) => void
  updateCardLock: (stackId: number, isLocked: boolean) => void
  updateCardStory: (stackId: number, captureStory: string, captureStoryStatus: CardStack['capture_story_status']) => void
  updateEquipmentArt: (equipmentId: string, imageUrl: string) => void
  addToast: (message: string, type?: Toast['type']) => void
  removeToast: (id: string) => void
}

export const usePlayerStore = create<PlayerState>((set, get) => ({
  player: null,
  recentTicks: [],
  cardStacks: [],
  inventoryLoaded: false,
  dexData: null,
  dexLoaded: false,
  shopCategories: [],
  shopLoaded: false,
  isConnected: false,
  reconnectPrompt: null,
  toasts: [],

  setPlayer: (player) => {
    const normalizedPlayer = player ? normalizePlayer(player as PlayerWithOptionalShootingProfile) : null
    const previousPlayerId = get().player?.id ?? null
    const nextPlayerId = normalizedPlayer?.id ?? null

    persistPlayerSession(normalizedPlayer)

    if (previousPlayerId === nextPlayerId) {
      set({ player: normalizedPlayer })
      return
    }

    set({
      player: normalizedPlayer,
      recentTicks: [],
      cardStacks: [],
      inventoryLoaded: false,
      dexData: null,
      dexLoaded: false,
      shopCategories: [],
      shopLoaded: false,
      reconnectPrompt: null,
    })
  },

  updatePlayer: (updates) => {
    const currentPlayer = get().player
    const nextPlayer = currentPlayer
      ? normalizePlayer({ ...currentPlayer, ...updates } as PlayerWithOptionalShootingProfile)
      : null

    persistPlayerSession(nextPlayer)
    set({ player: nextPlayer })
  },

  addTickResult: (tick) =>
    set((state) => ({
      recentTicks: [tick, ...state.recentTicks].slice(0, 20), // Keep last 20 ticks
      inventoryLoaded: false,
      dexLoaded: false,
    })),

  setConnected: (connected) => set({ isConnected: connected }),

  setCardStacks: (stacks) => set({ cardStacks: stacks, inventoryLoaded: true }),

  setDexData: (dexData) => set({ dexData, dexLoaded: true }),

  setShopCategories: (shopCategories) => set({ shopCategories, shopLoaded: true }),

  invalidateInventoryCache: () => set({ inventoryLoaded: false }),

  invalidateDexCache: () => set({ dexLoaded: false }),

  invalidateShopCache: () => set({ shopLoaded: false }),

  setReconnectPrompt: (message) => set({ reconnectPrompt: message }),

  updateCardArt: (assetKey, imageUrl) =>
    set((state) => ({
      cardStacks: state.cardStacks.map((stack) => {
        const key = `${stack.bird_id}-${stack.behavior_id}-${stack.template_number}`
        if (key === assetKey) {
          return { ...stack, image_url: imageUrl, image_status: 'ready' as const }
        }
        return stack
      }),
      dexData: state.dexData
        ? {
            ...state.dexData,
            entries: state.dexData.entries.map((entry) => ({
              ...entry,
              behaviors: entry.behaviors.map((behavior) => ({
                ...behavior,
                cards: behavior.cards.map((card) => {
                  const key = `${entry.bird_id}-${behavior.behavior_id}-${card.template_number}`
                  if (key === assetKey) {
                    return { ...card, image_url: imageUrl, image_status: 'ready' as const }
                  }
                  return card
                }),
              })),
            })),
          }
        : null,
    })),

  updateCardLock: (stackId, isLocked) =>
    set((state) => ({
      cardStacks: state.cardStacks.map((stack) => (
        stack.id === stackId
          ? { ...stack, is_locked: isLocked }
          : stack
      )),
    })),

  updateCardStory: (stackId, captureStory, captureStoryStatus) =>
    set((state) => ({
      cardStacks: state.cardStacks.map((stack) => (
        stack.id === stackId
          ? { ...stack, capture_story: captureStory, capture_story_status: captureStoryStatus }
          : stack
      )),
    })),

  updateEquipmentArt: (equipmentId, imageUrl) =>
    set((state) => ({
      shopCategories: state.shopCategories.map((category) => ({
        ...category,
        items: category.items.map((item) => (
          item.id === equipmentId
            ? { ...item, image_url: imageUrl, image_status: 'ready' as const }
            : item
        )),
      })),
    })),

  addToast: (message, type = 'info') => {
    const id = createClientId()
    set((state) => ({
      toasts: [...state.toasts, { id, message, type }],
    }))
    setTimeout(() => {
      set((state) => ({
        toasts: state.toasts.filter((t) => t.id !== id),
      }))
    }, 3000)
  },

  removeToast: (id) =>
    set((state) => ({
      toasts: state.toasts.filter((t) => t.id !== id),
    })),
}))
