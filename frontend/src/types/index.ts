/** Player-related TypeScript types */

export interface PlayerSkillData {
  level: number
  experience: number
}

export interface Player {
  id: number
  username: string
  home_region: string
  current_state: 'home' | 'traveling' | 'shooting' | 'returning'
  current_location_id: string | null
  likes: number
  money: number
  camera_id: string | null
  lens_id: string | null
  clothing_id: string | null
  backpack_id: string | null
  owned_equipment: string[]
  storage_card_capacity: number
  storage_card_used: number
  battery_max: number
  battery_current: number
  food_max: number
  food_current: number
  backpack_capacity_remaining: number
  backpack_capacity_total: number
  hard_drive_capacity: number
  hard_drive_used: number
  last_tick_at: string
  next_tick_at: string
  skills: Record<string, PlayerSkillData>
}

export interface EncounterData {
  bird_name: string
  behavior: string
  approached: boolean
  shot_success: boolean
  card_rarity: string | null
  display_name: string | null
  likes: number
  money: number
  is_group: boolean
  flavor_text: string
}

export interface TickResultData {
  encounters: EncounterData[]
  summary: string
  occurred_at: string
  next_tick_at: string
  total_likes: number
  total_money: number
  battery: number
  food: number
  storage_card_used: number
  storage_remaining: number
  backpack_capacity_remaining: number
  backpack_capacity_total: number
  should_return: boolean
}

export interface WsMessage {
  type: 'tick_result' | 'travel_arrived' | 'returned_home' | 'art_ready' | 'equipment_art_ready' | 'pong' | 'action_result' | 'action_error'
  data?: unknown
  action?: string
  req_id?: string
  player?: Player
  error?: string
}

export interface Toast {
  id: string
  message: string
  type: 'info' | 'success' | 'error'
}

export interface CardStack {
  id: number
  bird_id: string
  bird_name_cn: string
  behavior_id: string
  behavior_name_cn: string
  template_number: number
  card_rarity: string
  display_name: string
  iucn_level: string
  region_id: string
  quality: number
  rarity_score: number
  like_value: number
  money_value: number
  file_size: number
  quantity: number
  is_locked: boolean
  image_url: string | null
  image_status: 'preparing' | 'ready'
  first_obtained_at: string
  last_obtained_at: string
}

export interface ArtReadyData {
  asset_key: string
  image_url: string
}

export interface EquipmentArtReadyData {
  equipment_id: string
  image_url: string
}

export interface DexCard {
  id: number
  template_number: number
  card_rarity: string
  display_name: string
  image_url: string | null
  image_status: 'preparing' | 'ready'
  rarity_score: number
  file_size: number
  quantity: number
  like_value: number
  money_value: number
}

export interface RankingBestCard {
  display_name: string
  card_rarity: string
  rarity_score: number
}

export interface RankingEntry {
  rank: number
  player_id: number
  username: string
  skill_total_level: number
  likes: number
  wealth: number
  collection_ratio: number
  best_card: RankingBestCard | null
  leaderboard_score: number
  is_self: boolean
}

export interface RankingsData {
  player_rank: number
  total_players: number
  entries: RankingEntry[]
}

export interface DexBehavior {
  behavior_id: string
  name_cn: string
  name_en: string
  discovered: boolean
  owned_card_count: number
  unlocked_template_count: number
  total_template_count: number
  cards: DexCard[]
}

export interface DexEntry {
  bird_id: string
  name_cn: string
  name_en: string
  scientific_name: string
  iucn_level: string
  gameplay_rarity: string
  discovered_behaviors: string[]
  discovered_templates: string[]
  discovered_rarities: string[]
  discovered_behavior_count: number
  total_behavior_count: number
  unlocked_card_count: number
  total_unlock_count: number
  owned_card_count: number
  behaviors: DexBehavior[]
  first_seen_at: string
}

export interface DexData {
  total_species: number
  discovered: number
  completion_rate: number
  entries: DexEntry[]
}

export interface ShopItemData {
  id: string
  name_cn: string
  slot: string
  tier: number
  price: number
  description: string
  requirements: string[]
  is_equipped: boolean
  is_owned: boolean
  affordable: boolean
  requirements_met: boolean
  can_purchase: boolean
  image_url: string | null
  image_status: 'preparing' | 'ready'
}

export interface ShopCategoryData {
  id: string
  name_cn: string
  items: ShopItemData[]
}

export interface ShopData {
  categories: ShopCategoryData[]
}

export type HomeRegion = 'northeast' | 'north_china' | 'central' | 'south'

export const HOME_REGION_NAMES: Record<HomeRegion, string> = {
  northeast: '东北区',
  north_china: '华北区',
  central: '华中区',
  south: '华南区',
}

export const IUCN_COLORS: Record<string, string> = {
  LC: '#4CAF50',
  NT: '#8BC34A',
  VU: '#FFC107',
  EN: '#FF9800',
  CR: '#F44336',
}

/** Format storage size in MB to a human-readable string (MB or GB). */
export function formatStorage(mb: number): string {
  if (mb >= 1024 * 1024) {
    const tb = mb / (1024 * 1024)
    return tb % 1 === 0 ? `${tb}TB` : `${tb.toFixed(1)}TB`
  }
  if (mb >= 1024) {
    const gb = mb / 1024
    return gb % 1 === 0 ? `${gb}GB` : `${gb.toFixed(1)}GB`
  }
  return `${Math.round(mb)}MB`
}

export function formatPhotoFileSize(mb: number): string {
  return `${Math.round(mb)}MB`
}
