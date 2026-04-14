/** Dex page - Bird collection progress */

import { useEffect, useState } from 'react'
import { usePlayerStore } from '../stores/playerStore'
import { api } from '../services/api'
import { BookOpen, Image, MagnifyingGlass, MagnifyingGlassPlus, X } from '@phosphor-icons/react'
import { IUCN_COLORS, formatPhotoFileSize } from '../types'
import type { DexCard, DexEntry } from '../types'
import './DexPage.css'

const GAMEPLAY_RARITY_LABELS: Record<string, string> = {
  common: '常见',
  uncommon: '少见',
  rare: '稀有',
  epic: '史诗',
  legendary: '传奇',
}

const GAMEPLAY_RARITY_ORDER: Record<string, number> = {
  common: 0,
  uncommon: 1,
  rare: 2,
  epic: 3,
  legendary: 4,
}

type DexSortMode = 'first_seen_desc' | 'first_seen_asc' | 'bird' | 'unlocks' | 'rarity'

export default function DexPage() {
  const dex = usePlayerStore((s) => s.dexData)
  const dexLoaded = usePlayerStore((s) => s.dexLoaded)
  const setDexData = usePlayerStore((s) => s.setDexData)
  const [loading, setLoading] = useState(() => !dexLoaded)
  const [selectedEntry, setSelectedEntry] = useState<DexEntry | null>(null)
  const [selectedCard, setSelectedCard] = useState<DexCard | null>(null)
  const [searchQuery, setSearchQuery] = useState('')
  const [behaviorFilter, setBehaviorFilter] = useState('all')
  const [rarityFilter, setRarityFilter] = useState('all')
  const [sortMode, setSortMode] = useState<DexSortMode>('first_seen_desc')

  useEffect(() => {
    if (dexLoaded) {
      setLoading(false)
      return
    }

    api.getDex().then(setDexData).finally(() => setLoading(false))
  }, [dexLoaded, setDexData])

  useEffect(() => {
    if (!dex || !selectedEntry) {
      return
    }

    const nextEntry = dex.entries.find((entry) => entry.bird_id === selectedEntry.bird_id) ?? null
    if (nextEntry === null) {
      setSelectedEntry(null)
      setSelectedCard(null)
      return
    }

    setSelectedEntry(nextEntry)

    if (!selectedCard) {
      return
    }

    const nextCard = nextEntry.behaviors
      .flatMap((behavior) => behavior.cards)
      .find((card) => card.id === selectedCard.id) ?? null
    setSelectedCard(nextCard)
  }, [dex, selectedEntry?.bird_id, selectedCard?.id])

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        if (selectedCard) {
          setSelectedCard(null)
          return
        }
        setSelectedEntry(null)
      }
    }

    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [selectedCard])

  if (loading && !dex) return <div className="loading">加载中...</div>
  if (!dex) return null

  const normalizedSearch = searchQuery.trim().toLowerCase()
  const behaviorOptions = Array.from(
    new Map(
      dex.entries.flatMap((entry) =>
        entry.behaviors
          .filter((behavior) => behavior.discovered)
          .map((behavior) => [behavior.behavior_id, behavior.name_cn] as const),
      ),
    ).entries(),
  ).sort((left, right) => left[1].localeCompare(right[1], 'zh-Hans-CN'))

  const parseSeenAt = (value: string) => {
    const parsed = Date.parse(value)
    return Number.isNaN(parsed) ? 0 : parsed
  }

  const filteredEntries = [...dex.entries]
    .filter((entry) => {
      if (!normalizedSearch) {
        return true
      }
      const haystack = [
        entry.name_cn,
        entry.name_en,
        entry.scientific_name,
        ...entry.behaviors.filter((behavior) => behavior.discovered).map((behavior) => behavior.name_cn),
      ]
        .join(' ')
        .toLowerCase()
      return haystack.includes(normalizedSearch)
    })
    .filter((entry) =>
      behaviorFilter === 'all'
        ? true
        : entry.behaviors.some((behavior) => behavior.behavior_id === behaviorFilter && behavior.discovered),
    )
    .filter((entry) => rarityFilter === 'all' || entry.gameplay_rarity === rarityFilter)
    .sort((left, right) => {
      if (sortMode === 'first_seen_asc') {
        return parseSeenAt(left.first_seen_at) - parseSeenAt(right.first_seen_at)
      }
      if (sortMode === 'bird') {
        return left.name_cn.localeCompare(right.name_cn, 'zh-Hans-CN')
      }
      if (sortMode === 'unlocks') {
        return right.unlocked_card_count - left.unlocked_card_count
      }
      if (sortMode === 'rarity') {
        return (GAMEPLAY_RARITY_ORDER[right.gameplay_rarity] ?? -1) - (GAMEPLAY_RARITY_ORDER[left.gameplay_rarity] ?? -1)
      }
      return parseSeenAt(right.first_seen_at) - parseSeenAt(left.first_seen_at)
    })

  const hasActiveFilters = normalizedSearch.length > 0 || behaviorFilter !== 'all' || rarityFilter !== 'all' || sortMode !== 'first_seen_desc'

  const closeEntry = () => {
    setSelectedCard(null)
    setSelectedEntry(null)
  }

  const formatRarityScore = (score: number) => `${Math.round(score)}分`

  return (
    <div className="dex-page">
      <h2 className="page-title"><BookOpen weight="bold" size={20} /> 鸟类图鉴</h2>

      {/* Progress overview */}
      <div className="card dex-progress">
        <div className="progress-circle">
          <span className="progress-number">{dex.discovered}</span>
          <span className="progress-total">/ {dex.total_species}</span>
        </div>
        <div className="progress-bar-container">
          <div className="supply-track">
            <div
              className="supply-fill"
              style={{
                width: `${dex.completion_rate}%`,
                background: 'var(--color-moss)',
              }}
            />
          </div>
          <span className="progress-percent">{dex.completion_rate}% 完成</span>
        </div>
      </div>

      <div className="card dex-tools">
        <div className="dex-toolbar">
          <label className="dex-search-field">
            <MagnifyingGlass weight="bold" size={16} />
            <input
              type="search"
              value={searchQuery}
              onChange={(event) => setSearchQuery(event.target.value)}
              className="dex-search-input"
              placeholder="搜索鸟类、学名或已发现动作"
            />
          </label>

          <label className="dex-select-field">
            <span>动作</span>
            <select value={behaviorFilter} onChange={(event) => setBehaviorFilter(event.target.value)}>
              <option value="all">全部动作</option>
              {behaviorOptions.map(([behaviorId, behaviorName]) => (
                <option key={behaviorId} value={behaviorId}>{behaviorName}</option>
              ))}
            </select>
          </label>

          <label className="dex-select-field">
            <span>稀有度</span>
            <select value={rarityFilter} onChange={(event) => setRarityFilter(event.target.value)}>
              <option value="all">全部稀有度</option>
              {Object.entries(GAMEPLAY_RARITY_LABELS).map(([rarity, label]) => (
                <option key={rarity} value={rarity}>{label}</option>
              ))}
            </select>
          </label>

          <label className="dex-select-field">
            <span>排序</span>
            <select value={sortMode} onChange={(event) => setSortMode(event.target.value as DexSortMode)}>
              <option value="first_seen_desc">发现时间: 新到旧</option>
              <option value="first_seen_asc">发现时间: 旧到新</option>
              <option value="bird">按鸟类</option>
              <option value="unlocks">按解锁数</option>
              <option value="rarity">按稀有度</option>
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
                setSortMode('first_seen_desc')
              }}
            >
              清空条件
            </button>
          )}
        </div>

        <div className="dex-toolbar dex-toolbar-secondary">
          <span className="dex-results">显示 {filteredEntries.length} 种 / 共 {dex.entries.length} 种</span>
        </div>
      </div>

      {/* Dex entries */}
      {dex.entries.length === 0 ? (
        <div className="card empty-dex">
          <div className="empty-icon"><MagnifyingGlass weight="bold" size={40} /></div>
          <p>还没有发现任何鸟类</p>
          <p className="hint">开始拍摄来解锁图鉴吧！</p>
        </div>
      ) : filteredEntries.length === 0 ? (
        <div className="card empty-dex">
          <div className="empty-icon"><MagnifyingGlass weight="bold" size={40} /></div>
          <p>没有符合当前条件的鸟类</p>
          <p className="hint">试试清空搜索或切换筛选条件</p>
        </div>
      ) : (
        <div className="dex-grid">
          {filteredEntries.map((entry) => (
            <button
              key={entry.bird_id}
              type="button"
              className={`card dex-entry badge-${entry.gameplay_rarity} ${entry.owned_card_count === 0 ? 'is-unowned' : ''}`}
              onClick={() => {
                setSelectedCard(null)
                setSelectedEntry(entry)
              }}
            >
              <div className="dex-entry-header">
                <span className="dex-bird-name">{entry.name_cn}</span>
                <span
                  className="iucn-badge"
                  style={{ background: IUCN_COLORS[entry.iucn_level] ?? '#999' }}
                >
                  {entry.iucn_level}
                </span>
              </div>
              <span className="dex-bird-en">{entry.name_en}</span>
              <div className="dex-meta">
                <span>动作 {entry.discovered_behavior_count}/{entry.total_behavior_count}</span>
                <span>解锁 {entry.unlocked_card_count}/{entry.total_unlock_count}</span>
              </div>
              <div className={`dex-entry-state ${entry.owned_card_count > 0 ? 'is-owned' : 'is-unowned'}`}>
                {entry.owned_card_count > 0 ? `当前持有 ${entry.owned_card_count} 张` : '已发现，当前未持有'}
              </div>
            </button>
          ))}
        </div>
      )}

      {selectedEntry && (
        <div className="dex-modal-backdrop" onClick={closeEntry}>
          <div className="card dex-modal" onClick={(event) => event.stopPropagation()}>
            <div className="dex-modal-header">
              <div>
                <div className="dex-modal-title-row">
                  <h3 className="dex-modal-title">{selectedEntry.name_cn}</h3>
                  <span
                    className="iucn-badge"
                    style={{ background: IUCN_COLORS[selectedEntry.iucn_level] ?? '#999' }}
                  >
                    {selectedEntry.iucn_level}
                  </span>
                </div>
                <p className="dex-modal-subtitle">{selectedEntry.name_en} · {selectedEntry.scientific_name}</p>
              </div>
              <button type="button" className="dex-close-button" onClick={closeEntry}>
                <X weight="bold" size={18} />
              </button>
            </div>

            <div className="dex-modal-progress">
              <span>已发现动作 {selectedEntry.discovered_behavior_count} / {selectedEntry.total_behavior_count}</span>
              <span>已解锁卡面 {selectedEntry.unlocked_card_count} / {selectedEntry.total_unlock_count}</span>
              <span>当前持有 {selectedEntry.owned_card_count} 张</span>
              <span>稀有度收集 {selectedEntry.discovered_rarities.length}</span>
            </div>

            <div className="dex-behavior-list">
              {selectedEntry.behaviors.map((behavior) => (
                <section key={behavior.behavior_id} className={`behavior-panel ${behavior.discovered ? '' : 'undiscovered'}`}>
                  <div className="behavior-panel-header">
                    <div>
                      <div className="behavior-name-row">
                        <h4 className="behavior-name">{behavior.name_cn}</h4>
                        <span className={`behavior-status ${behavior.discovered ? 'is-discovered' : 'is-undiscovered'}`}>
                          {behavior.discovered ? '已发现' : '未发现'}
                        </span>
                      </div>
                      <p className="behavior-name-en">{behavior.name_en}</p>
                    </div>
                  </div>

                  {behavior.cards.length === 0 ? (
                    <div className={`behavior-empty ${behavior.discovered ? 'is-discovered' : ''}`}>
                      {behavior.discovered ? '已发现该动作，当前未持有卡片' : '尚未发现该动作'}
                    </div>
                  ) : (
                    <div className="behavior-card-grid">
                      {behavior.cards.map((card) => (
                        <button
                          key={card.id}
                          type="button"
                          className={`behavior-card rarity-${card.card_rarity}`}
                          onClick={() => setSelectedCard(card)}
                        >
                          <div className="behavior-card-image">
                            {card.image_url ? (
                              <img src={card.image_url} alt={card.display_name} loading="lazy" />
                            ) : (
                              <div className="behavior-card-placeholder">
                                <Image weight="bold" size={24} />
                                <span>图片准备中</span>
                              </div>
                            )}
                          </div>
                          <div className="behavior-card-info">
                            <div className="behavior-card-name">{card.display_name}</div>
                            <div className="behavior-card-meta">
                              <span>{card.card_rarity}</span>
                              <span>{formatRarityScore(card.rarity_score)}</span>
                              <span>{formatPhotoFileSize(card.file_size)}</span>
                              <span>×{card.quantity}</span>
                            </div>
                            <div className="behavior-card-action">
                              <MagnifyingGlassPlus weight="bold" size={14} /> 查看大图
                            </div>
                          </div>
                        </button>
                      ))}
                    </div>
                  )}
                </section>
              ))}
            </div>

            {selectedCard && (
              <div className="dex-lightbox" onClick={() => setSelectedCard(null)}>
                <div className="card dex-lightbox-content" onClick={(event) => event.stopPropagation()}>
                  <button type="button" className="dex-close-button lightbox-close" onClick={() => setSelectedCard(null)}>
                    <X weight="bold" size={18} />
                  </button>
                  <div className="dex-lightbox-image">
                    {selectedCard.image_url ? (
                      <img src={selectedCard.image_url} alt={selectedCard.display_name} />
                    ) : (
                      <div className="behavior-card-placeholder large">
                        <Image weight="bold" size={36} />
                        <span>图片准备中</span>
                      </div>
                    )}
                  </div>
                  <div className="dex-lightbox-meta">
                    <h4>{selectedCard.display_name}</h4>
                    <p>
                      稀有度 {selectedCard.card_rarity} · 评分 {formatRarityScore(selectedCard.rarity_score)} · 文件 {formatPhotoFileSize(selectedCard.file_size)} · 数量 ×{selectedCard.quantity}
                    </p>
                    <p>点赞 {selectedCard.like_value} · 硬盘售价 {selectedCard.money_value}</p>
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
