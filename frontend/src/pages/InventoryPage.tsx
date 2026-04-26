/** Inventory page - Card stacks and hard drive management */

import { useEffect, useState } from 'react'
import type { KeyboardEvent as ReactKeyboardEvent } from 'react'
import { usePlayerStore } from '../stores/playerStore'
import { api } from '../services/api'
import { IUCN_COLORS, formatPhotoFileSize, formatStorage } from '../types'
import type { CardStack } from '../types'
import { Stack, HardDrive, Camera, Image, Heart, Coins, Lock, MagnifyingGlass, X, Copy, WarningCircle, MapPin } from '@phosphor-icons/react'
import BirdArtIssueDialog, { type BirdArtIssueTarget } from '../components/BirdArtIssueDialog'
import './InventoryPage.css'

const RARITY_LABELS: Record<string, string> = {
  normal: '普通',
  silver: '银牌',
  gold: '金牌',
  competition: '竞赛级',
  collection: '收藏级',
}

const RARITY_ORDER: Record<string, number> = {
  normal: 0,
  silver: 1,
  gold: 2,
  competition: 3,
  collection: 4,
}

const GAMEPLAY_RARITY_LABELS: Record<string, string> = {
  common: '常见',
  uncommon: '少见',
  rare: '稀有',
  epic: '史诗',
  legendary: '传奇',
}

const CARD_STORY_RARITIES = new Set(['gold', 'competition', 'collection'])
const INVENTORY_VIEW_STORAGE_KEY = 'birdollect_inventory_view'

type SortMode = 'captured_desc' | 'captured_asc' | 'bird' | 'behavior' | 'rarity' | 'score'
type ScoreFilterMode = 'all' | 'below' | 'above'

interface InventoryViewState {
  behaviorFilter: string
  rarityFilter: string
  taxonomyOrderFilter: string
  taxonomyFamilyFilter: string
  scoreFilterMode: ScoreFilterMode
  scoreFilterValue: string
  sortMode: SortMode
}

const VALID_INVENTORY_SORT_MODES: readonly SortMode[] = ['captured_desc', 'captured_asc', 'bird', 'behavior', 'rarity', 'score']
const VALID_SCORE_FILTER_MODES: readonly ScoreFilterMode[] = ['all', 'below', 'above']
const DEFAULT_INVENTORY_VIEW_STATE: InventoryViewState = {
  behaviorFilter: 'all',
  rarityFilter: 'all',
  taxonomyOrderFilter: 'all',
  taxonomyFamilyFilter: 'all',
  scoreFilterMode: 'all',
  scoreFilterValue: '',
  sortMode: 'captured_desc',
}

function formatRarityScore(score: number): string {
  return `${Math.round(score)}分`
}

function fallbackCopyText(text: string): boolean {
  const textarea = document.createElement('textarea')
  const selection = window.getSelection()
  const originalRange = selection && selection.rangeCount > 0
    ? selection.getRangeAt(0)
    : null

  textarea.value = text
  textarea.setAttribute('readonly', 'true')
  textarea.style.position = 'fixed'
  textarea.style.top = '0'
  textarea.style.left = '-9999px'
  textarea.style.opacity = '0'

  document.body.appendChild(textarea)
  textarea.focus()
  textarea.select()
  textarea.setSelectionRange(0, textarea.value.length)

  try {
    return document.execCommand('copy')
  } finally {
    document.body.removeChild(textarea)
    if (selection) {
      selection.removeAllRanges()
      if (originalRange) {
        selection.addRange(originalRange)
      }
    }
  }
}

async function copyTextToClipboard(text: string): Promise<boolean> {
  if (navigator.clipboard && globalThis.isSecureContext) {
    try {
      await navigator.clipboard.writeText(text)
      return true
    } catch {
      // Fall back to execCommand-based copy for unsupported clipboard contexts.
    }
  }

  return fallbackCopyText(text)
}

function formatTaxonomySummary(stack: Pick<CardStack, 'taxonomy_order_cn' | 'taxonomy_family_cn' | 'taxonomy_genus'>): string {
  return [
    stack.taxonomy_order_cn,
    stack.taxonomy_family_cn,
    stack.taxonomy_genus ? `${stack.taxonomy_genus} 属` : '',
  ].filter(Boolean).join(' · ')
}

function getDefaultSellQuantity(stack: CardStack): number {
  return stack.quantity <= 1 ? 1 : stack.quantity - 1
}

function isInventorySortMode(value: string): value is SortMode {
  return (VALID_INVENTORY_SORT_MODES as readonly string[]).includes(value)
}

function isScoreFilterMode(value: string): value is ScoreFilterMode {
  return (VALID_SCORE_FILTER_MODES as readonly string[]).includes(value)
}

function loadInventoryViewState(): InventoryViewState {
  if (typeof window === 'undefined') {
    return DEFAULT_INVENTORY_VIEW_STATE
  }

  try {
    const raw = window.localStorage.getItem(INVENTORY_VIEW_STORAGE_KEY)
    if (!raw) {
      return DEFAULT_INVENTORY_VIEW_STATE
    }

    const parsed = JSON.parse(raw) as Partial<InventoryViewState>
    return {
      behaviorFilter: typeof parsed.behaviorFilter === 'string' ? parsed.behaviorFilter : DEFAULT_INVENTORY_VIEW_STATE.behaviorFilter,
      rarityFilter: typeof parsed.rarityFilter === 'string' ? parsed.rarityFilter : DEFAULT_INVENTORY_VIEW_STATE.rarityFilter,
      taxonomyOrderFilter: typeof parsed.taxonomyOrderFilter === 'string' ? parsed.taxonomyOrderFilter : DEFAULT_INVENTORY_VIEW_STATE.taxonomyOrderFilter,
      taxonomyFamilyFilter: typeof parsed.taxonomyFamilyFilter === 'string' ? parsed.taxonomyFamilyFilter : DEFAULT_INVENTORY_VIEW_STATE.taxonomyFamilyFilter,
      scoreFilterMode: typeof parsed.scoreFilterMode === 'string' && isScoreFilterMode(parsed.scoreFilterMode)
        ? parsed.scoreFilterMode
        : DEFAULT_INVENTORY_VIEW_STATE.scoreFilterMode,
      scoreFilterValue: typeof parsed.scoreFilterValue === 'string' ? parsed.scoreFilterValue : DEFAULT_INVENTORY_VIEW_STATE.scoreFilterValue,
      sortMode: typeof parsed.sortMode === 'string' && isInventorySortMode(parsed.sortMode)
        ? parsed.sortMode
        : DEFAULT_INVENTORY_VIEW_STATE.sortMode,
    }
  } catch {
    return DEFAULT_INVENTORY_VIEW_STATE
  }
}

function persistInventoryViewState(state: InventoryViewState): void {
  if (typeof window === 'undefined') {
    return
  }

  try {
    window.localStorage.setItem(INVENTORY_VIEW_STORAGE_KEY, JSON.stringify(state))
  } catch {
    // Ignore storage failures so the page keeps working in restricted environments.
  }
}

export default function InventoryPage() {
  const player = usePlayerStore((s) => s.player)
  const cardStacks = usePlayerStore((s) => s.cardStacks)
  const inventoryLoaded = usePlayerStore((s) => s.inventoryLoaded)
  const setCardStacks = usePlayerStore((s) => s.setCardStacks)
  const updateCardLock = usePlayerStore((s) => s.updateCardLock)
  const updatePlayer = usePlayerStore((s) => s.updatePlayer)
  const invalidateDexCache = usePlayerStore((s) => s.invalidateDexCache)
  const invalidateShopCache = usePlayerStore((s) => s.invalidateShopCache)
  const addToast = usePlayerStore((s) => s.addToast)
  const [initialViewState] = useState<InventoryViewState>(() => loadInventoryViewState())
  const [selectedIds, setSelectedIds] = useState<number[]>([])
  const [isSelling, setIsSelling] = useState(false)
  const [isLoading, setIsLoading] = useState(() => !inventoryLoaded)
  const [previewStack, setPreviewStack] = useState<CardStack | null>(null)
  const [isTogglingPreviewLock, setIsTogglingPreviewLock] = useState(false)
  const [isIssueDialogOpen, setIsIssueDialogOpen] = useState(false)
  const [isToolbarOpen, setIsToolbarOpen] = useState(false)
  const [searchQuery, setSearchQuery] = useState('')
  const [behaviorFilter, setBehaviorFilter] = useState(initialViewState.behaviorFilter)
  const [rarityFilter, setRarityFilter] = useState(initialViewState.rarityFilter)
  const [taxonomyOrderFilter, setTaxonomyOrderFilter] = useState(initialViewState.taxonomyOrderFilter)
  const [taxonomyFamilyFilter, setTaxonomyFamilyFilter] = useState(initialViewState.taxonomyFamilyFilter)
  const [scoreFilterMode, setScoreFilterMode] = useState<ScoreFilterMode>(initialViewState.scoreFilterMode)
  const [scoreFilterValue, setScoreFilterValue] = useState(initialViewState.scoreFilterValue)
  const [sortMode, setSortMode] = useState<SortMode>(initialViewState.sortMode)

  const loadInventory = async (showLoading = true) => {
    if (showLoading) {
      setIsLoading(true)
    }

    try {
      const data = await api.getInventory()
      setCardStacks(data.stacks)
      updatePlayer({
        hard_drive_used: data.hard_drive_used,
        hard_drive_capacity: data.hard_drive_capacity,
      })
    } catch (error) {
      addToast(error instanceof Error ? error.message : '硬盘加载失败', 'error')
    }
    finally {
      if (showLoading) {
        setIsLoading(false)
      }
    }
  }

  useEffect(() => {
    if (inventoryLoaded) {
      setIsLoading(false)
      return
    }
    void loadInventory()
  }, [inventoryLoaded])

  useEffect(() => {
    if (!previewStack) {
      return
    }
    const nextPreviewStack = cardStacks.find((stack) => stack.id === previewStack.id) ?? null
    setPreviewStack(nextPreviewStack)
  }, [cardStacks, previewStack?.id])

  const behaviorOptions = Array.from(
    new Map(cardStacks.map((stack) => [stack.behavior_id, stack.behavior_name_cn])).entries(),
  ).sort((a, b) => a[1].localeCompare(b[1], 'zh-Hans-CN'))

  const taxonomyOrderOptions = Array.from(
    new Map(
      cardStacks
        .filter((stack) => stack.taxonomy_order && stack.taxonomy_order_cn)
        .map((stack) => [stack.taxonomy_order, stack.taxonomy_order_cn]),
    ).entries(),
  ).sort((a, b) => a[1].localeCompare(b[1], 'zh-Hans-CN'))

  const taxonomyFamilyOptions = Array.from(
    new Map(
      cardStacks
        .filter((stack) => taxonomyOrderFilter === 'all' || stack.taxonomy_order === taxonomyOrderFilter)
        .filter((stack) => stack.taxonomy_family && stack.taxonomy_family_cn)
        .map((stack) => [stack.taxonomy_family, stack.taxonomy_family_cn]),
    ).entries(),
  ).sort((a, b) => a[1].localeCompare(b[1], 'zh-Hans-CN'))

  const normalizedSearch = searchQuery.trim().toLowerCase()
  const normalizedScoreFilterValue = scoreFilterValue.trim()
  const scoreThreshold = Number(normalizedScoreFilterValue)
  const hasValidScoreFilter = scoreFilterMode !== 'all'
    && normalizedScoreFilterValue.length > 0
    && Number.isFinite(scoreThreshold)

  const filteredStacks = [...cardStacks]
    .filter((stack) => {
      if (!normalizedSearch) {
        return true
      }
      const haystack = [
        stack.display_name,
        stack.bird_name_cn,
        stack.behavior_name_cn,
        stack.card_rarity,
        stack.taxonomy_order_cn,
        stack.taxonomy_family_cn,
        stack.taxonomy_genus,
      ]
        .join(' ')
        .toLowerCase()
      return haystack.includes(normalizedSearch)
    })
    .filter((stack) => behaviorFilter === 'all' || stack.behavior_id === behaviorFilter)
    .filter((stack) => rarityFilter === 'all' || stack.card_rarity === rarityFilter)
    .filter((stack) => taxonomyOrderFilter === 'all' || stack.taxonomy_order === taxonomyOrderFilter)
    .filter((stack) => taxonomyFamilyFilter === 'all' || stack.taxonomy_family === taxonomyFamilyFilter)
    .filter((stack) => {
      if (!hasValidScoreFilter) {
        return true
      }
      if (scoreFilterMode === 'below') {
        return stack.rarity_score < scoreThreshold
      }
      if (scoreFilterMode === 'above') {
        return stack.rarity_score > scoreThreshold
      }
      return true
    })
    .sort((left, right) => {
      if (sortMode === 'captured_asc') {
        return Date.parse(left.last_obtained_at) - Date.parse(right.last_obtained_at)
      }
      if (sortMode === 'bird') {
        return left.bird_name_cn.localeCompare(right.bird_name_cn, 'zh-Hans-CN')
      }
      if (sortMode === 'behavior') {
        return left.behavior_name_cn.localeCompare(right.behavior_name_cn, 'zh-Hans-CN')
      }
      if (sortMode === 'rarity') {
        return (RARITY_ORDER[right.card_rarity] ?? -1) - (RARITY_ORDER[left.card_rarity] ?? -1)
      }
      if (sortMode === 'score') {
        return right.rarity_score - left.rarity_score
      }
      return Date.parse(right.last_obtained_at) - Date.parse(left.last_obtained_at)
    })

  const protectedTopScoreStack = filteredStacks.reduce<CardStack | null>((current, stack) => {
    if (stack.is_locked) {
      return current
    }
    if (!current) {
      return stack
    }
    if (stack.rarity_score !== current.rarity_score) {
      return stack.rarity_score > current.rarity_score ? stack : current
    }

    const stackTimestamp = Date.parse(stack.last_obtained_at)
    const currentTimestamp = Date.parse(current.last_obtained_at)
    if (stackTimestamp !== currentTimestamp) {
      return stackTimestamp > currentTimestamp ? stack : current
    }

    return stack.id > current.id ? stack : current
  }, null)

  const selectableFilteredIds = filteredStacks
    .filter((stack) => !stack.is_locked)
    .filter((stack) => stack.id !== protectedTopScoreStack?.id)
    .map((stack) => stack.id)
  const selectedIdSet = new Set(selectedIds)
  const selectedFilteredCount = selectableFilteredIds.filter((id) => selectedIdSet.has(id)).length
  const allSelectableFilteredSelected = selectableFilteredIds.length > 0
    && selectedFilteredCount === selectableFilteredIds.length

  const hasActiveFilters = normalizedSearch.length > 0
    || behaviorFilter !== 'all'
    || rarityFilter !== 'all'
    || taxonomyOrderFilter !== 'all'
    || taxonomyFamilyFilter !== 'all'
    || scoreFilterMode !== 'all'
    || normalizedScoreFilterValue.length > 0
    || sortMode !== 'captured_desc'
  const activeFilterCount = [
    normalizedSearch.length > 0,
    behaviorFilter !== 'all',
    rarityFilter !== 'all',
    taxonomyOrderFilter !== 'all',
    taxonomyFamilyFilter !== 'all',
    scoreFilterMode !== 'all' && normalizedScoreFilterValue.length > 0,
    sortMode !== 'captured_desc',
  ].filter(Boolean).length

  useEffect(() => {
    persistInventoryViewState({
      behaviorFilter,
      rarityFilter,
      taxonomyOrderFilter,
      taxonomyFamilyFilter,
      scoreFilterMode,
      scoreFilterValue,
      sortMode,
    })
  }, [behaviorFilter, rarityFilter, taxonomyOrderFilter, taxonomyFamilyFilter, scoreFilterMode, scoreFilterValue, sortMode])

  const handleCardItemKeyDown = (event: ReactKeyboardEvent<HTMLDivElement>, stack: CardStack) => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault()
      handleToggleStack(stack)
    }
  }

  const handleToggleStack = (stack: CardStack) => {
    if (stack.is_locked) {
      addToast('锁定卡片暂时不能出售', 'error')
      return
    }

    setSelectedIds((current) =>
      current.includes(stack.id)
        ? current.filter((id) => id !== stack.id)
        : [...current, stack.id],
    )
  }

  const handleSellSelected = async () => {
    if (!canSell) {
      addToast('只有回家后才能出售卡片', 'error')
      return
    }
    if (selectedStacks.length === 0) {
      return
    }

    try {
      setIsSelling(true)
      const result = await api.sellCards(
        selectedStacks.map((stack) => stack.id),
        selectedStacks.map((stack) => getDefaultSellQuantity(stack)),
      )
      await loadInventory(false)
      invalidateDexCache()
      invalidateShopCache()
      setSelectedIds([])
      addToast(`已售出 ${result.cards_sold} 张卡片，获得 ${result.total_money} 金`, 'success')
      for (const rewardEvent of result.reward_events) {
        addToast(`${rewardEvent.title} +${rewardEvent.reward_money}金`, 'success')
      }
    } catch (error) {
      addToast(error instanceof Error ? error.message : '出售失败', 'error')
    } finally {
      setIsSelling(false)
    }
  }

  useEffect(() => {
    setSelectedIds((current) => current.filter((id) => cardStacks.some((stack) => stack.id === id && !stack.is_locked)))
  }, [cardStacks])

  useEffect(() => {
    if (!previewStack) {
      setIsIssueDialogOpen(false)
    }
  }, [previewStack])

  useEffect(() => {
    if (taxonomyFamilyFilter === 'all') {
      return
    }
    const hasMatchingFamily = taxonomyFamilyOptions.some(([family]) => family === taxonomyFamilyFilter)
    if (!hasMatchingFamily) {
      setTaxonomyFamilyFilter('all')
    }
  }, [taxonomyFamilyFilter, taxonomyFamilyOptions])

  if (!player) return null

  const usagePercent = Math.round((player.hard_drive_used / player.hard_drive_capacity) * 100)
  const canSell = player.current_state === 'home'
  const selectedStacks = cardStacks.filter((stack) => selectedIds.includes(stack.id))
  const selectedSellCount = selectedStacks.reduce((sum, stack) => sum + getDefaultSellQuantity(stack), 0)
  const selectedMoney = selectedStacks.reduce((sum, stack) => sum + stack.money_value * getDefaultSellQuantity(stack), 0)

  const handleToggleFilteredSelection = () => {
    if (selectableFilteredIds.length === 0) {
      return
    }

    const selectableFilteredIdSet = new Set(selectableFilteredIds)
    setSelectedIds((current) => {
      const currentSet = new Set(current)
      const areAllSelected = selectableFilteredIds.every((id) => currentSet.has(id))

      if (areAllSelected) {
        return current.filter((id) => !selectableFilteredIdSet.has(id))
      }

      for (const id of selectableFilteredIds) {
        currentSet.add(id)
      }
      return Array.from(currentSet)
    })
  }

  const handleCopyBirdName = async (birdName: string) => {
    try {
      const copied = await copyTextToClipboard(birdName)
      if (!copied) {
        throw new Error('copy_failed')
      }
      addToast(`已复制 ${birdName}`, 'success')
    } catch {
      addToast('复制失败', 'error')
    }
  }

  const handleTogglePreviewLock = async () => {
    if (!previewStack) {
      return
    }

    const nextLockedState = !previewStack.is_locked

    try {
      setIsTogglingPreviewLock(true)
      const result = await api.toggleCardLock(previewStack.id, nextLockedState)
      updateCardLock(result.stack_id, result.is_locked)
      addToast(result.is_locked ? '已锁定，批量出售会自动跳过这组卡片' : '已解除锁定，可再次加入批量出售', 'success')
    } catch (error) {
      addToast(error instanceof Error ? error.message : '更新锁定状态失败', 'error')
    } finally {
      setIsTogglingPreviewLock(false)
    }
  }

  const closePreview = () => {
    setIsIssueDialogOpen(false)
    setPreviewStack(null)
  }

  const previewIssueTargets: BirdArtIssueTarget[] = previewStack && previewStack.image_url
    ? [{
        birdId: previewStack.bird_id,
        birdNameCn: previewStack.bird_name_cn,
        behaviorId: previewStack.behavior_id,
        behaviorNameCn: previewStack.behavior_name_cn,
        templateNumber: previewStack.template_number,
        displayName: previewStack.display_name,
        imageUrl: previewStack.image_url,
      }]
    : []

  const previewSupportsStory = previewStack ? CARD_STORY_RARITIES.has(previewStack.card_rarity) : false
  const previewStoryText = !previewStack || !previewSupportsStory
    ? ''
    : previewStack.capture_story_status === 'ready' && previewStack.capture_story
      ? previewStack.capture_story
      : previewStack.capture_story_status === 'failed'
        ? '这张卡片的瞬间描述暂未生成成功。'
        : '这张卡片的瞬间描述正在生成中。'

  return (
    <div className="inventory-page">
      <div className="inventory-header-row">
        <div className="inventory-title-row">
          <h2 className="page-title"><Stack weight="bold" size={20} /> 硬盘</h2>
          <div className="inventory-disk-pill">
            {/* <div className="storage-pill"></div> */}
            <div className="inventory-disk-pill-text">
              <HardDrive weight="bold" size={14} />
              <span>{formatStorage(player.hard_drive_used)} / {formatStorage(player.hard_drive_capacity)}</span>
              <strong>{usagePercent}%</strong>
            </div>
            <div className="storage-progress-track">
              <div className="storage-progress-fill" style={{ width: `${usagePercent}%` }} />
            </div>
          </div>
        </div>
      </div>

      <div className="card inventory-tools">
        <button
          type="button"
          className={`inventory-toolbar-toggle ${isToolbarOpen ? 'is-open' : ''}`}
          onClick={() => setIsToolbarOpen((current) => !current)}
          aria-expanded={isToolbarOpen}
          aria-controls="inventory-toolbar-panel"
        >
          <span className="inventory-toolbar-toggle-copy">
            <strong>筛选与排序</strong>
            {hasActiveFilters
              ? <span>`已启用 ${activeFilterCount} 项条件`</span>
              : <></>}
          </span>
          <span className={`inventory-toolbar-toggle-chevron ${isToolbarOpen ? 'is-open' : ''}`} aria-hidden="true" />
        </button>

        <div
          id="inventory-toolbar-panel"
          className={`inventory-toolbar-panel ${isToolbarOpen ? 'is-open' : ''}`}
        >
          <div className="inventory-toolbar">
            <label className="inventory-search-field">
              <MagnifyingGlass weight="bold" size={16} />
              <input
                type="search"
                value={searchQuery}
                onChange={(event) => setSearchQuery(event.target.value)}
                className="inventory-search-input"
                placeholder="搜索鸟类、动作或卡名"
              />
            </label>

            <label className="inventory-select-field">
              <span>动作</span>
              <select value={behaviorFilter} onChange={(event) => setBehaviorFilter(event.target.value)}>
                <option value="all">全部动作</option>
                {behaviorOptions.map(([behaviorId, behaviorName]) => (
                  <option key={behaviorId} value={behaviorId}>{behaviorName}</option>
                ))}
              </select>
            </label>

            <label className="inventory-select-field">
              <span>卡片稀有度</span>
              <select value={rarityFilter} onChange={(event) => setRarityFilter(event.target.value)}>
                <option value="all">全部稀有度</option>
                {Object.entries(RARITY_LABELS).map(([rarity, label]) => (
                  <option key={rarity} value={rarity}>{label}</option>
                ))}
              </select>
            </label>

            <label className="inventory-select-field">
              <span>鸟类目</span>
              <select
                value={taxonomyOrderFilter}
                onChange={(event) => {
                  setTaxonomyOrderFilter(event.target.value)
                  setTaxonomyFamilyFilter('all')
                }}
              >
                <option value="all">全部鸟类目</option>
                {taxonomyOrderOptions.map(([order, orderCn]) => (
                  <option key={order} value={order}>{orderCn}</option>
                ))}
              </select>
            </label>

            <label className="inventory-select-field">
              <span>鸟类科</span>
              <select value={taxonomyFamilyFilter} onChange={(event) => setTaxonomyFamilyFilter(event.target.value)}>
                <option value="all">全部鸟类科</option>
                {taxonomyFamilyOptions.map(([family, familyCn]) => (
                  <option key={family} value={family}>{familyCn}</option>
                ))}
              </select>
            </label>

            <label className="inventory-select-field inventory-score-filter">
              <span>分数筛选</span>
              <div className="inventory-score-filter-controls">
                <select value={scoreFilterMode} onChange={(event) => setScoreFilterMode(event.target.value as ScoreFilterMode)}>
                  <option value="all">全部分数</option>
                  <option value="below">低于</option>
                  <option value="above">高于</option>
                </select>
                <input
                  type="number"
                  min="0"
                  step="1"
                  value={scoreFilterValue}
                  onChange={(event) => setScoreFilterValue(event.target.value)}
                  className="inventory-number-input"
                  placeholder="如 500"
                  disabled={scoreFilterMode === 'all'}
                />
              </div>
            </label>

            <label className="inventory-select-field">
              <span>排序</span>
              <select value={sortMode} onChange={(event) => setSortMode(event.target.value as SortMode)}>
                <option value="captured_desc">拍摄时间: 新到旧</option>
                <option value="captured_asc">拍摄时间: 旧到新</option>
                <option value="bird">按鸟类</option>
                <option value="behavior">按动作</option>
                <option value="rarity">按稀有度</option>
                <option value="score">按评分</option>
              </select>
            </label>

            {hasActiveFilters && (
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => {
                  setSearchQuery('')
                  setBehaviorFilter('all')
                  setRarityFilter('all')
                  setTaxonomyOrderFilter('all')
                  setTaxonomyFamilyFilter('all')
                  setScoreFilterMode('all')
                  setScoreFilterValue('')
                  setSortMode('captured_desc')
                }}
              >
                清空条件
              </button>
            )}
          </div>
        </div>

        <div className="inventory-toolbar inventory-toolbar-secondary">
          <div className="inventory-results">显示 {filteredStacks.length} 组 / 共 {cardStacks.length} 组</div>
          {(selectableFilteredIds.length > 0 || selectedStacks.length > 0) && (
            <div className="inventory-bulk-actions">
              {selectableFilteredIds.length > 0 && (
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={handleToggleFilteredSelection}
                >
                  {allSelectableFilteredSelected
                    ? '取消选择'
                    : protectedTopScoreStack
                      ? `全选当前 (保留最高分)`
                      : `全选当前`}
                </button>
              )}
              {selectableFilteredIds.length === 0 && protectedTopScoreStack && filteredStacks.some((stack) => !stack.is_locked) && (
                <span className="inventory-bulk-hint">当前筛选仅剩最高评分卡，已自动保留</span>
              )}
              {selectedStacks.length > 0 && (
                <>
                  <span>已选 {selectedStacks.length} 组 / 将售 {selectedSellCount} 张</span>
                  <button
                    type="button"
                    className="btn btn-primary"
                    disabled={!canSell || isSelling}
                    onClick={() => void handleSellSelected()}
                  >
                    <Coins weight="bold" size={16} /> {canSell ? (isSelling ? '出售中...' : `出售所选，预计 +${selectedMoney}`) : '回家才能出售'}
                  </button>
                </>
              )}
            </div>
          )}
        </div>
      </div>

      {isLoading && cardStacks.length === 0 ? (
        <div className="card empty-inventory">
          <div className="empty-icon"><HardDrive weight="bold" size={40} /></div>
          <p>正在读取硬盘内容…</p>
        </div>
      ) : cardStacks.length === 0 ? (
        <div className="card empty-inventory">
          <div className="empty-icon"><Camera weight="bold" size={40} /></div>
          <p>开始拍摄后，获得的卡片会显示在这里</p>
          <p className="hint">卡片按鸟类、动作、模板和稀有度堆叠</p>
          <p className="hint">回家后可以批量出售或归档卡片</p>
        </div>
      ) : filteredStacks.length === 0 ? (
        <div className="card empty-inventory">
          <div className="empty-icon"><MagnifyingGlass weight="bold" size={40} /></div>
          <p>没有符合当前条件的卡片</p>
          <p className="hint">试试清空搜索或切换分类条件</p>
        </div>
      ) : (
        <div className="card-grid">
          {filteredStacks.map((stack) => (
            <div key={stack.id} className="card-cell">
              <div
                className={`card-item rarity-${stack.card_rarity} ${selectedIds.includes(stack.id) ? 'selected' : ''}`}
                role="button"
                tabIndex={0}
                onClick={() => handleToggleStack(stack)}
                onKeyDown={(event) => handleCardItemKeyDown(event, stack)}
                aria-pressed={selectedIds.includes(stack.id)}
              >
                <div className="card-title-column">
                  <div className="card-name-row">
                    <div className="card-name">{stack.display_name}</div>
                    {stack.is_new_species_discovery && <span className="card-new-badge">NEW</span>}
                  </div>
                  <div className="card-title-row">
                    <div className="card-rarity-badge">
                      <span>{RARITY_LABELS[stack.card_rarity] ?? stack.card_rarity}</span>
                      <span className="card-rarity-separator">·</span>
                      <span>{GAMEPLAY_RARITY_LABELS[stack.gameplay_rarity] ?? stack.gameplay_rarity}</span>
                    </div>
                    <span
                      className="card-iucn-badge"
                      style={{ backgroundColor: IUCN_COLORS[stack.iucn_level] ?? '#999' }}
                    >
                      {stack.iucn_level}
                    </span>
                  </div>
                </div>
                <button
                  type="button"
                  className="card-image-button"
                  onClick={(event) => {
                    event.stopPropagation()
                    if (stack.image_url) {
                      setPreviewStack(stack)
                    }
                  }}
                  aria-label={`查看 ${stack.display_name} 大图`}
                >
                  <div className="card-image-container">
                  {stack.image_url ? (
                    <img
                      src={stack.image_url}
                      alt={stack.display_name}
                      className="card-image"
                      loading="lazy"
                    />
                  ) : (
                    <div className="card-image-placeholder">
                      <span className="placeholder-icon"><Image weight="bold" size={32} /></span>
                      <span className="placeholder-text">图片准备中</span>
                    </div>
                  )}
                  </div>
                </button>
                <div className="card-info">
                  <div className="card-meta-row">
                    <div className="card-rarity-badge">
                      {formatRarityScore(stack.rarity_score)}
                    </div>
                    <div className="card-file-size">{formatPhotoFileSize(stack.file_size)}</div>
                  </div>
                  <div className="card-details">
                    <span>×{stack.quantity}</span>
                    <span className="card-value-row">
                      <span><Heart weight="bold" size={12} /> {stack.like_value}</span>
                      <span><Coins weight="bold" size={12} /> {stack.money_value}</span>
                    </span>
                  </div>
                </div>
                {stack.is_locked && <div className="card-lock-badge"><Lock weight="bold" size={16} /></div>}
              </div>
            </div>
          ))}
        </div>
      )}

      {previewStack && (
        <div className="inventory-lightbox" onClick={closePreview}>
          <div className="card inventory-lightbox-content" onClick={(event) => event.stopPropagation()}>
            <button type="button" className="inventory-lightbox-close" onClick={closePreview}>
              <X weight="bold" size={18} />
            </button>
            <div className="inventory-lightbox-image">
              {previewStack.image_url ? (
                <img src={previewStack.image_url} alt={previewStack.display_name} />
              ) : (
                <div className="card-image-placeholder inventory-lightbox-placeholder">
                  <span className="placeholder-icon"><Image weight="bold" size={36} /></span>
                  <span className="placeholder-text">图片准备中</span>
                </div>
              )}
            </div>
            <div className="inventory-lightbox-meta">
              <h4>{previewStack.display_name}</h4>
              <p>
                {RARITY_LABELS[previewStack.card_rarity] ?? previewStack.card_rarity}
                {' · '}{GAMEPLAY_RARITY_LABELS[previewStack.gameplay_rarity] ?? previewStack.gameplay_rarity}
                {' · '}{formatRarityScore(previewStack.rarity_score)}
                {' · '}{formatPhotoFileSize(previewStack.file_size)}
              </p>
              <p>
                分类 {formatTaxonomySummary(previewStack)}
              </p>
              {previewStack.capture_location_name && (
                <p className="inventory-lightbox-location">
                  <MapPin weight="bold" size={14} /> 拍摄地点 {previewStack.capture_location_name}
                </p>
              )}
              {previewSupportsStory && (
                <p className={`inventory-lightbox-story ${previewStack?.capture_story_status === 'ready' ? '' : 'is-pending'}`}>
                  {previewStoryText}
                </p>
              )}
              <div style={{display: 'flex', gap: '8px'}}>
                <a
                    href={`https://baike.baidu.com/search?word=${previewStack.bird_name_cn}`}
                    target="_blank"
                    rel="noreferrer"
                    className="inventory-lightbox-link"
                  >
                    百科
                </a>
                ·
                <a
                    href={`https://xeno-canto.org/explore?query=${previewStack.bird_name_cn}`}
                    target="_blank"
                    rel="noreferrer"
                    className="inventory-lightbox-link"
                  >
                    叫声
                </a>
              </div>
              <p>数量 ×{previewStack.quantity} · 点赞 {previewStack.like_value} · 售价 {previewStack.money_value}</p>
              <div className="inventory-lightbox-title-row">
                <div className="inventory-lightbox-actions">
                  <button
                    type="button"
                    className={`lock-toggle-button ${previewStack.is_locked ? 'is-locked' : ''}`}
                    onClick={() => void handleTogglePreviewLock()}
                    disabled={isTogglingPreviewLock}
                  >
                    <Lock weight="bold" size={14} />
                    {isTogglingPreviewLock
                      ? (previewStack.is_locked ? '解锁中...' : '锁定中...')
                      : previewStack.is_locked
                        ? '解除锁定'
                        : '锁定卡片'}
                  </button>
                  <button
                    type="button"
                    className="copy-bird-button"
                    onClick={() => void handleCopyBirdName(previewStack.bird_name_cn)}
                  >
                    <Copy weight="bold" size={14} /> 复制鸟名
                  </button>
                  <button
                    type="button"
                    className="report-bird-button"
                    onClick={() => setIsIssueDialogOpen(true)}
                    disabled={previewIssueTargets.length === 0}
                  >
                    <WarningCircle weight="bold" size={14} /> 报告图片存在错误
                  </button>
                </div>
              </div>
            </div>
            {isIssueDialogOpen && previewIssueTargets.length > 0 && (
              <BirdArtIssueDialog
                targets={previewIssueTargets}
                onClose={() => setIsIssueDialogOpen(false)}
              />
            )}
          </div>
        </div>
      )}
    </div>
  )
}
