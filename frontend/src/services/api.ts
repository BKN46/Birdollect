/** API service for backend communication.
 *
 * Auth endpoints use HTTP; all game actions route through WebSocket.
 */

import type { AdminData, CardStack, DexData, HomeData, Player, RankingsData, RewardEvent, ShopData, TravelOptionData } from '../types'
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
  travel: (location_id: string, travel_mode: 'standard' | 'train' | 'plane' = 'standard') =>
    wsRequest<{ message: string; destination: string; travel_minutes: number; travel_mode: string; ticket_price: number }>('travel', {
      location_id,
      travel_mode,
    }),

  shootNearby: () =>
    wsRequest<{ message: string }>('shoot_nearby'),

  returnHome: () =>
    wsRequest<{ message: string }>('return_home'),

  getHomeData: () =>
    wsRequest<HomeData>('get_home_data'),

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
        cross_region: boolean
        travel_options: TravelOptionData[]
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
      reward_events: RewardEvent[]
    }>('sell_cards', { card_stack_ids, quantities }),

  toggleCardLock: (stack_id: number, is_locked: boolean) =>
    wsRequest<{
      message: string
      stack_id: number
      is_locked: boolean
    }>('toggle_card_lock', { stack_id, is_locked }),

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

  setBatteryLoadout: (battery_loadout: number) =>
    wsRequest<{ message: string; battery_loadout: number }>('set_battery_loadout', { battery_loadout }),

  sellItem: (item_id: string) =>
    wsRequest<{ message: string; item_id: string; sell_price: number }>('sell_item', { item_id }),

  reportBirdArtIssue: (
    bird_id: string,
    behavior_id: string,
    template_number: number,
    issue_type: string,
    description: string,
  ) =>
    wsRequest<{ message: string; asset_key: string; bird_id: string; prompt_hint: string; traits_saved: number }>('report_bird_art_issue', {
      bird_id,
      behavior_id,
      template_number,
      issue_type,
      description,
    }),

  getAdminData: () =>
    wsRequest<AdminData>('get_admin_data'),

  adminAdjustMoney: (delta: number) =>
    wsRequest<{ message: string; delta: number; money: number }>('admin_adjust_money', { delta }),

  adminAddCard: (
    bird_id: string,
    behavior_id: string,
    template_number: number,
    card_rarity: string,
    quantity: number,
    obtained_at: string | null,
  ) =>
    wsRequest<{ message: string; cards_added: number; stack_id: number }>('admin_add_card', {
      bird_id,
      behavior_id,
      template_number,
      card_rarity,
      quantity,
      obtained_at,
    }),

  adminRemoveCard: (stack_id: number, quantity: number) =>
    wsRequest<{ message: string; cards_removed: number; storage_freed: number }>('admin_remove_card', {
      stack_id,
      quantity,
    }),

  adminRegenerateCardArt: (
    bird_id: string,
    behavior_id: string,
    template_number: number,
    prompt: string,
  ) =>
    wsRequest<{ message: string; asset_key: string }>('admin_regenerate_card_art', {
      bird_id,
      behavior_id,
      template_number,
      prompt,
    }),

  adminRegenerateEquipmentArt: (equipment_id: string, prompt: string) =>
    wsRequest<{ message: string; equipment_id: string }>('admin_regenerate_equipment_art', {
      equipment_id,
      prompt,
    }),
}
