/** Equipment page - View equipped items and shop for new gear */

import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import { usePlayerStore } from '../stores/playerStore'
import { api } from '../services/api'
import { formatCarryWeight, formatStorage } from '../types'
import type { ShopCategoryData, ShopItemData } from '../types'
import { Camera, Binoculars, TShirt, Coins, Lock, Backpack, ShoppingCart, HardDrive, Star, X, Car, BatteryFull } from '@phosphor-icons/react'
import { SkillsContent } from './SkillsPage'
import './ShopPage.css'

type TabView = 'equipment' | 'shop' | 'skills'
type ShopPrimaryCategoryId = 'gear' | 'supplies'

const BATTERY_WEIGHT_PER_UNIT = 0.03

interface ShopSubcategorySection {
  id: string
  name: string
  icon: React.ReactNode
  items: ShopItemData[]
}

const CATEGORY_ICONS: Record<string, React.ReactNode> = {
  shop_camera: <Camera weight="bold" size={16} />,
  shop_lens: <Binoculars weight="bold" size={16} />,
  shop_clothing: <TShirt weight="bold" size={16} />,
  shop_backpack: <Backpack weight="bold" size={16} />,
  shop_vehicle: <Car weight="bold" size={16} />,
  shop_supplies: <Backpack weight="bold" size={16} />,
  shop_hard_drive: <HardDrive weight="bold" size={16} />,
}

const SLOT_LABELS: Record<string, string> = {
  camera: '相机',
  lens: '镜头',
  clothing: '服装',
  backpack: '背包',
  vehicle: '载具',
}

const SHOP_PRIMARY_OPTIONS: Array<{
  id: ShopPrimaryCategoryId
  name: string
  description: string
}> = [
  {
    id: 'gear',
    name: '器材',
    description: '查看相机、镜头、服装、背包与载具等长期装备。',
  },
  {
    id: 'supplies',
    name: '补给与存储',
    description: '查看存储卡、现场补给与硬盘扩容。',
  },
]

const CATEGORY_PRIMARY_GROUPS: Record<string, ShopPrimaryCategoryId> = {
  shop_camera: 'gear',
  shop_lens: 'gear',
  shop_clothing: 'gear',
  shop_backpack: 'gear',
  shop_vehicle: 'gear',
  shop_hard_drive: 'supplies',
}

function buildShopSubcategorySections(
  categories: ShopCategoryData[],
): Record<ShopPrimaryCategoryId, ShopSubcategorySection[]> {
  const sections: Record<ShopPrimaryCategoryId, ShopSubcategorySection[]> = {
    gear: [],
    supplies: [],
  }

  for (const category of categories) {
    if (category.id === 'shop_supplies') {
      const storageCardItems = category.items.filter((item) => item.id.startsWith('storage_card_'))
      const fieldSupplyItems = category.items.filter((item) => !item.id.startsWith('storage_card_'))

      if (storageCardItems.length > 0) {
        sections.supplies.push({
          id: 'shop_supplies_storage_cards',
          name: '存储卡',
          icon: <HardDrive weight="bold" size={16} />,
          items: storageCardItems,
        })
      }

      if (fieldSupplyItems.length > 0) {
        sections.supplies.push({
          id: 'shop_supplies_field_supplies',
          name: '补给',
          icon: <Backpack weight="bold" size={16} />,
          items: fieldSupplyItems,
        })
      }

      continue
    }

    const primaryGroup = CATEGORY_PRIMARY_GROUPS[category.id] ?? 'gear'
    sections[primaryGroup].push({
      id: category.id,
      name: category.name_cn,
      icon: CATEGORY_ICONS[category.id] ?? <ShoppingCart weight="bold" size={16} />,
      items: category.items,
    })
  }

  return sections
}

export default function EquipmentPage() {
  const player = usePlayerStore((s) => s.player)
  const categories = usePlayerStore((s) => s.shopCategories)
  const shopLoaded = usePlayerStore((s) => s.shopLoaded)
  const setShopCategories = usePlayerStore((s) => s.setShopCategories)
  const addToast = usePlayerStore((s) => s.addToast)
  const [activeTab, setActiveTab] = useState<TabView>('equipment')
  const [activePrimaryCategory, setActivePrimaryCategory] = useState<ShopPrimaryCategoryId>('gear')
  const [activeSecondaryCategory, setActiveSecondaryCategory] = useState<string | null>(null)
  const [isLoading, setIsLoading] = useState(() => !shopLoaded)
  const [buyingItemId, setBuyingItemId] = useState<string | null>(null)
  const [sellingItemId, setSellingItemId] = useState<string | null>(null)
  const [sellConfirmItem, setSellConfirmItem] = useState<ShopItemData | null>(null)
  const [batteryLoadoutDraft, setBatteryLoadoutDraft] = useState(0)
  const [isSavingBatteryLoadout, setIsSavingBatteryLoadout] = useState(false)

  const persistBatteryLoadout = async (nextLoadout: number) => {
    if (!player) {
      return
    }

    const resolvedLoadout = Math.max(0, Math.min(nextLoadout, player.battery_max))
    if (resolvedLoadout === player.battery_loadout) {
      return
    }

    try {
      setIsSavingBatteryLoadout(true)
      await api.setBatteryLoadout(resolvedLoadout)
    } catch (error) {
      const fallbackLoadout = usePlayerStore.getState().player?.battery_loadout ?? player.battery_loadout
      setBatteryLoadoutDraft(fallbackLoadout)
      addToast(error instanceof Error ? error.message : '电池装载更新失败', 'error')
    } finally {
      setIsSavingBatteryLoadout(false)
    }
  }

  const loadShop = async (showLoading = true) => {
    if (showLoading) {
      setIsLoading(true)
    }

    try {
      const data = await api.getShop()
      setShopCategories(data.categories)
    } catch (error) {
      addToast(error instanceof Error ? error.message : '商店加载失败', 'error')
    } finally {
      if (showLoading) {
        setIsLoading(false)
      }
    }
  }

  useEffect(() => {
    if (shopLoaded) {
      setIsLoading(false)
      return
    }

    void loadShop()
  }, [shopLoaded])

  useEffect(() => {
    if (activeTab !== 'shop') {
      setSellConfirmItem(null)
    }
  }, [activeTab])

  useEffect(() => {
    if (!sellConfirmItem) {
      return
    }

    const handleWindowKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && sellingItemId === null) {
        setSellConfirmItem(null)
      }
    }

    window.addEventListener('keydown', handleWindowKeyDown)
    return () => window.removeEventListener('keydown', handleWindowKeyDown)
  }, [sellConfirmItem, sellingItemId])

  useEffect(() => {
    if (!player) {
      return
    }
    setBatteryLoadoutDraft(player.battery_loadout)
  }, [player?.id, player?.battery_loadout])

  useEffect(() => {
    if (!player || isSavingBatteryLoadout) {
      return
    }

    const resolvedLoadout = Math.max(0, Math.min(batteryLoadoutDraft, player.battery_max))
    if (resolvedLoadout === player.battery_loadout) {
      return
    }

    const timer = window.setTimeout(() => {
      void persistBatteryLoadout(resolvedLoadout)
    }, 180)

    return () => window.clearTimeout(timer)
  }, [batteryLoadoutDraft, isSavingBatteryLoadout, player])

  if (!player) return null

  const portalElement = typeof document !== 'undefined' ? document.body : null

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

  const getEquippedItem = (itemId: string | null) => {
    if (!itemId) {
      return undefined
    }
    return itemMap.get(itemId)
  }

  const renderEquipmentArt = (
    item: ShopItemData | undefined,
    placeholder: string,
    imageClassName: string,
    placeholderClassName: string,
  ) => {
    if (item?.image_url) {
      return <img src={item.image_url} alt={item.name_cn} className={imageClassName} loading="lazy" />
    }

    return (
      <div className={placeholderClassName}>
        <span>{item?.image_status === 'preparing' ? '绘制中' : placeholder}</span>
      </div>
    )
  }

  const equippedCamera = getEquippedItem(player.camera_id)
  const equippedLens = getEquippedItem(player.lens_id)
  const equippedClothing = getEquippedItem(player.clothing_id)
  const equippedBackpack = getEquippedItem(player.backpack_id)
  const equippedVehicle = getEquippedItem(player.vehicle_id)
  const attributeSections = new Map<string, typeof player.shooting_profile.attributes>()
  for (const attribute of player.shooting_profile.attributes) {
    const sectionAttributes = attributeSections.get(attribute.section)
    if (sectionAttributes) {
      sectionAttributes.push(attribute)
    } else {
      attributeSections.set(attribute.section, [attribute])
    }
  }

  const backpackCapacityLabel = `负重：${formatCarryWeight(player.carry_weight)} / ${formatCarryWeight(player.carry_capacity)}`
  const foodDrainLabel = `食物消耗 x${player.food_drain_rate.toFixed(2)}`
  const vehicleTravelLabel = equippedVehicle?.description || '普通出发速度 +0%'
  const shopSections = buildShopSubcategorySections(categories)
  const primaryCategoryOption = SHOP_PRIMARY_OPTIONS.find((option) => option.id === activePrimaryCategory)
  const visibleShopSections = shopSections[activePrimaryCategory]
  const activeShopSection = visibleShopSections.find((section) => section.id === activeSecondaryCategory) ?? visibleShopSections[0] ?? null
  const batterySupplyItem = itemMap.get('battery_spare')
  const isBatteryLoadoutSection = activePrimaryCategory === 'supplies' && activeShopSection?.id === 'shop_supplies_field_supplies'
  const resolvedBatteryLoadoutDraft = Math.max(0, Math.min(batteryLoadoutDraft, player.battery_max))
  const batteryLoadoutWeight = resolvedBatteryLoadoutDraft * BATTERY_WEIGHT_PER_UNIT
  const projectedCarryWeight = player.current_state === 'home'
    ? Math.max(0, player.carry_weight + (resolvedBatteryLoadoutDraft - player.battery_loadout) * BATTERY_WEIGHT_PER_UNIT)
    : null

  const handleBatteryLoadoutCommit = () => {
    if (isSavingBatteryLoadout || resolvedBatteryLoadoutDraft === player.battery_loadout) {
      return
    }
    void persistBatteryLoadout(resolvedBatteryLoadoutDraft)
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

  const closeSellConfirm = () => {
    if (sellingItemId !== null) {
      return
    }
    setSellConfirmItem(null)
  }

  const handleSellItem = async () => {
    if (!sellConfirmItem) {
      return
    }

    try {
      setSellingItemId(sellConfirmItem.id)
      const result = await api.sellItem(sellConfirmItem.id)
      setSellConfirmItem(null)
      addToast(result.message, 'success')
      await loadShop(false)
    } catch (error) {
      addToast(error instanceof Error ? error.message : '出售失败', 'error')
    } finally {
      setSellingItemId(null)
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
          disabled={buyingItemId === item.id || sellingItemId !== null || !item.can_purchase}
          onClick={() => void handlePurchase(item)}
        >
          {buyingItemId === item.id ? '切换中...' : '切换装备'}
        </button>
      )
    }
    if (!item.affordable) {
      return <span className="locked-text"><Coins weight="bold" size={14} /> {item.price}</span>
    }
    if (!item.can_purchase) {
      return <span className="locked-text">当前无需购买</span>
    }

    return (
      <button
        type="button"
        className="btn btn-primary btn-sm"
        disabled={buyingItemId === item.id || sellingItemId !== null}
        onClick={() => void handlePurchase(item)}
      >
        <Coins weight="bold" size={14} /> {buyingItemId === item.id ? '购买中...' : item.price}
      </button>
    )
  }

  const renderShopCardFooter = (item: ShopItemData) => {
    const purchaseAction = renderPurchaseButton(item)

    if (!item.can_sell) {
      return purchaseAction
    }

    return (
      <div className="shop-card-action-row">
        {purchaseAction}
        <button
          type="button"
          className="btn btn-danger btn-sm"
          disabled={buyingItemId !== null || sellingItemId !== null}
          onClick={() => setSellConfirmItem(item)}
        >
          <Coins weight="bold" size={14} /> 出售 +{item.sell_price}
        </button>
      </div>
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
        <button
          className={`tab-btn ${activeTab === 'skills' ? 'active' : ''}`}
          onClick={() => setActiveTab('skills')}
        >
          <Star weight="bold" size={16} /> 技能
        </button>
      </div>

      {activeTab === 'equipment' ? (
        <div className="my-equipment">
          <div className="card equip-slot-card">
            <div className="equip-slot-art">
              {renderEquipmentArt(equippedCamera, '相机', 'equip-slot-image', 'equip-slot-image-placeholder')}
            </div>
            <div className="equip-slot-content">
              <div className="equip-slot-header">
                <Camera weight="bold" size={24} />
                <span className="equip-slot-label">相机</span>
              </div>
              <div className="equip-slot-value">{getEquippedName(player.camera_id, 'Thony C1')}</div>
            </div>
          </div>
          <div className="card equip-slot-card">
            <div className="equip-slot-art">
              {renderEquipmentArt(equippedLens, '镜头', 'equip-slot-image', 'equip-slot-image-placeholder')}
            </div>
            <div className="equip-slot-content">
              <div className="equip-slot-header">
                <Binoculars weight="bold" size={24} />
                <span className="equip-slot-label">镜头</span>
              </div>
              <div className="equip-slot-value">{getEquippedName(player.lens_id, 'Thony 18-55mm F3.5-5.6')}</div>
            </div>
          </div>
          <div className="card equip-slot-card">
            <div className="equip-slot-art">
              {renderEquipmentArt(equippedClothing, '服装', 'equip-slot-image', 'equip-slot-image-placeholder')}
            </div>
            <div className="equip-slot-content">
              <div className="equip-slot-header">
                <TShirt weight="bold" size={24} />
                <span className="equip-slot-label">服装</span>
              </div>
              <div className="equip-slot-value">{getEquippedName(player.clothing_id, 'Northpine TrailShell')}</div>
            </div>
          </div>
          <div className="card equip-slot-card">
            <div className="equip-slot-art">
              {renderEquipmentArt(equippedBackpack, '背包', 'equip-slot-image', 'equip-slot-image-placeholder')}
            </div>
            <div className="equip-slot-content">
              <div className="equip-slot-header">
                <Backpack weight="bold" size={24} />
                <div className="equip-slot-heading">
                  <span className="equip-slot-label">背包</span>
                  <span className="equip-slot-capacity">{backpackCapacityLabel}</span>
                    <span className="equip-slot-capacity">{foodDrainLabel}</span>
                </div>
              </div>
              <div className="equip-slot-value">{getEquippedName(player.backpack_id, 'Northpine DayPack 18')}</div>
            </div>
          </div>
          <div className="card equip-slot-card">
            <div className="equip-slot-art">
              {renderEquipmentArt(equippedVehicle, '载具', 'equip-slot-image', 'equip-slot-image-placeholder')}
            </div>
            <div className="equip-slot-content">
              <div className="equip-slot-header">
                <Car weight="bold" size={24} />
                <div className="equip-slot-heading">
                  <span className="equip-slot-label">载具</span>
                  <span className="equip-slot-capacity">{vehicleTravelLabel}</span>
                  <span className="equip-slot-capacity">仅影响普通出发，不影响车票与机票</span>
                </div>
              </div>
              <div className="equip-slot-value">{getEquippedName(player.vehicle_id, '未装备载具')}</div>
            </div>
          </div>
          <div className="card equip-slot-card">
            <div className="equip-slot-art">
              <div className="equip-slot-image-placeholder">
                <span>硬盘</span>
              </div>
            </div>
            <div className="equip-slot-content">
              <div className="equip-slot-header">
                <HardDrive weight="bold" size={24} />
                <span className="equip-slot-label">硬盘</span>
              </div>
              <div className="equip-slot-value">{formatStorage(player.hard_drive_capacity)}</div>
            </div>
          </div>

          <div className="card equipment-analysis-card">
            <div className="equipment-analysis-header">
              <div>
                <h3 className="equipment-analysis-title">当前拍摄属性</h3>
                <p className="equipment-analysis-subtitle">按真实结算公式换算当前装备、技能与补给对拍摄的影响。</p>
              </div>
            </div>

            {Array.from(attributeSections.entries()).map(([section, attributes]) => (
              <section key={section} className="equipment-analysis-section">
                <h4 className="equipment-analysis-section-title">{section}</h4>
                <div className="equipment-attribute-grid">
                  {attributes.map((attribute) => (
                    <article key={attribute.key} className={`equipment-attribute-card tone-${attribute.tone}`}>
                      <div className="equipment-attribute-top">
                        <span className="equipment-attribute-label">{attribute.label}</span>
                        <span className="equipment-attribute-value">{attribute.value_text}</span>
                      </div>
                      <p className="equipment-attribute-effect">{attribute.effect_text}</p>
                    </article>
                  ))}
                </div>
              </section>
            ))}
          </div>

          <div className="card equipment-analysis-card">
            <div className="equipment-analysis-header">
              <div>
                <h3 className="equipment-analysis-title">当前卡片稀有度概率</h3>
                <p className="equipment-analysis-subtitle">这里展示的是成功成片之后，由审美技能修正过的实际掉落分布。</p>
              </div>
            </div>

            <div className="equipment-rarity-list">
              {player.shooting_profile.rarity_distribution.map((entry) => (
                <div key={entry.rarity} className="equipment-rarity-row">
                  <div className="equipment-rarity-top">
                    <span className="equipment-rarity-label">{entry.label}</span>
                    <span className="equipment-rarity-value">{entry.probability_text}</span>
                  </div>
                  <div className="equipment-rarity-track">
                    <div
                      className={`equipment-rarity-fill rarity-${entry.rarity}`}
                      style={{ width: `${Math.max(2, Math.min(entry.probability * 100, 100))}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      ) : activeTab === 'shop' ? (
        <div className="shop-grid">
          {isLoading && categories.length === 0 ? (
            <div className="card shop-empty">正在整理商店货架…</div>
          ) : categories.length === 0 ? (
            <div className="card shop-empty">当前还没有可展示的商店货架。</div>
          ) : (
            <>
              <div className="card shop-category-panel">
                <div className="shop-category-header">
                  <h3 className="shop-category-title">商店分类</h3>
                  <p className="shop-category-subtitle">{primaryCategoryOption?.description ?? '先选大类，再切换具体货架。'}</p>
                </div>

                <div className="shop-primary-tabs" role="tablist" aria-label="商店一级分类">
                  {SHOP_PRIMARY_OPTIONS.map((option) => (
                    <button
                      key={option.id}
                      type="button"
                      className={`shop-filter-pill ${activePrimaryCategory === option.id ? 'active' : ''}`}
                      aria-pressed={activePrimaryCategory === option.id}
                      onClick={() => {
                        setActivePrimaryCategory(option.id)
                        setActiveSecondaryCategory(null)
                      }}
                    >
                      <span>{option.name}</span>
                      <span className="shop-filter-pill-count">{shopSections[option.id].length}</span>
                    </button>
                  ))}
                </div>

                <div className="shop-secondary-tabs" role="tablist" aria-label="商店二级分类">
                  {visibleShopSections.map((section) => {
                    const isActive = activeShopSection?.id === section.id

                    return (
                      <button
                        key={section.id}
                        type="button"
                        className={`shop-filter-pill shop-filter-pill-secondary ${isActive ? 'active' : ''}`}
                        aria-pressed={isActive}
                        onClick={() => setActiveSecondaryCategory(section.id)}
                      >
                        {section.icon}
                        <span>{section.name}</span>
                        <span className="shop-filter-pill-count">{section.items.length}</span>
                      </button>
                    )
                  })}
                </div>
              </div>

              {activeShopSection ? (
                <div className="shop-section">
                  <h3 className="shop-section-title">
                    <span className="shop-section-heading">
                      {activeShopSection.icon} {activeShopSection.name}
                    </span>
                    <span className="shop-section-count">{activeShopSection.items.length} 件</span>
                  </h3>
                  {isBatteryLoadoutSection && (
                    <article className="card shop-battery-loadout-card">
                      <div className="shop-battery-loadout-top">
                        <div>
                          <h4 className="shop-battery-loadout-title"><BatteryFull weight="bold" size={18} /> 出门电池装载</h4>
                          <p className="shop-battery-loadout-subtitle">
                            在家时会自动充满电池，但出门只按这里设置的电量装包。{batterySupplyItem ? `购买 ${batterySupplyItem.name_cn} 可继续抬高上限。` : ''}
                          </p>
                        </div>
                        <div className="shop-battery-loadout-value">{resolvedBatteryLoadoutDraft}/{player.battery_max}</div>
                      </div>

                      <input
                        type="range"
                        className="shop-battery-loadout-slider"
                        min={0}
                        max={player.battery_max}
                        step={1}
                        value={resolvedBatteryLoadoutDraft}
                        onChange={(event) => setBatteryLoadoutDraft(Number(event.target.value))}
                        onPointerUp={handleBatteryLoadoutCommit}
                        onKeyUp={handleBatteryLoadoutCommit}
                        onBlur={handleBatteryLoadoutCommit}
                        aria-label="设置出门电池装载"
                      />

                      <div className="shop-battery-loadout-meta">
                        <span>电池负重 {formatCarryWeight(batteryLoadoutWeight)}</span>
                        {projectedCarryWeight !== null ? (
                          <span>预计出门总负重 {formatCarryWeight(projectedCarryWeight)} / {formatCarryWeight(player.carry_capacity)}</span>
                        ) : (
                          <span>当前正在外出，此设置会在下次出门时生效</span>
                        )}
                        <span>
                          {isSavingBatteryLoadout
                            ? '保存中...'
                            : resolvedBatteryLoadoutDraft === player.battery_loadout
                              ? '已保存'
                              : '即将保存...'}
                        </span>
                      </div>
                    </article>
                  )}
                  <div className="shop-card-grid">
                    {activeShopSection.items.map((item) => (
                      <div
                        key={item.id}
                        className={`shop-card ${item.is_equipped || item.is_owned ? 'owned' : ''} ${!item.requirements_met ? 'locked' : ''}`}
                      >
                        <div className="shop-card-art">
                          {renderEquipmentArt(item, item.name_cn, 'shop-card-image', 'shop-card-image-placeholder')}
                        </div>
                        <div className="shop-card-top">
                          <div className="shop-card-name">{item.name_cn}</div>
                          {SLOT_LABELS[item.slot] && <div className="shop-card-slot">{SLOT_LABELS[item.slot]}</div>}
                        </div>
                        <div className="shop-card-desc">{item.description || '暂无额外说明'}</div>
                        {item.image_status === 'preparing' && <div className="shop-card-art-note">插画生成中</div>}
                        {item.is_owned && !item.is_equipped && <div className="shop-card-owned">已购买，可直接切换</div>}
                        {item.requirements.length > 0 && (
                          <div className="shop-card-req">解锁条件：{item.requirements.join(' / ')}</div>
                        )}
                        <div className="shop-card-footer">
                          {renderShopCardFooter(item)}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="card shop-empty">当前一级分类下暂无可展示的子类。</div>
              )}
            </>
          )}
        </div>
      ) : (
        <div className="equipment-skills-panel">
          <SkillsContent />
        </div>
      )}

      {portalElement !== null && sellConfirmItem && createPortal(
        <div className="shop-sell-dialog-backdrop" onClick={closeSellConfirm}>
          <div
            className="card shop-sell-dialog"
            role="dialog"
            aria-modal="true"
            aria-labelledby="shop-sell-dialog-title"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="shop-sell-dialog-header">
              <div>
                <h3 id="shop-sell-dialog-title" className="shop-sell-dialog-title">确认出售装备</h3>
                <p className="shop-sell-dialog-subtitle">出售后会从已购列表移除，之后如果还想使用，需要重新购买。</p>
              </div>
              <button type="button" className="shop-sell-dialog-close" onClick={closeSellConfirm} disabled={sellingItemId !== null}>
                <X weight="bold" size={18} />
              </button>
            </div>

            <div className="shop-sell-dialog-preview">
              <div className="shop-sell-dialog-art">
                {renderEquipmentArt(sellConfirmItem, sellConfirmItem.name_cn, 'shop-sell-dialog-image', 'shop-sell-dialog-image-placeholder')}
              </div>
              <div className="shop-sell-dialog-meta">
                <strong>{sellConfirmItem.name_cn}</strong>
                {SLOT_LABELS[sellConfirmItem.slot] && <span>{SLOT_LABELS[sellConfirmItem.slot]}</span>}
                <span>原价 {sellConfirmItem.price} 金</span>
                <span className="shop-sell-dialog-income">回收 {sellConfirmItem.sell_price} 金</span>
              </div>
            </div>

            <div className="shop-sell-dialog-actions">
              <button type="button" className="btn btn-secondary" onClick={closeSellConfirm} disabled={sellingItemId !== null}>
                取消
              </button>
              <button type="button" className="btn btn-danger" onClick={() => void handleSellItem()} disabled={sellingItemId !== null}>
                <Coins weight="bold" size={14} /> {sellingItemId === sellConfirmItem.id ? '出售中...' : `确认出售，获得 ${sellConfirmItem.sell_price} 金`}
              </button>
            </div>
          </div>
        </div>,
        portalElement,
      )}
    </div>
  )
}
