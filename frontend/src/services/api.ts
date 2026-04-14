/** API service for backend communication.
 *
 * Auth endpoints use HTTP; all game actions route through WebSocket.
 */

import type { CardStack, DexData, Player, RankingsData, ShopData } from '../types'
import { wsRequest } from './websocket'

const API_BASE = '/api'

interface AuthResponse {
  message: string
  player: Player
}

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${url}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  if (!res.ok) {
    const error = await res.json().catch(() => ({ detail: 'Unknown error' }))
    throw new Error(error.detail || `HTTP ${res.status}`)
  }
  return res.json() as Promise<T>
}

export const api = {
  // Auth — HTTP
  register: (username: string, password: string, home_region: string) =>
    request<AuthResponse>('/auth/register', {
      method: 'POST',
      body: JSON.stringify({ username, password, home_region }),
    }),

  login: (username: string, password: string) =>
    request<AuthResponse>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    }),

  // Game actions — WebSocket
  travel: (location_id: string) =>
    wsRequest<{ message: string; destination: string; travel_minutes: number }>('travel', { location_id }),

  shootNearby: () =>
    wsRequest<{ message: string }>('shoot_nearby'),

  returnHome: () =>
    wsRequest<{ message: string }>('return_home'),

  getStatus: () =>
    wsRequest<{
      state: string
      location_id: string | null
      battery: number
      food: number
      storage_remaining: number
    }>('get_status'),

  getRegions: () =>
    wsRequest<Array<{
      id: string
      name: string
      name_cn: string
      is_starter: boolean
      locations: Array<{
        id: string
        name: string
        name_cn: string
        location_type: string
        travel_minutes: number
        scene_tags: string[]
      }>
    }>>('get_regions'),

  getDex: () =>
    wsRequest<DexData>('get_dex'),

  sellCards: (card_stack_ids: number[], quantities: number[]) =>
    wsRequest<{
      total_likes: number
      total_money: number
      cards_sold: number
      storage_freed: number
    }>('sell_cards', { card_stack_ids, quantities }),

  getInventory: () =>
    wsRequest<{
      stacks: CardStack[]
      hard_drive_used: number
      hard_drive_capacity: number
    }>('get_inventory'),

  getShop: () =>
    wsRequest<ShopData>('get_shop'),

  getRankings: () =>
    wsRequest<RankingsData>('get_rankings'),

  purchaseItem: (item_id: string) =>
    wsRequest<{ message: string; item_id: string }>('purchase_item', { item_id }),
}
