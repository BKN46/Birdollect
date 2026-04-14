import { useEffect, useState } from 'react'
import { Coins, Crown, Star, ThumbsUp, Trophy } from '@phosphor-icons/react'
import { api } from '../services/api'
import type { RankingsData } from '../types'
import './RankingsPage.css'

export default function RankingsPage() {
  const [data, setData] = useState<RankingsData | null>(null)
  const [loading, setLoading] = useState(true)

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

  const topThree = data.entries.slice(0, 3)
  const remainingEntries = data.entries.slice(3)

  return (
    <div className="rankings-page">
      <h2 className="page-title"><Trophy weight="bold" size={20} /> 全服排行</h2>

      <div className="card rankings-overview">
        <div>
          <div className="rankings-overview-label">我的当前排名</div>
          <div className="rankings-overview-rank">#{data.player_rank || '-'}</div>
        </div>
        <div className="rankings-overview-meta">共 {data.total_players} 位摄影师</div>
      </div>

      <section className="rankings-podium">
        {topThree.map((entry) => (
          <article key={entry.player_id} className={`card podium-card podium-rank-${entry.rank} ${entry.is_self ? 'is-self' : ''}`}>
            <div className="podium-rank-label">NO.{entry.rank}</div>
            <div className="podium-title-row">
              <h3>{entry.username}</h3>
              {entry.is_self && <span className="ranking-self-tag">你</span>}
            </div>
            <div className="podium-score"><Crown weight="bold" size={14} /> 综合分 {entry.leaderboard_score}</div>
            <div className="podium-stats-grid">
              <span><Star weight="bold" size={14} /> 技能总等级 {entry.skill_total_level}</span>
              <span><ThumbsUp weight="bold" size={14} /> 点赞 {entry.likes}</span>
              <span><Coins weight="bold" size={14} /> 财富 {entry.wealth}</span>
              <span>收藏率 {entry.collection_ratio}%</span>
            </div>
            <div className="ranking-best-card">
              {entry.best_card
                ? `最高评分卡：${entry.best_card.display_name} · ${entry.best_card.card_rarity} · ${entry.best_card.rarity_score}分`
                : '最高评分卡：暂无'}
            </div>
          </article>
        ))}
      </section>

      <section className="rankings-list">
        {remainingEntries.map((entry) => (
          <article key={entry.player_id} className={`card ranking-row ${entry.is_self ? 'is-self' : ''}`}>
            <div className="ranking-rank">#{entry.rank}</div>
            <div className="ranking-body">
              <div className="ranking-title-row">
                <strong>{entry.username}</strong>
                {entry.is_self && <span className="ranking-self-tag">你</span>}
                <span className="ranking-total-score">综合分 {entry.leaderboard_score}</span>
              </div>
              <div className="ranking-stats-grid">
                <span><Star weight="bold" size={14} /> 技能总等级 {entry.skill_total_level}</span>
                <span><ThumbsUp weight="bold" size={14} /> 点赞 {entry.likes}</span>
                <span><Coins weight="bold" size={14} /> 财富 {entry.wealth}</span>
                <span>收藏率 {entry.collection_ratio}%</span>
              </div>
              <div className="ranking-best-card">
                {entry.best_card
                  ? `最高评分卡：${entry.best_card.display_name} · ${entry.best_card.card_rarity} · ${entry.best_card.rarity_score}分`
                  : '最高评分卡：暂无'}
              </div>
            </div>
          </article>
        ))}
      </section>
    </div>
  )
}