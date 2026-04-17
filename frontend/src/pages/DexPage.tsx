/** Dex page - Bird collection progress */

import { useEffect, useState } from 'react'
import { usePlayerStore } from '../stores/playerStore'
import { api } from '../services/api'
import { BookOpen, Image, MagnifyingGlass, MagnifyingGlassPlus, X, Copy, WarningCircle, Trophy } from '@phosphor-icons/react'
import { IUCN_COLORS, formatPhotoFileSize } from '../types'
import type { AchievementProgressData, DexCard, DexEntry } from '../types'
import BirdArtIssueDialog, { type BirdArtIssueTarget } from '../components/BirdArtIssueDialog'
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
const DEX_VIEW_STORAGE_KEY = 'birdollect_dex_view'

type DexSortMode = 'first_seen_desc' | 'first_seen_asc' | 'bird' | 'unlocks' | 'rarity'
type DexTab = 'dex' | 'achievements'

interface DexViewState {
  behaviorFilter: string
  rarityFilter: string
  taxonomyOrderFilter: string
  taxonomyFamilyFilter: string
  sortMode: DexSortMode
}

const VALID_DEX_SORT_MODES: readonly DexSortMode[] = ['first_seen_desc', 'first_seen_asc', 'bird', 'unlocks', 'rarity']
const DEFAULT_DEX_VIEW_STATE: DexViewState = {
  behaviorFilter: 'all',
  rarityFilter: 'all',
  taxonomyOrderFilter: 'all',
  taxonomyFamilyFilter: 'all',
  sortMode: 'first_seen_desc',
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

function formatTaxonomySummary(entry: Pick<DexEntry, 'taxonomy_order_cn' | 'taxonomy_family_cn' | 'taxonomy_genus'>): string {
  return [
    entry.taxonomy_order_cn,
    entry.taxonomy_family_cn,
    entry.taxonomy_genus ? `${entry.taxonomy_genus} 属` : '',
  ].filter(Boolean).join(' · ')
}

function isDexSortMode(value: string): value is DexSortMode {
  return (VALID_DEX_SORT_MODES as readonly string[]).includes(value)
}

function loadDexViewState(): DexViewState {
  if (typeof window === 'undefined') {
    return DEFAULT_DEX_VIEW_STATE
  }

  try {
    const raw = window.localStorage.getItem(DEX_VIEW_STORAGE_KEY)
    if (!raw) {
      return DEFAULT_DEX_VIEW_STATE
    }

    const parsed = JSON.parse(raw) as Partial<DexViewState>
    return {
      behaviorFilter: typeof parsed.behaviorFilter === 'string' ? parsed.behaviorFilter : DEFAULT_DEX_VIEW_STATE.behaviorFilter,
      rarityFilter: typeof parsed.rarityFilter === 'string' ? parsed.rarityFilter : DEFAULT_DEX_VIEW_STATE.rarityFilter,
      taxonomyOrderFilter: typeof parsed.taxonomyOrderFilter === 'string' ? parsed.taxonomyOrderFilter : DEFAULT_DEX_VIEW_STATE.taxonomyOrderFilter,
      taxonomyFamilyFilter: typeof parsed.taxonomyFamilyFilter === 'string' ? parsed.taxonomyFamilyFilter : DEFAULT_DEX_VIEW_STATE.taxonomyFamilyFilter,
      sortMode: typeof parsed.sortMode === 'string' && isDexSortMode(parsed.sortMode)
        ? parsed.sortMode
        : DEFAULT_DEX_VIEW_STATE.sortMode,
    }
  } catch {
    return DEFAULT_DEX_VIEW_STATE
  }
}

function persistDexViewState(state: DexViewState): void {
  if (typeof window === 'undefined') {
    return
  }

  try {
    window.localStorage.setItem(DEX_VIEW_STORAGE_KEY, JSON.stringify(state))
  } catch {
    // Ignore storage failures so the page keeps working in restricted environments.
  }
}

export default function DexPage() {
  const player = usePlayerStore((s) => s.player)
  const dex = usePlayerStore((s) => s.dexData)
  const dexLoaded = usePlayerStore((s) => s.dexLoaded)
  const recentTicks = usePlayerStore((s) => s.recentTicks)
  const setDexData = usePlayerStore((s) => s.setDexData)
  const addToast = usePlayerStore((s) => s.addToast)
  const [initialViewState] = useState<DexViewState>(() => loadDexViewState())
  const [loading, setLoading] = useState(() => !dexLoaded)
  const [selectedEntry, setSelectedEntry] = useState<DexEntry | null>(null)
  const [selectedCard, setSelectedCard] = useState<DexCard | null>(null)
  const [isIssueDialogOpen, setIsIssueDialogOpen] = useState(false)
  const [activeTab, setActiveTab] = useState<DexTab>('dex')
  const [achievementData, setAchievementData] = useState<AchievementProgressData | null>(null)
  const [achievementLoading, setAchievementLoading] = useState(false)
  const [searchQuery, setSearchQuery] = useState('')
  const [behaviorFilter, setBehaviorFilter] = useState(initialViewState.behaviorFilter)
  const [rarityFilter, setRarityFilter] = useState(initialViewState.rarityFilter)
  const [taxonomyOrderFilter, setTaxonomyOrderFilter] = useState(initialViewState.taxonomyOrderFilter)
  const [taxonomyFamilyFilter, setTaxonomyFamilyFilter] = useState(initialViewState.taxonomyFamilyFilter)
  const [sortMode, setSortMode] = useState<DexSortMode>(initialViewState.sortMode)
  const latestTickAt = recentTicks[0]?.occurred_at ?? ''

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

  useEffect(() => {
    if (!selectedEntry) {
      setIsIssueDialogOpen(false)
    }
  }, [selectedEntry])

  useEffect(() => {
    if (activeTab === 'dex') {
      return
    }

    setSelectedCard(null)
    setSelectedEntry(null)
    setIsIssueDialogOpen(false)
  }, [activeTab])

  useEffect(() => {
    if (activeTab !== 'achievements' || !player) {
      return
    }

    let cancelled = false

    const loadAchievementData = async () => {
      if (!achievementData) {
        setAchievementLoading(true)
      }

      try {
        const data = await api.getHomeData()
        if (cancelled) {
          return
        }
        setAchievementData(data.achievements)
        for (const rewardEvent of data.reward_events) {
          addToast(`${rewardEvent.title} +${rewardEvent.reward_money}金`, 'success')
        }
      } catch (error) {
        if (!cancelled) {
          addToast(error instanceof Error ? error.message : '成就数据加载失败', 'error')
        }
      } finally {
        if (!cancelled) {
          setAchievementLoading(false)
        }
      }
    }

    void loadAchievementData()

    return () => {
      cancelled = true
    }
  }, [activeTab, player?.id, player?.likes, latestTickAt])

  useEffect(() => {
    persistDexViewState({
      behaviorFilter,
      rarityFilter,
      taxonomyOrderFilter,
      taxonomyFamilyFilter,
      sortMode,
    })
  }, [behaviorFilter, rarityFilter, taxonomyOrderFilter, taxonomyFamilyFilter, sortMode])
  const dexEntries = dex?.entries ?? []
  const normalizedSearch = searchQuery.trim().toLowerCase()
  const behaviorOptions = Array.from(
    new Map(
      dexEntries.flatMap((entry) =>
        entry.behaviors
          .filter((behavior) => behavior.discovered)
          .map((behavior) => [behavior.behavior_id, behavior.name_cn] as const),
      ),
    ).entries(),
  ).sort((left, right) => left[1].localeCompare(right[1], 'zh-Hans-CN'))

  const taxonomyOrderOptions = Array.from(
    new Map(
      dexEntries
        .filter((entry) => entry.taxonomy_order && entry.taxonomy_order_cn)
        .map((entry) => [entry.taxonomy_order, entry.taxonomy_order_cn]),
    ).entries(),
  ).sort((left, right) => left[1].localeCompare(right[1], 'zh-Hans-CN'))

  const taxonomyFamilyOptions = Array.from(
    new Map(
      dexEntries
        .filter((entry) => taxonomyOrderFilter === 'all' || entry.taxonomy_order === taxonomyOrderFilter)
        .filter((entry) => entry.taxonomy_family && entry.taxonomy_family_cn)
        .map((entry) => [entry.taxonomy_family, entry.taxonomy_family_cn]),
    ).entries(),
  ).sort((left, right) => left[1].localeCompare(right[1], 'zh-Hans-CN'))

  useEffect(() => {
    if (taxonomyFamilyFilter === 'all') {
      return
    }
    const hasMatchingFamily = taxonomyFamilyOptions.some(([family]) => family === taxonomyFamilyFilter)
    if (!hasMatchingFamily) {
      setTaxonomyFamilyFilter('all')
    }
  }, [taxonomyFamilyFilter, taxonomyFamilyOptions])

  if (loading && dexEntries.length === 0) return <div className="loading">加载中...</div>
  if (!dex) return null

  const parseSeenAt = (value: string) => {
    const parsed = Date.parse(value)
    return Number.isNaN(parsed) ? 0 : parsed
  }

  const filteredEntries = [...dexEntries]
    .filter((entry) => {
      if (!normalizedSearch) {
        return true
      }
      const haystack = [
        entry.name_cn,
        entry.name_en,
        entry.scientific_name,
        entry.taxonomy_order_cn,
        entry.taxonomy_family_cn,
        entry.taxonomy_genus,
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
    .filter((entry) => taxonomyOrderFilter === 'all' || entry.taxonomy_order === taxonomyOrderFilter)
    .filter((entry) => taxonomyFamilyFilter === 'all' || entry.taxonomy_family === taxonomyFamilyFilter)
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

  const hasActiveFilters = normalizedSearch.length > 0
    || behaviorFilter !== 'all'
    || rarityFilter !== 'all'
    || taxonomyOrderFilter !== 'all'
    || taxonomyFamilyFilter !== 'all'
    || sortMode !== 'first_seen_desc'

  const closeEntry = () => {
    setIsIssueDialogOpen(false)
    setSelectedCard(null)
    setSelectedEntry(null)
  }

  const formatRarityScore = (score: number) => `${Math.round(score)}分`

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

  const selectedEntryIssueTargets: BirdArtIssueTarget[] = selectedEntry
    ? selectedEntry.behaviors.flatMap((behavior) =>
        behavior.cards
          .filter((card) => card.image_url)
          .map((card) => ({
            birdId: selectedEntry.bird_id,
            birdNameCn: selectedEntry.name_cn,
            behaviorId: behavior.behavior_id,
            behaviorNameCn: behavior.name_cn,
            templateNumber: card.template_number,
            displayName: card.display_name,
            imageUrl: card.image_url as string,
          })),
      )
    : []

  const achievementCompletionRate = achievementData && achievementData.total_count > 0
    ? Math.round((achievementData.completed_count / achievementData.total_count) * 100)
    : 0

  return (
    <div className="dex-page">
      <h2 className="page-title"><BookOpen weight="bold" size={20} /> 鸟类图鉴</h2>

      <div className="card dex-tab-bar">
        <button
          type="button"
          className={`dex-tab-button ${activeTab === 'dex' ? 'active' : ''}`}
          onClick={() => setActiveTab('dex')}
        >
          <BookOpen weight="bold" size={16} /> 图鉴
        </button>
        <button
          type="button"
          className={`dex-tab-button ${activeTab === 'achievements' ? 'active' : ''}`}
          onClick={() => setActiveTab('achievements')}
        >
          <Trophy weight="bold" size={16} /> 成就
        </button>
      </div>

      {activeTab === 'dex' ? (
        <>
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
                <span>玩法稀有度</span>
                <select value={rarityFilter} onChange={(event) => setRarityFilter(event.target.value)}>
                  <option value="all">全部稀有度</option>
                  {Object.entries(GAMEPLAY_RARITY_LABELS).map(([rarity, label]) => (
                    <option key={rarity} value={rarity}>{label}</option>
                  ))}
                </select>
              </label>

              <label className="dex-select-field">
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

              <label className="dex-select-field">
                <span>鸟类科</span>
                <select value={taxonomyFamilyFilter} onChange={(event) => setTaxonomyFamilyFilter(event.target.value)}>
                  <option value="all">全部鸟类科</option>
                  {taxonomyFamilyOptions.map(([family, familyCn]) => (
                    <option key={family} value={family}>{familyCn}</option>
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
                    setTaxonomyOrderFilter('all')
                    setTaxonomyFamilyFilter('all')
                    setSortMode('first_seen_desc')
                  }}
                >
                  清空条件
                </button>
              )}
            </div>

            <div className="dex-toolbar dex-toolbar-secondary">
              <span className="dex-results">显示 {filteredEntries.length} 种 / 共 {dexEntries.length} 种</span>
            </div>
          </div>

          {dexEntries.length === 0 ? (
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
                    <div className="dex-entry-badges">
                      <span className={`dex-gameplay-rarity-badge is-${entry.gameplay_rarity}`}>
                        {GAMEPLAY_RARITY_LABELS[entry.gameplay_rarity] ?? entry.gameplay_rarity}
                      </span>
                      <span
                        className="iucn-badge"
                        style={{ background: IUCN_COLORS[entry.iucn_level] ?? '#999' }}
                      >
                        {entry.iucn_level}
                      </span>
                    </div>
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
        </>
      ) : (
        <>
          <div className="card dex-progress dex-achievement-summary">
            <div className="progress-circle">
              <span className="progress-number">{achievementData?.completed_count ?? 0}</span>
              <span className="progress-total">/ {achievementData?.total_count ?? 0}</span>
            </div>
            <div className="progress-bar-container">
              <div className="supply-track">
                <div
                  className="supply-fill"
                  style={{
                    width: `${achievementCompletionRate}%`,
                    background: 'linear-gradient(90deg, var(--color-moss), var(--color-lake))',
                  }}
                />
              </div>
              <span className="progress-percent">{achievementLoading ? '正在同步进度…' : `${achievementCompletionRate}% 完成`}</span>
              <span className="dex-achievement-note">成就奖励为一次性金钱奖励，完成后自动发放。</span>
            </div>
          </div>

          {!achievementData && achievementLoading ? (
            <div className="card dex-achievement-empty">正在加载成就…</div>
          ) : achievementData && achievementData.items.length > 0 ? (
            <div className="dex-achievement-list">
              {achievementData.items.map((achievement) => {
                const clampedProgress = Math.min(achievement.progress_value, achievement.target_value)

                return (
                  <article
                    key={achievement.id}
                    className={`card dex-achievement-item ${achievement.is_awarded ? 'is-awarded' : achievement.is_completed ? 'is-completed' : ''}`}
                  >
                    <div className="dex-achievement-top-row">
                      <div style={{display: 'flex', flexDirection: 'row', width: '100%', justifyContent: 'space-between'}}>
                        <div>{achievement.name_cn}</div>
                        <span className="dex-achievement-progress-value">{clampedProgress}/{achievement.target_value}</span>
                      </div>
                      <p className="dex-achievement-desc">{achievement.description}</p>
                      <div style={{display: 'flex', flexDirection: 'row', width: '100%', justifyContent: 'space-between'}}>
                        <span className="dex-achievement-reward">+{achievement.reward_money}金</span>
                        <div className="dex-achievement-status">
                          {achievement.is_awarded ? '已完成' : achievement.is_completed ? '已完成，等待同步' : '进行中'}
                        </div>
                      </div>
                    </div>
                    <div className="dex-achievement-progress-row">
                    </div>
                    
                  </article>
                )
              })}
            </div>
          ) : (
            <div className="card dex-achievement-empty">成就暂不可用</div>
          )}
        </>
      )}

      {activeTab === 'dex' && selectedEntry && (
        <div className="dex-modal-backdrop" onClick={closeEntry}>
          <div className="card dex-modal" onClick={(event) => event.stopPropagation()}>
            <div className="dex-modal-header">
              <div>
                <div className="dex-modal-title-row">
                  <h3 className="dex-modal-title">{selectedEntry.name_cn}</h3>
                  <button
                    type="button"
                    className="report-bird-button"
                    onClick={() => setIsIssueDialogOpen(true)}
                    disabled={selectedEntryIssueTargets.length === 0}
                  >
                    <WarningCircle weight="bold" size={14} /> 报告图片存在错误
                  </button>
                  <button
                    type="button"
                    className="copy-bird-button"
                    onClick={() => void handleCopyBirdName(selectedEntry.name_cn)}
                  >
                    <Copy weight="bold" size={14} /> 复制鸟名
                  </button>
                  <span
                    className="iucn-badge"
                    style={{ background: IUCN_COLORS[selectedEntry.iucn_level] ?? '#999' }}
                  >
                    {selectedEntry.iucn_level}
                  </span>
                </div>
                <p className="dex-modal-subtitle">{selectedEntry.name_en} · {selectedEntry.scientific_name}</p>
                <div className="dex-modal-taxonomy-row">
                  <span>{formatTaxonomySummary(selectedEntry)}</span>
                  {selectedEntry.encyclopedia_url && (
                    <a
                      href={`https://baike.baidu.com/search?word=${selectedEntry.name_cn}`}
                      target="_blank"
                      rel="noreferrer"
                      className="dex-encyclopedia-link"
                    >
                      百科
                    </a>
                  )}
                </div>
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

            {isIssueDialogOpen && selectedEntryIssueTargets.length > 0 && (
              <BirdArtIssueDialog
                targets={selectedEntryIssueTargets}
                onClose={() => setIsIssueDialogOpen(false)}
              />
            )}
          </div>
        </div>
      )}
    </div>
  )
}
