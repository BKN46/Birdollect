/** Equipment page - View equipped items and shop for new gear */

import { useEffect, useState } from 'react'
import { usePlayerStore } from '../stores/playerStore'
import { api } from '../services/api'
import { formatStorage } from '../types'
import type { ShopCategoryData, ShopItemData } from '../types'
import { Camera, Binoculars, TShirt, Coins, Lock, Backpack, ShoppingCart, HardDrive } from '@phosphor-icons/react'
import './ShopPage.css'

type TabView = 'equipment' | 'shop'

const CATEGORY_ICONS: Record<string, React.ReactNode> = {
  shop_camera: <Camera weight="bold" size={16} />,
  shop_lens: <Binoculars weight="bold" size={16} />,
  shop_clothing: <TShirt weight="bold" size={16} />,
  shop_backpack: <Backpack weight="bold" size={16} />,
  shop_supplies: <Backpack weight="bold" size={16} />,
  shop_hard_drive: <HardDrive weight="bold" size={16} />,
}

const SLOT_LABELS: Record<string, string> = {
  camera: '相机',
  lens: '镜头',
  clothing: '服装',
  backpack: '背包',
}

export default function EquipmentPage() {
  const player = usePlayerStore((s) => s.player)
  const addToast = usePlayerStore((s) => s.addToast)
  const [activeTab, setActiveTab] = useState<TabView>('equipment')
  const [categories, setCategories] = useState<ShopCategoryData[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [buyingItemId, setBuyingItemId] = useState<string | null>(null)

  const loadShop = async (showLoading = true) => {
    if (showLoading) {
      setIsLoading(true)
    }

    try {
      const data = await api.getShop()
      setCategories(data.categories)
    } catch (error) {
      addToast(error instanceof Error ? error.message : '商店加载失败', 'error')
    } finally {
      if (showLoading) {
        setIsLoading(false)
      }
    }
  }

  useEffect(() => {
    void loadShop()
  }, [])

  if (!player) return null

  const itemMap = new Map<string, ShopItemData>()
  for (const category of categories) {
    for (const item of category.items) {
      itemMap.set(item.id, item)
    }
  }

  const getEquippedName = (itemId: string | null, fallback: string) => {
    if (!itemId) {
      return fallback
    }
    return itemMap.get(itemId)?.name_cn ?? fallback
  }

  const handlePurchase = async (item: ShopItemData) => {
    try {
      setBuyingItemId(item.id)
      const result = await api.purchaseItem(item.id)
      addToast(result.message, 'success')
      await loadShop(false)
    } catch (error) {
      addToast(error instanceof Error ? error.message : '购买失败', 'error')
    } finally {
      setBuyingItemId(null)
    }
  }

  const renderPurchaseButton = (item: ShopItemData) => {
    if (item.is_equipped) {
      return '已装备'
    }
    if (!item.requirements_met) {
      return <span className="locked-text"><Lock weight="bold" size={14} /> 未解锁</span>
    }
    if (item.is_owned) {
      return (
        <button
          type="button"
          className="btn btn-secondary btn-sm"
          disabled={buyingItemId === item.id || !item.can_purchase}
          onClick={() => void handlePurchase(item)}
        >
          {buyingItemId === item.id ? '切换中...' : '切换装备'}
        </button>
      )
    }
    if (!item.affordable) {
      return <span className="locked-text"><Coins weight="bold" size={14} /> 金钱不足</span>
    }

    return (
      <button
        type="button"
        className="btn btn-primary btn-sm"
        disabled={buyingItemId === item.id}
        onClick={() => void handlePurchase(item)}
      >
        <Coins weight="bold" size={14} /> {buyingItemId === item.id ? '购买中...' : item.price}
      </button>
    )
  }

  return (
    <div className="equipment-page">
      <h2 className="page-title"><Backpack weight="bold" size={20} /> 装备</h2>

      {/* Tab switcher */}
      <div className="tab-switcher">
        <button
          className={`tab-btn ${activeTab === 'equipment' ? 'active' : ''}`}
          onClick={() => setActiveTab('equipment')}
        >
          <Backpack weight="bold" size={16} /> 我的装备
        </button>
        <button
          className={`tab-btn ${activeTab === 'shop' ? 'active' : ''}`}
          onClick={() => setActiveTab('shop')}
        >
          <ShoppingCart weight="bold" size={16} /> 商店
        </button>
      </div>

      {activeTab === 'equipment' ? (
        <div className="my-equipment">
          <div className="card equip-slot-card">
            <div className="equip-slot-header">
              <Camera weight="bold" size={24} />
              <span className="equip-slot-label">相机</span>
            </div>
            <div className="equip-slot-value">{getEquippedName(player.camera_id, '入门相机')}</div>
          </div>
          <div className="card equip-slot-card">
            <div className="equip-slot-header">
              <Binoculars weight="bold" size={24} />
              <span className="equip-slot-label">镜头</span>
            </div>
            <div className="equip-slot-value">{getEquippedName(player.lens_id, '套机镜头')}</div>
          </div>
          <div className="card equip-slot-card">
            <div className="equip-slot-header">
              <TShirt weight="bold" size={24} />
              <span className="equip-slot-label">服装</span>
            </div>
            <div className="equip-slot-value">{getEquippedName(player.clothing_id, '便装')}</div>
          </div>
          <div className="card equip-slot-card">
            <div className="equip-slot-header">
              <Backpack weight="bold" size={24} />
              <span className="equip-slot-label">背包</span>
            </div>
            <div className="equip-slot-value">{getEquippedName(player.backpack_id, '轻便日包')}</div>
          </div>
          <div className="card equip-slot-card">
            <div className="equip-slot-header">
              <HardDrive weight="bold" size={24} />
              <span className="equip-slot-label">硬盘硬盘</span>
            </div>
            <div className="equip-slot-value">{formatStorage(player.hard_drive_capacity)}</div>
          </div>
        </div>
      ) : (
        <div className="shop-grid">
          {isLoading ? (
            <div className="card shop-empty">正在整理商店货架…</div>
          ) : (
            categories.map((category) => (
              <div key={category.id} className="shop-section">
                <h3 className="shop-section-title">
                  {CATEGORY_ICONS[category.id] ?? <ShoppingCart weight="bold" size={16} />} {category.name_cn}
                </h3>
                <div className="shop-card-grid">
                  {category.items.map((item) => (
                    <div
                      key={item.id}
                      className={`shop-card ${item.is_equipped || item.is_owned ? 'owned' : ''} ${!item.requirements_met ? 'locked' : ''}`}
                    >
                      <div className="shop-card-top">
                        <div className="shop-card-name">{item.name_cn}</div>
                        {SLOT_LABELS[item.slot] && <div className="shop-card-slot">{SLOT_LABELS[item.slot]}</div>}
                      </div>
                      <div className="shop-card-desc">{item.description || '暂无额外说明'}</div>
                      {item.is_owned && !item.is_equipped && <div className="shop-card-owned">已购买，可直接切换</div>}
                      {item.requirements.length > 0 && (
                        <div className="shop-card-req">解锁条件：{item.requirements.join(' / ')}</div>
                      )}
                      <div className="shop-card-footer">
                        {renderPurchaseButton(item)}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ))
          )}
        </div>
      )}
    </div>
  )
}
