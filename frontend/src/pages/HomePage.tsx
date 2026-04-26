/** Home page - Current shooting status and tick results */

import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { usePlayerStore } from '../stores/playerStore'
import { api } from '../services/api'
import { HOME_REGION_NAMES, formatCarryWeight, formatStorage } from '../types'
import type { HomeData, HomeRegion } from '../types'
import { House, Car, Camera, BatteryFull, CookingPot, HardDrive, ThumbsUp, Coins, MapTrifold, Bird, CheckCircle, Backpack, MapPin } from '@phosphor-icons/react'
import './HomePage.css'

const STATE_LABELS: Record<string, { icon: React.ReactNode; label: string }> = {
  home: { icon: <House weight="bold" size={16} />, label: '在家中' },
  traveling: { icon: <Car weight="bold" size={16} />, label: '旅途中' },
  shooting: { icon: <Camera weight="bold" size={16} />, label: '拍摄中' },
  returning: { icon: <House weight="bold" size={16} />, label: '返程中' },
}

function formatTickTime(occurredAt: string): string {
  const date = new Date(occurredAt)
  if (Number.isNaN(date.getTime())) {
    return '--:--'
  }

  return date.toLocaleTimeString('zh-CN', {
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  })
}

function parseTransitTime(timeValue: string | null): number {
  if (!timeValue) {
    return Number.NaN
  }

  const normalized = /(?:[zZ]|[+-]\d{2}:\d{2})$/.test(timeValue)
    ? timeValue
    : `${timeValue}Z`
  return Date.parse(normalized)
}

function formatClockTime(timeValue: string | null): string {
  const parsed = parseTransitTime(timeValue)
  if (Number.isNaN(parsed)) {
    return '--:--'
  }

  const date = new Date(parsed)

  return date.toLocaleTimeString('zh-CN', {
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  })
}

function formatRemainingTransit(remainingMs: number): string {
  if (remainingMs <= 0) {
    return '即将到达'
  }

  const totalSeconds = Math.ceil(remainingMs / 1000)
  if (totalSeconds < 60) {
    return `${totalSeconds} 秒`
  }

  const totalMinutes = Math.ceil(totalSeconds / 60)
  if (totalMinutes < 60) {
    return `${totalMinutes} 分钟`
  }

  const hours = Math.floor(totalMinutes / 60)
  const minutes = totalMinutes % 60
  return minutes > 0 ? `${hours} 小时 ${minutes} 分钟` : `${hours} 小时`
}

export default function HomePage() {
  const player = usePlayerStore((s) => s.player)
  const recentTicks = usePlayerStore((s) => s.recentTicks)
  const addToast = usePlayerStore((s) => s.addToast)
  const navigate = useNavigate()
  const [now, setNow] = useState(() => Date.now())
  const [homeData, setHomeData] = useState<HomeData | null>(null)
  const [homeDataLoading, setHomeDataLoading] = useState(true)

  const isTransit = player?.current_state === 'traveling' || player?.current_state === 'returning'
  const latestTickAt = recentTicks[0]?.occurred_at ?? ''

  useEffect(() => {
    if (!player) {
      return
    }

    let cancelled = false
    const loadHomeData = async () => {
      try {
        const data = await api.getHomeData()
        if (cancelled) {
          return
        }
        setHomeData(data)
        for (const rewardEvent of data.reward_events) {
          addToast(`${rewardEvent.title} +${rewardEvent.reward_money}金`, 'success')
        }
      } catch (error) {
        if (!cancelled) {
          addToast(error instanceof Error ? error.message : '首页数据加载失败', 'error')
        }
      } finally {
        if (!cancelled) {
          setHomeDataLoading(false)
        }
      }
    }

    void loadHomeData()
    return () => {
      cancelled = true
    }
  }, [player?.id, latestTickAt])

  useEffect(() => {
    if (!isTransit) {
      return
    }

    const timer = window.setInterval(() => {
      setNow(Date.now())
    }, 1000)
    return () => window.clearInterval(timer)
  }, [isTransit])

  if (!player) return null

  const isHome = player.current_state === 'home'
  const isShooting = player.current_state === 'shooting'
  const isHomeNearby = player.current_location_id?.endsWith('_home') ?? false
  const transitStartedAt = parseTransitTime(player.transit_started_at)
  const transitArrivalAt = parseTransitTime(player.transit_arrival_at)
  const hasTransitWindow = isTransit && Number.isFinite(transitStartedAt) && Number.isFinite(transitArrivalAt) && transitArrivalAt > transitStartedAt
  const transitTotalMs = hasTransitWindow ? transitArrivalAt - transitStartedAt : 0
  const transitElapsedMs = hasTransitWindow ? Math.min(transitTotalMs, Math.max(0, now - transitStartedAt)) : 0
  const transitRemainingMs = hasTransitWindow ? Math.max(0, transitArrivalAt - now) : 0
  const transitProgress = hasTransitWindow ? Math.min(100, Math.max(0, (transitElapsedMs / transitTotalMs) * 100)) : 0
  const transitStatusLabel = player.current_state === 'returning' ? '返程进度' : '旅途进度'
  const transitArrivalLabel = player.current_state === 'returning' ? '预计回家' : '预计到达'
  const statusLocationLabel = player.current_state === 'traveling'
    ? '目的地'
    : player.current_state === 'shooting'
      ? '当前拍摄地'
      : null
  const statusLocationName = player.current_location_name ?? player.current_location_id
  const carryProgress = Math.min(100, Math.max(0, player.carry_load_ratio * 100))
  const safeFoodMax = Math.max(player.food_max, 1)
  const baseFoodCurrent = Math.min(player.food_current, player.food_max)
  const foodBasePercent = Math.min(100, Math.max(0, (baseFoodCurrent / safeFoodMax) * 100))
  const foodOverflowPercent = player.food_current > player.food_max
    ? Math.min(100, Math.max(0, ((player.food_current - player.food_max) / safeFoodMax) * 100))
    : 0

  const handleShootNearby = async () => {
    try {
      const res = await api.shootNearby()
      addToast(res.message, 'success')
    } catch (err) {
      addToast(err instanceof Error ? err.message : '操作失败', 'error')
    }
  }

  const handleReturnHome = async () => {
    try {
      const res = await api.returnHome()
      addToast(res.message, 'success')
    } catch (err) {
      addToast(err instanceof Error ? err.message : '操作失败', 'error')
    }
  }

  const handleOpenRegions = () => {
    navigate('/regions')
  }

  return (
    <div className="home-page">
      {/* Status card */}
      <div className="card status-card animate-fade-in">
        <div className="status-header">
          <span className="status-state">
            {STATE_LABELS[player.current_state]?.icon} {STATE_LABELS[player.current_state]?.label ?? player.current_state}
          </span>
          <span className="status-region">
            {HOME_REGION_NAMES[player.home_region as HomeRegion] ?? player.home_region}
          </span>
        </div>

        {statusLocationLabel && statusLocationName && (
          <div className="status-location-banner">
            <span className="status-location-label"><MapPin weight="bold" size={14} /> {statusLocationLabel}</span>
            <strong>{statusLocationName}</strong>
          </div>
        )}

        {isTransit && (
          <div className="travel-progress-panel">
            <div className="travel-progress-meta">
              <span className="travel-progress-label">{transitStatusLabel}</span>
              <span className="travel-progress-arrival">{transitArrivalLabel} {formatClockTime(player.transit_arrival_at)}</span>
            </div>
            <div className="travel-progress-track" aria-label={transitStatusLabel}>
              <div
                className={`travel-progress-fill ${player.current_state === 'returning' ? 'returning' : 'traveling'}`}
                style={{ width: `${transitProgress}%` }}
              />
            </div>
            <div className="travel-progress-footer">
              <span>
                {hasTransitWindow
                  ? transitRemainingMs > 0
                    ? `${formatRemainingTransit(transitRemainingMs)}后抵达`
                    : '即将到达'
                  : '正在校准到达时间'}
              </span>
              <strong>{hasTransitWindow ? `${Math.round(transitProgress)}%` : '--'}</strong>
            </div>
          </div>
        )}

        {isShooting && (
          <div className="status-supplies">
            <div className="supply-bar">
              <span className="supply-label"><BatteryFull weight="bold" size={14} /> 电池</span>
              <div className="supply-track">
                <div
                  className="supply-fill battery"
                  style={{ width: `${(player.battery_current / player.battery_max) * 100}%` }}
                />
              </div>
              <span className="supply-value">{player.battery_current}/{player.battery_max}</span>
            </div>
            <div className="supply-bar">
              <span className="supply-label"><CookingPot weight="bold" size={14} /> 食物</span>
              <div className="supply-track supply-track-food">
                {foodOverflowPercent > 0 && (
                  <div className="supply-overcap-track" aria-hidden="true">
                    <div
                      className="supply-overcap-fill"
                      style={{ width: `${foodOverflowPercent}%` }}
                    />
                  </div>
                )}
                <div
                  className="supply-fill food"
                  style={{ width: `${foodBasePercent}%` }}
                />
              </div>
              <span className="supply-value">{player.food_current}/{player.food_max}</span>
            </div>
            <div className="supply-bar">
              <span className="supply-label"><HardDrive weight="bold" size={14} /> 存储</span>
              <div className="supply-track">
                <div
                  className="supply-fill storage"
                  style={{ width: `${(player.storage_card_used / player.storage_card_capacity) * 100}%` }}
                />
              </div>
              <span className="supply-value">{formatStorage(player.storage_card_capacity - player.storage_card_used)} 剩余</span>
            </div>
            <div className="supply-bar">
              <span className="supply-label"><Backpack weight="bold" size={14} /> 负重</span>
              <div className="supply-track">
                <div
                  className="supply-fill carry"
                  style={{ width: `${carryProgress}%` }}
                />
              </div>
              <span className="supply-value">{formatCarryWeight(player.carry_weight)} / {formatCarryWeight(player.carry_capacity)}</span>
            </div>
            {/* <p className={`load-status ${player.food_drain_rate > 1 ? 'stressed' : ''}`}>
              高负重会加快食物消耗，当前食耗 x{player.food_drain_rate.toFixed(2)}
              {player.carry_load_ratio > 1 ? ' · 已超重' : player.carry_load_ratio >= 0.85 ? ' · 负重偏高' : ''}
            </p> */}
            {isHomeNearby && (
              <p className="home-nearby-hint"><House weight="bold" size={14} /> 在家附近拍摄，补给耗尽后自动回家</p>
            )}
          </div>
        )}

        <div className={`status-actions ${isHome ? 'status-actions-home' : ''}`}>
          {isHome && (
            <>
              <button className="btn btn-primary" onClick={handleShootNearby}>
                <Camera weight="bold" size={16} /> 在家附近拍摄
              </button>
              <button className="btn btn-secondary" onClick={handleOpenRegions}>
                <MapTrifold weight="bold" size={16} /> 去其他地区拍摄
              </button>
            </>
          )}
          {(isShooting || player.current_state === 'traveling') && (
            <button className="btn btn-secondary" onClick={handleReturnHome}>
              <House weight="bold" size={16} /> {player.current_state === 'traveling' ? '取消出发并回家' : '立即回家'}
            </button>
          )}
        </div>
      </div>

      <section className="card daily-bird-card animate-fade-in">
        <div className="daily-bird-header">
          <div className="daily-bird-label"><Bird weight="bold" size={16} /> 今日鸟种</div>
          <div style={{display: 'flex', flexDirection: 'row', justifyContent: 'space-between', width: '100%'}}>
            <h3 className="daily-bird-name">
              {homeData?.daily_bird?.name_cn ?? (homeDataLoading ? '正在整理今日鸟种…' : '今日鸟种暂不可用')}
            </h3>
            {homeData?.daily_bird && (
              <div className={`daily-bird-reward ${homeData.daily_bird.claimed_today ? 'is-claimed' : ''}`}>
                <Coins weight="bold" size={16} /> +{homeData.daily_bird.reward_money}
              </div>
            )}
          </div>
        </div>
        {homeData?.daily_bird && (
          <>
            <div className="daily-bird-meta">
              {homeData.daily_bird.claimed_today ? (
                <span className="daily-bird-status is-claimed"><CheckCircle weight="bold" size={14} /> 今日已领取</span>
              ) : (
                <span className="daily-bird-status">今天第一次拍到它即可拿到奖励</span>
              )}
              <a
                href={`https://baike.baidu.com/search?word=${homeData.daily_bird.name_cn}`}
                target="_blank"
                rel="noreferrer"
                className="daily-bird-link"
              >
                查看百科
              </a>
            </div>
            {homeData.daily_bird.terrain_labels.length > 0 && (
              <div className="daily-bird-terrain-block">
                <div className="daily-bird-terrain-title">可拍地形</div>
                <div className="daily-bird-terrain-list">
                  {homeData.daily_bird.terrain_labels.map((terrainLabel) => (
                    <span key={terrainLabel} className="daily-bird-terrain-chip">{terrainLabel}</span>
                  ))}
                </div>
              </div>
            )}
            {homeData.daily_bird.starter_locations.length > 0 && (
              <p className="daily-bird-starter-locations">初始区可去：{homeData.daily_bird.starter_locations.join('、')}</p>
            )}            
          </>
        )}
      </section>

      {/* Equipment summary */}
      {/* <div className="card equipment-card animate-fade-in">
        <h3 className="section-title">装备</h3>
        <div className="equipment-grid">
          <div className="equipment-slot">
            <span className="eq-icon"><Camera weight="bold" size={20} /></span>
            <span className="eq-name">{player.camera_id ?? '无'}</span>
          </div>
          <div className="equipment-slot">
            <span className="eq-icon"><Binoculars weight="bold" size={20} /></span>
            <span className="eq-name">{player.lens_id ?? '无'}</span>
          </div>
          <div className="equipment-slot">
            <span className="eq-icon"><TShirt weight="bold" size={20} /></span>
            <span className="eq-name">{player.clothing_id ?? '无'}</span>
          </div>
        </div>
      </div> */}

      {/* Recent tick results */}
      <div className="tick-results">
        <h3 className="section-title">观察记录</h3>
        {recentTicks.length === 0 ? (
          <div className="card empty-ticks">
            <p>暂无观察记录</p>
            <p className="hint">开始拍摄后，每分钟的观察结果会显示在这里</p>
          </div>
        ) : (
          recentTicks.map((tick, i) => (
            <div key={i} className="card tick-card animate-slide-up">
              <div className="tick-summary-row">
                <p className="tick-summary">{tick.summary}</p>
                <span className="tick-time">{formatTickTime(tick.occurred_at)}</span>
              </div>
              {tick.encounters.map((enc, j) => (
                <div key={j} className={`encounter ${enc.shot_success ? 'success' : 'miss'}`}>
                  <p className="encounter-flavor">{enc.flavor_text}</p>
                  {enc.shot_success && (
                    <div className="encounter-reward">
                      <span className={`badge badge-${enc.card_rarity ?? 'common'}`}>
                        {enc.display_name}
                      </span>
                      <span className="reward-likes"><ThumbsUp weight="bold" size={12} />{enc.likes}</span>
                      <span className="reward-money"><Coins weight="bold" size={12} />{enc.money}</span>
                    </div>
                  )}
                </div>
              ))}
            </div>
          ))
        )}
      </div>
    </div>
  )
}
