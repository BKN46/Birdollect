/** Zustand store for player state management */

import { create } from 'zustand'
import type { Player, TickResultData, CardStack, Toast } from '../types'

interface PlayerState {
  player: Player | null
  recentTicks: TickResultData[]
  cardStacks: CardStack[]
  isConnected: boolean
  toasts: Toast[]

  setPlayer: (player: Player | null) => void
  updatePlayer: (updates: Partial<Player>) => void
  addTickResult: (tick: TickResultData) => void
  setConnected: (connected: boolean) => void
  setCardStacks: (stacks: CardStack[]) => void
  updateCardArt: (assetKey: string, imageUrl: string) => void
  addToast: (message: string, type?: Toast['type']) => void
  removeToast: (id: string) => void
}

export const usePlayerStore = create<PlayerState>((set) => ({
  player: null,
  recentTicks: [],
  cardStacks: [],
  isConnected: false,
  toasts: [],

  setPlayer: (player) => set({ player }),

  updatePlayer: (updates) =>
    set((state) => ({
      player: state.player ? { ...state.player, ...updates } : null,
    })),

  addTickResult: (tick) =>
    set((state) => ({
      recentTicks: [tick, ...state.recentTicks].slice(0, 20), // Keep last 20 ticks
    })),

  setConnected: (connected) => set({ isConnected: connected }),

  setCardStacks: (stacks) => set({ cardStacks: stacks }),

  updateCardArt: (assetKey, imageUrl) =>
    set((state) => ({
      cardStacks: state.cardStacks.map((stack) => {
        const key = `${stack.bird_id}-${stack.behavior_id}-${stack.template_number}`
        if (key === assetKey) {
          return { ...stack, image_url: imageUrl, image_status: 'ready' as const }
        }
        return stack
      }),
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
