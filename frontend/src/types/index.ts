/** Player-related TypeScript types */

export function createClientId(): string {
  const cryptoApi = globalThis.crypto
  if (cryptoApi && typeof cryptoApi.randomUUID === 'function') {
    return cryptoApi.randomUUID()
  }

  const bytes = new Uint8Array(16)
  if (cryptoApi && typeof cryptoApi.getRandomValues === 'function') {
    cryptoApi.getRandomValues(bytes)
  } else {
    for (let index = 0; index < bytes.length; index += 1) {
      bytes[index] = Math.floor(Math.random() * 256)
    }
  }

  const versionByte = bytes[6] ?? 0
  const variantByte = bytes[8] ?? 0
  bytes[6] = (versionByte & 0x0f) | 0x40
  bytes[8] = (variantByte & 0x3f) | 0x80

  const hex = Array.from(bytes, (value) => value.toString(16).padStart(2, '0'))
  return `${hex.slice(0, 4).join('')}-${hex.slice(4, 6).join('')}-${hex.slice(6, 8).join('')}-${hex.slice(8, 10).join('')}-${hex.slice(10, 16).join('')}`
}

export interface PlayerSkillData {
  level: number
  experience: number
}

export interface ShootingProfileAttribute {
  section: string
  key: string
  label: string
  value_text: string
  effect_text: string
  tone: 'positive' | 'negative' | 'neutral'
}

export interface ShootingProfileRarity {
  rarity: string
  label: string
  probability: number
  probability_text: string
}

export interface ShootingProfile {
  attributes: ShootingProfileAttribute[]
  rarity_distribution: ShootingProfileRarity[]
}

export interface Player {
  id: number
  username: string
  home_region: string
  current_state: 'home' | 'traveling' | 'shooting' | 'returning'
  current_location_id: string | null
  current_location_name: string | null
  transit_started_at: string | null
  transit_arrival_at: string | null
  likes: number
  money: number
  camera_id: string | null
  lens_id: string | null
  clothing_id: string | null
  backpack_id: string | null
  vehicle_id: string | null
  owned_equipment: string[]
  storage_card_capacity: number
  storage_card_used: number
  battery_max: number
  battery_current: number
  battery_loadout: number
  food_max: number
  food_current: number
  carry_weight: number
  carry_capacity: number
  carry_load_ratio: number
  food_drain_rate: number
  hard_drive_capacity: number
  hard_drive_used: number
  last_tick_at: string
  next_tick_at: string
  skills: Record<string, PlayerSkillData>
  shooting_profile: ShootingProfile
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
  carry_weight: number
  carry_capacity: number
  carry_load_ratio: number
  food_drain_rate: number
  should_return: boolean
  reward_events: RewardEvent[]
}

export interface WsMessage {
  type: 'tick_result' | 'travel_arrived' | 'returned_home' | 'art_ready' | 'equipment_art_ready' | 'card_story_ready' | 'pong' | 'action_result' | 'action_error'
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

export interface RewardEvent {
  kind: 'achievement' | 'daily_bird'
  title: string
  description: string
  reward_money: number
}

export interface CardStack {
  id: number
  bird_id: string
  bird_name_cn: string
  is_new_species_discovery: boolean
  gameplay_rarity: string
  taxonomy_order: string
  taxonomy_order_cn: string
  taxonomy_family: string
  taxonomy_family_cn: string
  taxonomy_genus: string
  encyclopedia_url: string
  behavior_id: string
  behavior_name_cn: string
  template_number: number
  card_rarity: string
  display_name: string
  iucn_level: string
  region_id: string
  capture_location_name: string | null
  quality: number
  rarity_score: number
  like_value: number
  money_value: number
  file_size: number
  quantity: number
  is_locked: boolean
  capture_story: string
  capture_story_status: 'not_needed' | 'preparing' | 'ready' | 'failed'
  image_url: string | null
  image_status: 'preparing' | 'ready'
  first_obtained_at: string
  last_obtained_at: string
}

export interface ArtReadyData {
  asset_key: string
  image_url: string
}

export interface CardStoryReadyData {
  stack_id: number
  capture_story: string
  capture_story_status: 'ready'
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

export interface TodayTopCardEntry {
  player_id: number
  username: string
  bird_id: string
  behavior_id: string
  template_number: number
  display_name: string
  card_rarity: string
  rarity_score: number
  captured_at: string
  image_url: string | null
  image_status: 'preparing' | 'ready'
}

export interface RankingsData {
  player_rank: number
  total_players: number
  entries: RankingEntry[]
  today_top_cards: TodayTopCardEntry[]
}

export interface TravelOptionData {
  mode: 'standard' | 'train' | 'plane'
  label: string
  travel_minutes: number
  price: number
  enabled: boolean
  disabled_reason: string | null
}

export interface DailyBirdData {
  date: string
  bird_id: string
  name_cn: string
  name_en: string
  scientific_name: string
  encyclopedia_url: string
  iucn_level: string
  gameplay_rarity: string
  terrain_labels: string[]
  starter_locations: string[]
  reward_money: number
  claimed_today: boolean
  claimed_at: string | null
}

export interface AchievementItemData {
  id: string
  name_cn: string
  description: string
  reward_money: number
  progress_value: number
  target_value: number
  is_completed: boolean
  is_awarded: boolean
  awarded_at: string | null
}

export interface AchievementProgressData {
  completed_count: number
  total_count: number
  items: AchievementItemData[]
}

export interface HomeData {
  daily_bird: DailyBirdData | null
  achievements: AchievementProgressData
  reward_events: RewardEvent[]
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
  taxonomy_order: string
  taxonomy_order_cn: string
  taxonomy_family: string
  taxonomy_family_cn: string
  taxonomy_genus: string
  encyclopedia_url: string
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
  sell_price: number
  description: string
  requirements: string[]
  is_equipped: boolean
  is_owned: boolean
  affordable: boolean
  requirements_met: boolean
  can_purchase: boolean
  can_sell: boolean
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

export interface AdminBehaviorOption {
  id: string
  name_cn: string
}

export interface AdminBirdOption {
  id: string
  name_cn: string
  behaviors: AdminBehaviorOption[]
}

export interface AdminCardRarityOption {
  id: string
  name_cn: string
}

export interface AdminEquipmentOption {
  id: string
  name_cn: string
  slot: string
}

export interface AdminData {
  birds: AdminBirdOption[]
  card_rarities: AdminCardRarityOption[]
  equipment: AdminEquipmentOption[]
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

export function formatCarryWeight(kg: number): string {
  return `${kg?.toFixed(1)}kg`
}
