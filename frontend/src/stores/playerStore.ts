/** Zustand store for player state management */

import { create } from 'zustand'
import type { Player, TickResultData, CardStack, DexData, ShopCategoryData, Toast } from '../types'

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
  updateCardArt: (assetKey: string, imageUrl: string) => void
  updateEquipmentArt: (equipmentId: string, imageUrl: string) => void
  addToast: (message: string, type?: Toast['type']) => void
  removeToast: (id: string) => void
}

export const usePlayerStore = create<PlayerState>((set) => ({
  player: null,
  recentTicks: [],
  cardStacks: [],
  inventoryLoaded: false,
  dexData: null,
  dexLoaded: false,
  shopCategories: [],
  shopLoaded: false,
  isConnected: false,
  toasts: [],

  setPlayer: (player) =>
    set((state) => {
      const previousPlayerId = state.player?.id ?? null
      const nextPlayerId = player?.id ?? null
      if (previousPlayerId === nextPlayerId) {
        return { player }
      }

      return {
        player,
        recentTicks: [],
        cardStacks: [],
        inventoryLoaded: false,
        dexData: null,
        dexLoaded: false,
        shopCategories: [],
        shopLoaded: false,
      }
    }),

  updatePlayer: (updates) =>
    set((state) => ({
      player: state.player ? { ...state.player, ...updates } : null,
    })),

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
    const id = crypto.randomUUID()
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
