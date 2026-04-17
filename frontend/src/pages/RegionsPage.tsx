/** Regions page - Browse and travel to locations (hierarchical) */

import { useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { usePlayerStore } from '../stores/playerStore'
import { api } from '../services/api'
import { Tree, Waves, TreeEvergreen, UmbrellaSimple, Plant, Buildings, MapPin, ArrowLeft, Airplane, Car, Train, Coins, Backpack } from '@phosphor-icons/react'
import type { Icon } from '@phosphor-icons/react'
import type { TravelOptionData } from '../types'
import './RegionsPage.css'

interface LocationData {
  id: string
  name: string
  name_cn: string
  location_type: string
  travel_minutes: number
  cross_region: boolean
  travel_options: TravelOptionData[]
  scene_tags: string[]
}

interface RegionData {
  id: string
  name: string
  name_cn: string
  is_starter: boolean
  locations: LocationData[]
}

const LOCATION_TYPE_ICONS: Record<string, Icon> = {
  park: Tree,
  wetland: Waves,
  forest: TreeEvergreen,
  shore: UmbrellaSimple,
  grassland: Plant,
  village: Buildings,
}

const TRAVEL_MODE_ICONS: Record<TravelOptionData['mode'], ReactNode> = {
  standard: <Car weight="bold" size={14} />,
  train: <Train weight="bold" size={14} />,
  plane: <Airplane weight="bold" size={14} />,
}

export default function RegionsPage() {
  const player = usePlayerStore((s) => s.player)
  const [regions, setRegions] = useState<RegionData[]>([])
  const [loading, setLoading] = useState(true)
  const [travelMsg, setTravelMsg] = useState('')
  const [selectedRegion, setSelectedRegion] = useState<RegionData | null>(null)

  useEffect(() => {
    api.getRegions().then(setRegions).finally(() => setLoading(false))
  }, [])

  const handleTravel = async (locationId: string, travelMode: TravelOptionData['mode']) => {
    try {
      const res = await api.travel(locationId, travelMode)
      setTravelMsg(res.message)
    } catch (err) {
      setTravelMsg(err instanceof Error ? err.message : '无法出发')
    }
  }

  const canTravel = player?.current_state === 'home'

  /** Check if a region is cross-region relative to the player's home */
  const isCrossRegion = (regionId: string): boolean => {
    if (!player) return false
    return regionId !== player.home_region
  }

  if (loading) return <div className="loading">加载中...</div>

  // Locations view for a selected region
  if (selectedRegion) {
    const crossRegion = isCrossRegion(selectedRegion.id)
    return (
      <div className="regions-page">
        <div className="region-nav">
          <button className="btn btn-text" onClick={() => setSelectedRegion(null)}>
            <ArrowLeft weight="bold" size={16} /> 返回地区列表
          </button>
          <h2 className="page-title">{selectedRegion.name_cn}</h2>
          {crossRegion && (
            <div className="cross-region-notice">
              <Airplane weight="bold" size={14} /> 跨区域旅行，时间 ×3
            </div>
          )}
          <div className="ticket-pricing-notice">
            <Backpack weight="bold" size={14} /> 返程与中途回家现在为即时整理，不再额外耗时
          </div>
          <div className="ticket-pricing-notice">
            <Coins weight="bold" size={14} /> 车票 / 机票价格按原始距离与跨区域加成共同计算
          </div>
        </div>

        {travelMsg && (
          <div className="card travel-msg animate-fade-in">{travelMsg}</div>
        )}

        <div className="locations-list">
          {selectedRegion.locations.map((loc) => {
            const IconComp = LOCATION_TYPE_ICONS[loc.location_type] ?? MapPin
            return (
              <div key={loc.id} className="card location-item">
                <div className="location-info">
                  <span className="location-icon">
                    <IconComp weight="bold" size={22} />
                  </span>
                  <div className="location-details">
                    <span className="location-name">{loc.name_cn}</span>
                    <span className="location-meta">
                      {loc.location_type} · 原始路程 {formatTravelTime(loc.travel_minutes)}
                      {loc.cross_region && <span className="cross-tag"> (跨区)</span>}
                    </span>
                  </div>
                </div>
                <div className="travel-option-list">
                  {loc.travel_options.map((option) => {
                    const isUnaffordable = option.price > 0 && (player?.money ?? 0) < option.price
                    const isDisabled = !canTravel || !option.enabled || isUnaffordable
                    return (
                      <button
                        key={option.mode}
                        type="button"
                        className={`travel-option-btn travel-option-${option.mode}`}
                        disabled={isDisabled}
                        onClick={() => void handleTravel(loc.id, option.mode)}
                      >
                        <span className="travel-option-title">
                          {TRAVEL_MODE_ICONS[option.mode]}
                          <strong>{option.label}</strong>
                        </span>
                        <span>{formatTravelTime(option.travel_minutes)}</span>
                        <span>{option.price > 0 ? `${option.price} 金` : '免费'}</span>
                        {!option.enabled && option.disabled_reason && (
                          <span className="travel-option-note">{option.disabled_reason}</span>
                        )}
                        {option.enabled && isUnaffordable && (
                          <span className="travel-option-note">金钱不足</span>
                        )}
                      </button>
                    )
                  })}
                </div>
              </div>
            )
          })}
        </div>
      </div>
    )
  }

  // Region selection view
  return (
    <div className="regions-page">
      <h2 className="page-title">地区与地点</h2>

      {travelMsg && (
        <div className="card travel-msg animate-fade-in">{travelMsg}</div>
      )}

      <div className="region-grid">
        {regions.map((region) => {
          const crossRegion = isCrossRegion(region.id)
          return (
            <div
              key={region.id}
              className={`card region-card-select animate-fade-in ${crossRegion ? 'cross-region' : ''}`}
              onClick={() => setSelectedRegion(region)}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => e.key === 'Enter' && setSelectedRegion(region)}
            >
              <div className="region-header">
                <h3 className="region-name">{region.name_cn}</h3>
                {region.is_starter && <span className="badge badge-common">初始区域</span>}
              </div>
              <div className="region-meta">
                <span>{region.locations.length} 个地点</span>
                {crossRegion && (
                  <span className="cross-region-tag">
                    <Airplane weight="bold" size={12} /> 跨区域
                  </span>
                )}
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}

function formatTravelTime(minutes: number): string {
  if (minutes < 60) return `${minutes}分钟`
  const hours = Math.floor(minutes / 60)
  const mins = minutes % 60
  return mins > 0 ? `${hours}小时${mins}分钟` : `${hours}小时`
}
