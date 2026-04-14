/** Home page - Current shooting status and tick results */

import { usePlayerStore } from '../stores/playerStore'
import { api } from '../services/api'
import { HOME_REGION_NAMES, formatStorage } from '../types'
import type { HomeRegion } from '../types'
import { House, Car, Camera, BatteryFull, CookingPot, HardDrive, ThumbsUp, Coins } from '@phosphor-icons/react'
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

export default function HomePage() {
  const player = usePlayerStore((s) => s.player)
  const recentTicks = usePlayerStore((s) => s.recentTicks)

  if (!player) return null

  const isHome = player.current_state === 'home'
  const isShooting = player.current_state === 'shooting'
  const isHomeNearby = player.current_location_id?.endsWith('_home') ?? false

  const addToast = usePlayerStore((s) => s.addToast)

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
              <div className="supply-track">
                <div
                  className="supply-fill food"
                  style={{ width: `${(player.food_current / player.food_max) * 100}%` }}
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
            {isHomeNearby && (
              <p className="home-nearby-hint"><House weight="bold" size={14} /> 在家附近拍摄，补给耗尽后自动回家</p>
            )}
          </div>
        )}

        <div className="status-actions">
          {isHome && (
            <button className="btn btn-primary" onClick={handleShootNearby}>
              <Camera weight="bold" size={16} /> 在家附近拍摄
            </button>
          )}
          {(isShooting || player.current_state === 'traveling') && (
            <button className="btn btn-secondary" onClick={handleReturnHome}>
              <House weight="bold" size={16} /> 返回家中
            </button>
          )}
        </div>
      </div>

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
                      <span className="reward-likes"><ThumbsUp weight="bold" size={12} /> +{enc.likes}</span>
                      <span className="reward-money"><Coins weight="bold" size={12} /> {enc.money}</span>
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
