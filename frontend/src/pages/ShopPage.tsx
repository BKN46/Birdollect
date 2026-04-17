/** Equipment page - View equipped items and shop for new gear */

import { useEffect, useState } from 'react'
import { usePlayerStore } from '../stores/playerStore'
import { api } from '../services/api'
import { formatCarryWeight, formatStorage } from '../types'
import type { ShopCategoryData, ShopItemData } from '../types'
import { Camera, Binoculars, TShirt, Coins, Lock, Backpack, ShoppingCart, HardDrive, Star } from '@phosphor-icons/react'
import { SkillsContent } from './SkillsPage'
import './ShopPage.css'

type TabView = 'equipment' | 'shop' | 'skills'
type ShopPrimaryCategoryId = 'gear' | 'supplies'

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
  shop_supplies: <Backpack weight="bold" size={16} />,
  shop_hard_drive: <HardDrive weight="bold" size={16} />,
}

const SLOT_LABELS: Record<string, string> = {
  camera: '相机',
  lens: '镜头',
  clothing: '服装',
  backpack: '背包',
}

const SHOP_PRIMARY_OPTIONS: Array<{
  id: ShopPrimaryCategoryId
  name: string
  description: string
}> = [
  {
    id: 'gear',
    name: '器材',
    description: '查看相机、镜头、服装与背包等长期装备。',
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
  const shopSections = buildShopSubcategorySections(categories)
  const primaryCategoryOption = SHOP_PRIMARY_OPTIONS.find((option) => option.id === activePrimaryCategory)
  const visibleShopSections = shopSections[activePrimaryCategory]
  const activeShopSection = visibleShopSections.find((section) => section.id === activeSecondaryCategory) ?? visibleShopSections[0] ?? null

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
      return <span className="locked-text"><Coins weight="bold" size={14} /> {item.price}</span>
    }
    if (!item.can_purchase) {
      return <span className="locked-text">当前无需购买</span>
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
                          {renderPurchaseButton(item)}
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
    </div>
  )
}
