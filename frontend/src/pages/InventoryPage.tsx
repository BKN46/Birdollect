/** Inventory page - Card stacks and hard drive management */

import { useEffect, useState } from 'react'
import { usePlayerStore } from '../stores/playerStore'
import { api } from '../services/api'
import { IUCN_COLORS, formatPhotoFileSize, formatStorage } from '../types'
import type { CardStack } from '../types'
import { Stack, HardDrive, Camera, Image, Heart, Coins, Lock, MagnifyingGlass, X } from '@phosphor-icons/react'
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

type SortMode = 'captured_desc' | 'captured_asc' | 'bird' | 'behavior' | 'rarity' | 'score'

function formatRarityScore(score: number): string {
  return `${Math.round(score)}分`
}

export default function InventoryPage() {
  const player = usePlayerStore((s) => s.player)
  const cardStacks = usePlayerStore((s) => s.cardStacks)
  const inventoryLoaded = usePlayerStore((s) => s.inventoryLoaded)
  const setCardStacks = usePlayerStore((s) => s.setCardStacks)
  const updatePlayer = usePlayerStore((s) => s.updatePlayer)
  const invalidateDexCache = usePlayerStore((s) => s.invalidateDexCache)
  const invalidateShopCache = usePlayerStore((s) => s.invalidateShopCache)
  const addToast = usePlayerStore((s) => s.addToast)
  const [selectedIds, setSelectedIds] = useState<number[]>([])
  const [isSelling, setIsSelling] = useState(false)
  const [isLoading, setIsLoading] = useState(() => !inventoryLoaded)
  const [previewStack, setPreviewStack] = useState<CardStack | null>(null)
  const [searchQuery, setSearchQuery] = useState('')
  const [behaviorFilter, setBehaviorFilter] = useState('all')
  const [rarityFilter, setRarityFilter] = useState('all')
  const [sortMode, setSortMode] = useState<SortMode>('captured_desc')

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

  if (!player) return null

  const usagePercent = Math.round((player.hard_drive_used / player.hard_drive_capacity) * 100)
  const canSell = player.current_state === 'home'
  const selectedStacks = cardStacks.filter((stack) => selectedIds.includes(stack.id))
  const selectedCardCount = selectedStacks.reduce((sum, stack) => sum + stack.quantity, 0)
  const selectedMoney = selectedStacks.reduce((sum, stack) => sum + stack.money_value * stack.quantity, 0)
  const normalizedSearch = searchQuery.trim().toLowerCase()

  const behaviorOptions = Array.from(
    new Map(cardStacks.map((stack) => [stack.behavior_id, stack.behavior_name_cn])).entries(),
  ).sort((a, b) => a[1].localeCompare(b[1], 'zh-Hans-CN'))

  const filteredStacks = [...cardStacks]
    .filter((stack) => {
      if (!normalizedSearch) {
        return true
      }
      const haystack = [stack.display_name, stack.bird_name_cn, stack.behavior_name_cn, stack.card_rarity]
        .join(' ')
        .toLowerCase()
      return haystack.includes(normalizedSearch)
    })
    .filter((stack) => behaviorFilter === 'all' || stack.behavior_id === behaviorFilter)
    .filter((stack) => rarityFilter === 'all' || stack.card_rarity === rarityFilter)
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

  const hasActiveFilters = normalizedSearch.length > 0 || behaviorFilter !== 'all' || rarityFilter !== 'all' || sortMode !== 'captured_desc'

  const handleCardItemKeyDown = (event: React.KeyboardEvent<HTMLDivElement>, stack: CardStack) => {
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
        selectedStacks.map((stack) => stack.quantity),
      )
      await loadInventory(false)
      invalidateDexCache()
      invalidateShopCache()
      setSelectedIds([])
      addToast(`已售出 ${result.cards_sold} 张卡片，获得 ${result.total_money} 金`, 'success')
    } catch (error) {
      addToast(error instanceof Error ? error.message : '出售失败', 'error')
    } finally {
      setIsSelling(false)
    }
  }

  useEffect(() => {
    setSelectedIds((current) => current.filter((id) => cardStacks.some((stack) => stack.id === id && !stack.is_locked)))
  }, [cardStacks])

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
            <span>稀有度</span>
            <select value={rarityFilter} onChange={(event) => setRarityFilter(event.target.value)}>
              <option value="all">全部稀有度</option>
              {Object.entries(RARITY_LABELS).map(([rarity, label]) => (
                <option key={rarity} value={rarity}>{label}</option>
              ))}
            </select>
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
                setSortMode('captured_desc')
              }}
            >
              清空条件
            </button>
          )}
        </div>

        <div className="inventory-toolbar inventory-toolbar-secondary">
          <span className="inventory-results">显示 {filteredStacks.length} 组 / 共 {cardStacks.length} 组</span>
          {selectedStacks.length > 0 && (
            <div className="inventory-bulk-actions">
              <span>已选 {selectedStacks.length} 组 / {selectedCardCount} 张</span>
              <button
                type="button"
                className="btn btn-primary"
                disabled={!canSell || isSelling}
                onClick={() => void handleSellSelected()}
              >
                <Coins weight="bold" size={16} /> {isSelling ? '出售中...' : `出售所选，预计 +${selectedMoney}`}
              </button>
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
                  <div className="card-name">{stack.display_name}</div>
                  <div className="card-title-row">
                    <div className="card-rarity-badge">{RARITY_LABELS[stack.card_rarity] ?? stack.card_rarity}</div>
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
                      <span><Coins weight="bold" size={12} /> 售价 {stack.money_value}</span>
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
        <div className="inventory-lightbox" onClick={() => setPreviewStack(null)}>
          <div className="card inventory-lightbox-content" onClick={(event) => event.stopPropagation()}>
            <button type="button" className="inventory-lightbox-close" onClick={() => setPreviewStack(null)}>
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
                稀有度 {RARITY_LABELS[previewStack.card_rarity] ?? previewStack.card_rarity}
                {' · '}评分 {formatRarityScore(previewStack.rarity_score)}
                {' · '}文件 {formatPhotoFileSize(previewStack.file_size)}
              </p>
              <p>数量 ×{previewStack.quantity} · 点赞 {previewStack.like_value} · 售价 {previewStack.money_value}</p>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
