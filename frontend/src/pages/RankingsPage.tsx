import { useEffect, useState } from 'react'
import { BookOpen, Coins, Crown, ImageSquare, Star, ThumbsUp, Trophy, X } from '@phosphor-icons/react'
import type { Icon } from '@phosphor-icons/react'
import { api } from '../services/api'
import type { RankingEntry, RankingsData, TodayTopCardEntry } from '../types'
import './RankingsPage.css'

type RankingBoardId = 'overall' | 'skills' | 'likes' | 'wealth' | 'collection' | 'best_card'

const MAX_VISIBLE_RANKINGS = 30

const RARITY_LABELS: Record<string, string> = {
  normal: '普通',
  silver: '银牌',
  gold: '金牌',
  competition: '竞赛级',
  collection: '收藏级',
}

interface RankingBoardDefinition {
  id: RankingBoardId
  label: string
  myRankLabel: string
  icon: Icon
  sorters: Array<(entry: RankingEntry) => number>
  formatPrimary: (entry: RankingEntry) => string
}

interface RankedBoardEntry extends RankingEntry {
  boardRank: number
}

function getBestCardScore(entry: RankingEntry): number {
  return entry.best_card?.rarity_score ?? 0
}

const BOARD_DEFINITIONS: RankingBoardDefinition[] = [
  {
    id: 'overall',
    label: '综合榜',
    myRankLabel: '我的综合排名',
    icon: Trophy,
    sorters: [
      (entry) => entry.leaderboard_score,
      (entry) => entry.collection_ratio,
      (entry) => entry.skill_total_level,
      (entry) => entry.likes,
      (entry) => entry.wealth,
      getBestCardScore,
    ],
    formatPrimary: (entry) => `综合分 ${entry.leaderboard_score}`,
  },
  {
    id: 'skills',
    label: '技能榜',
    myRankLabel: '我的技能等级排名',
    icon: Star,
    sorters: [
      (entry) => entry.skill_total_level,
      (entry) => entry.leaderboard_score,
      (entry) => entry.collection_ratio,
      (entry) => entry.likes,
      (entry) => entry.wealth,
      getBestCardScore,
    ],
    formatPrimary: (entry) => `技能总等级 ${entry.skill_total_level}`,
  },
  {
    id: 'likes',
    label: '点赞榜',
    myRankLabel: '我的总点赞排名',
    icon: ThumbsUp,
    sorters: [
      (entry) => entry.likes,
      (entry) => entry.leaderboard_score,
      (entry) => entry.collection_ratio,
      (entry) => entry.skill_total_level,
      (entry) => entry.wealth,
      getBestCardScore,
    ],
    formatPrimary: (entry) => `总点赞 ${entry.likes}`,
  },
  {
    id: 'wealth',
    label: '现金榜',
    myRankLabel: '我的钱包排名',
    icon: Coins,
    sorters: [
      (entry) => entry.wealth,
      (entry) => entry.leaderboard_score,
      (entry) => entry.collection_ratio,
      (entry) => entry.skill_total_level,
      (entry) => entry.likes,
      getBestCardScore,
    ],
    formatPrimary: (entry) => `财富 ${entry.wealth}`,
  },
  {
    id: 'collection',
    label: '收藏榜',
    myRankLabel: '我的收藏比例排名',
    icon: BookOpen,
    sorters: [
      (entry) => entry.collection_ratio,
      (entry) => entry.leaderboard_score,
      (entry) => entry.skill_total_level,
      (entry) => entry.likes,
      (entry) => entry.wealth,
      getBestCardScore,
    ],
    formatPrimary: (entry) => `收藏率 ${entry.collection_ratio}%`,
  },
  {
    id: 'best_card',
    label: '高分卡榜',
    myRankLabel: '我的最高评分卡排名',
    icon: ImageSquare,
    sorters: [
      getBestCardScore,
      (entry) => entry.leaderboard_score,
      (entry) => entry.collection_ratio,
      (entry) => entry.skill_total_level,
      (entry) => entry.likes,
      (entry) => entry.wealth,
    ],
    formatPrimary: (entry) => {
      const bestCardScore = getBestCardScore(entry)
      return bestCardScore > 0 ? `最高评分卡 ${bestCardScore}分` : '最高评分卡 暂无'
    },
  },
]

function getBoardDefinition(boardId: RankingBoardId): RankingBoardDefinition {
  return BOARD_DEFINITIONS.find((board) => board.id === boardId) ?? BOARD_DEFINITIONS[0]!
}

function buildBoardEntries(entries: RankingEntry[], boardId: RankingBoardId): RankedBoardEntry[] {
  const board = getBoardDefinition(boardId)

  return [...entries]
    .sort((left, right) => {
      for (const sorter of board.sorters) {
        const diff = sorter(right) - sorter(left)
        if (diff !== 0) {
          return diff
        }
      }
      return left.player_id - right.player_id
    })
    .map((entry, index) => ({
      ...entry,
      boardRank: index + 1,
    }))
}

function formatBestCardSummary(entry: RankingEntry): string {
  return entry.best_card
    ? `最高评分卡：${entry.best_card.display_name} · ${entry.best_card.card_rarity} · ${entry.best_card.rarity_score}分`
    : '最高评分卡：暂无'
}

function formatTodayCardSummary(entry: TodayTopCardEntry): string {
  return `${RARITY_LABELS[entry.card_rarity]} · ${entry.rarity_score}分`
}

function getTodayTopCardKey(entry: TodayTopCardEntry): string {
  return `${entry.player_id}-${entry.bird_id}-${entry.behavior_id}-${entry.template_number}-${entry.card_rarity}-${entry.captured_at}`
}

function formatTodayCardCapturedAt(timestamp: string): string {
  const date = new Date(timestamp)
  if (Number.isNaN(date.getTime())) {
    return timestamp
  }

  return new Intl.DateTimeFormat('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(date)
}

export default function RankingsPage() {
  const [data, setData] = useState<RankingsData | null>(null)
  const [loading, setLoading] = useState(true)
  const [activeBoardId, setActiveBoardId] = useState<RankingBoardId>('overall')
  const [previewCardKey, setPreviewCardKey] = useState<string | null>(null)

  const previewCard = data && previewCardKey
    ? data.today_top_cards.find((card) => getTodayTopCardKey(card) === previewCardKey) ?? null
    : null
  const previewCardRank = previewCard && data
    ? data.today_top_cards.findIndex((card) => getTodayTopCardKey(card) === previewCardKey) + 1
    : null

  useEffect(() => {
    let disposed = false

    const load = async () => {
      try {
        const rankings = await api.getRankings()
        if (!disposed) {
          setData(rankings)
        }
      } catch {
        if (!disposed) {
          setData(null)
        }
      } finally {
        if (!disposed) {
          setLoading(false)
        }
      }
    }

    void load()
    const timer = window.setInterval(() => {
      void load()
    }, 30000)

    return () => {
      disposed = true
      window.clearInterval(timer)
    }
  }, [])

  useEffect(() => {
    if (!previewCardKey) {
      return
    }

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setPreviewCardKey(null)
      }
    }

    window.addEventListener('keydown', handleKeyDown)
    return () => {
      window.removeEventListener('keydown', handleKeyDown)
    }
  }, [previewCardKey])

  useEffect(() => {
    if (previewCardKey && !previewCard && !loading) {
      setPreviewCardKey(null)
    }
  }, [loading, previewCard, previewCardKey])

  if (loading) {
    return <div className="loading">加载中...</div>
  }

  if (!data) {
    return (
      <div className="rankings-page">
        <div className="card rankings-empty">排行榜暂时不可用</div>
      </div>
    )
  }

  const activeBoard = getBoardDefinition(activeBoardId)
  const activeBoardEntries = buildBoardEntries(data.entries, activeBoard.id)
  const currentEntry = activeBoardEntries.find((entry) => entry.is_self) ?? null
  const visibleBoardEntries = activeBoardEntries.slice(0, MAX_VISIBLE_RANKINGS)
  const topThree = visibleBoardEntries.slice(0, 3)
  const remainingEntries = visibleBoardEntries.slice(3)
  const ActiveBoardIcon = activeBoard.icon
  const activePlayerRank = currentEntry?.boardRank ?? (activeBoard.id === 'overall' ? data.player_rank : null)

  if (visibleBoardEntries.length === 0) {
    return (
      <div className="rankings-page">
        <div className="card rankings-empty">排行榜暂时还没有摄影师入榜</div>
      </div>
    )
  }

  return (
    <div className="rankings-page">
      <h2 className="page-title"><Trophy weight="bold" size={20} /> 全服排行</h2>

      <section className="card rankings-board-switcher">
        <div className="rankings-today-top-header">
          <div>
            <div className="rankings-overview-label">今日前五高分卡片</div>
            {/* <div className="rankings-board-hint">按今日拍到的卡片评分排序，同分时较晚拍摄优先。</div> */}
          </div>
        </div>
        {data.today_top_cards.length === 0 ? (
          <div className="rankings-today-empty">今天还没有高分卡片上榜。</div>
        ) : (
          <div className="rankings-today-card-list">
            {data.today_top_cards.map((card, index) => (
              <article key={getTodayTopCardKey(card)} className="rankings-today-card">
                <div className="rankings-today-rank">#{index + 1}</div>
                <button
                  type="button"
                  className="rankings-today-art rankings-today-art-button"
                  onClick={() => setPreviewCardKey(getTodayTopCardKey(card))}
                  aria-label={`查看 ${card.display_name} 大图`}
                  aria-haspopup="dialog"
                >
                  {card.image_url ? (
                    <img src={card.image_url} alt={card.display_name} loading="lazy" />
                  ) : (
                    <div className="rankings-today-art-placeholder">
                      <ImageSquare weight="bold" size={24} />
                      <span>准备中</span>
                    </div>
                  )}
                </button>
                <div className="rankings-today-body">
                  <div className="rankings-today-title">{card.display_name}</div>
                  <div className="rankings-today-meta">{card.username} · {formatTodayCardSummary(card)}</div>
                  {/* <div className="rankings-today-time">拍摄时间 {formatTodayCardTime(card.captured_at)}</div> */}
                </div>
              </article>
            ))}
          </div>
        )}
      </section>

      <section className="card rankings-board-switcher">
        <div className="rankings-board-scroller">
          {BOARD_DEFINITIONS.map((board) => {
            const BoardIcon = board.icon
            return (
              <button
                key={board.id}
                type="button"
                className={`rankings-board-btn ${board.id === activeBoard.id ? 'active' : ''}`}
                onClick={() => setActiveBoardId(board.id)}
              >
                <BoardIcon weight="bold" size={16} />
                <span>{board.label}</span>
              </button>
            )
          })}
        </div>
        <div className="rankings-board-hint">切换综合榜和单项榜，查看不同成长方向的全服排名。</div>
      </section>

      <div className="card rankings-overview">
        <div>
          <div className="rankings-overview-label">{activeBoard.myRankLabel}</div>
          <div className="rankings-overview-rank">#{activePlayerRank ?? '-'}</div>
        </div>
        <div className="rankings-overview-side">
          <div className="rankings-overview-meta">共 {data.total_players} 位摄影师</div>
          <div className="rankings-overview-board"><ActiveBoardIcon weight="bold" size={14} /> {activeBoard.label}</div>
        </div>
      </div>

      <section className="rankings-podium">
        {topThree.map((entry) => (
          <article key={entry.player_id} className={`card podium-card podium-rank-${entry.boardRank} ${entry.is_self ? 'is-self' : ''}`}>
            <div className="podium-rank-label">NO.{entry.boardRank}</div>
            <div className="podium-title-row">
              <h3>{entry.username}</h3>
              {entry.is_self && <span className="ranking-self-tag">你</span>}
            </div>
            <div className="podium-score-block">
              <div className="podium-score"><ActiveBoardIcon weight="bold" size={14} /> {activeBoard.formatPrimary(entry)}</div>
              {activeBoard.id !== 'overall' && <div className="podium-secondary-score"><Crown weight="bold" size={13} /> 综合分 {entry.leaderboard_score}</div>}
            </div>
            <div className="podium-stats-grid">
              <span><Star weight="bold" size={14} /> 技能总等级 {entry.skill_total_level}</span>
              <span><ThumbsUp weight="bold" size={14} /> 点赞 {entry.likes}</span>
              <span><Coins weight="bold" size={14} /> 财富 {entry.wealth}</span>
              <span>收藏率 {entry.collection_ratio}%</span>
            </div>
            <div className="ranking-best-card">{formatBestCardSummary(entry)}</div>
          </article>
        ))}
      </section>

      <section className="rankings-list">
        {remainingEntries.map((entry) => (
          <article key={entry.player_id} className={`card ranking-row ${entry.is_self ? 'is-self' : ''}`}>
            <div className="ranking-rank">#{entry.boardRank}</div>
            <div className="ranking-body">
              <div className="ranking-title-row">
                <strong>{entry.username}</strong>
                {entry.is_self && <span className="ranking-self-tag">你</span>}
              </div>
              <div className="ranking-score-block">
                <div className="ranking-total-score"><ActiveBoardIcon weight="bold" size={14} /> {activeBoard.formatPrimary(entry)}</div>
                {activeBoard.id !== 'overall' && <div className="ranking-secondary-score"><Crown weight="bold" size={13} /> 综合分 {entry.leaderboard_score}</div>}
              </div>
              <div className="ranking-stats-grid">
                <span><Star weight="bold" size={14} /> 技能总等级 {entry.skill_total_level}</span>
                <span><ThumbsUp weight="bold" size={14} /> 点赞 {entry.likes}</span>
                <span><Coins weight="bold" size={14} /> 财富 {entry.wealth}</span>
                <span>收藏率 {entry.collection_ratio}%</span>
              </div>
              <div className="ranking-best-card">{formatBestCardSummary(entry)}</div>
            </div>
          </article>
        ))}
      </section>

      {previewCard && (
        <div className="rankings-lightbox" onClick={() => setPreviewCardKey(null)}>
          <div
            className="card rankings-lightbox-content"
            role="dialog"
            aria-modal="true"
            aria-label={previewCard.display_name}
            onClick={(event) => event.stopPropagation()}
          >
            <button type="button" className="rankings-lightbox-close" onClick={() => setPreviewCardKey(null)}>
              <X weight="bold" size={18} />
            </button>
            <div className="rankings-lightbox-image">
              {previewCard.image_url ? (
                <img src={previewCard.image_url} alt={previewCard.display_name} />
              ) : (
                <div className="rankings-lightbox-placeholder">
                  <span className="rankings-lightbox-placeholder-icon"><ImageSquare weight="bold" size={36} /></span>
                  <span className="rankings-lightbox-placeholder-text">图片准备中</span>
                </div>
              )}
            </div>
            <div className="rankings-lightbox-meta">
              <h4>{previewCard.display_name}</h4>
              <p>今日第 {previewCardRank ?? '-'} 名 · {previewCard.username}</p>
              <p>{formatTodayCardSummary(previewCard)} · 拍摄于 {formatTodayCardCapturedAt(previewCard.captured_at)}</p>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}