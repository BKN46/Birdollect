import { useEffect, useMemo, useState } from 'react'
import { usePlayerStore } from '../stores/playerStore'
import { api } from '../services/api'
import type { AdminData, CardStack } from '../types'
import { Question, Coins, Stack, Image, Backpack, Camera } from '@phosphor-icons/react'
import { SKILL_INFO } from './SkillsPage'
import './HelpPage.css'

const GAMEPLAY_STEPS = [
  '在家附近拍摄可以立刻开始挂机，适合作为稳定保底收益来源。',
  '去其他地区拍摄需要先旅行，到达后才会进入拍摄状态。',
  '系统每分钟会结算一次观察结果，可能遭遇 0 到多次鸟类活动。',
  '成功成片后会获得照片卡堆、图鉴进度、点赞和技能经验。',
  '电池、食物或存储卡任意一项耗尽时，本轮拍摄会结束，系统会立刻帮你收工回家。',
  '回家后可以整理硬盘、出售卡片、切换装备，再重新出发。',
]

const RARITY_EXPLANATIONS = [
  {
    label: '玩法稀有度',
    value: '常见 / 少见 / 稀有 / 史诗 / 传奇',
    description: '决定鸟类有多难遇见，主要影响遭遇难度与长期收藏目标。',
  },
  {
    label: '卡片稀有度',
    value: '普通 / 银牌 / 金牌 / 竞赛级 / 收藏级',
    description: '决定这次成片的质量与价值，不改变鸟本身的玩法稀有度。',
  },
  {
    label: '综合评分',
    value: '0 - 1000 分',
    description: '综合卡片稀有度、鸟类稀有度、濒危度、行为稀缺度和相机素质。',
  },
]

const IUCN_LEVELS = [
  { code: 'LC', name: '无危', description: '野外总体稳定，更多代表常见保护状态。', color: '#4CAF50' },
  { code: 'NT', name: '近危', description: '尚未达到受胁门槛，但已经需要关注。', color: '#8BC34A' },
  { code: 'VU', name: '易危', description: '面临明确的种群下降风险。', color: '#FFC107' },
  { code: 'EN', name: '濒危', description: '已处于较高灭绝风险阶段。', color: '#FF9800' },
  { code: 'CR', name: '极危', description: '极高风险等级，通常也是收藏与保护层面的重点。', color: '#F44336' },
]

const EQUIPMENT_HELP = [
  { label: '相机', description: '影响画质能力，并参与卡片综合评分。' },
  { label: '镜头', description: '影响接近距离与长焦操作负担。' },
  { label: '服装', description: '影响隐匿能力，降低惊飞概率。' },
  { label: '背包', description: '决定负重上限；高负重会让拍摄中的食物消耗更快。' },
  { label: '硬盘', description: '决定长期可保存的卡片总容量，满了需要整理或升级。' },
]

function formatDateTimeLocal(date: Date): string {
  const offsetMs = date.getTimezoneOffset() * 60_000
  return new Date(date.getTime() - offsetMs).toISOString().slice(0, 16)
}

export default function HelpPage() {
  const player = usePlayerStore((s) => s.player)
  const cardStacks = usePlayerStore((s) => s.cardStacks)
  const setCardStacks = usePlayerStore((s) => s.setCardStacks)
  const shopCategories = usePlayerStore((s) => s.shopCategories)
  const setShopCategories = usePlayerStore((s) => s.setShopCategories)
  const updatePlayer = usePlayerStore((s) => s.updatePlayer)
  const invalidateDexCache = usePlayerStore((s) => s.invalidateDexCache)
  const addToast = usePlayerStore((s) => s.addToast)

  const [adminData, setAdminData] = useState<AdminData | null>(null)
  const [adminLoading, setAdminLoading] = useState(false)
  const [busyAction, setBusyAction] = useState<string | null>(null)

  const [moneyDelta, setMoneyDelta] = useState(1000)
  const [selectedBirdId, setSelectedBirdId] = useState('')
  const [selectedBehaviorId, setSelectedBehaviorId] = useState('')
  const [selectedCardRarity, setSelectedCardRarity] = useState('normal')
  const [selectedTemplateNumber, setSelectedTemplateNumber] = useState(1)
  const [cardQuantity, setCardQuantity] = useState(1)
  const [cardObtainedAt, setCardObtainedAt] = useState(() => formatDateTimeLocal(new Date()))
  const [selectedRemoveStackId, setSelectedRemoveStackId] = useState<number | null>(null)
  const [removeQuantity, setRemoveQuantity] = useState(1)
  const [cardPrompt, setCardPrompt] = useState('')
  const [selectedEquipmentId, setSelectedEquipmentId] = useState('')
  const [equipmentPrompt, setEquipmentPrompt] = useState('')

  const isAdmin = player?.username === 'BKN'

  const loadAdminPanel = async () => {
    if (!isAdmin) {
      return
    }

    try {
      setAdminLoading(true)
      const [admin, inventory, shop] = await Promise.all([
        api.getAdminData(),
        api.getInventory(),
        api.getShop(),
      ])
      setAdminData(admin)
      setCardStacks(inventory.stacks)
      updatePlayer({
        hard_drive_used: inventory.hard_drive_used,
        hard_drive_capacity: inventory.hard_drive_capacity,
      })
      setShopCategories(shop.categories)
    } catch (error) {
      addToast(error instanceof Error ? error.message : '管理数据加载失败', 'error')
    } finally {
      setAdminLoading(false)
    }
  }

  const refreshInventory = async () => {
    const inventory = await api.getInventory()
    setCardStacks(inventory.stacks)
    updatePlayer({
      hard_drive_used: inventory.hard_drive_used,
      hard_drive_capacity: inventory.hard_drive_capacity,
    })
  }

  useEffect(() => {
    if (!isAdmin) {
      return
    }
    void loadAdminPanel()
  }, [isAdmin])

  const birdOptions = adminData?.birds ?? []
  const cardRarityOptions = adminData?.card_rarities ?? []
  const equipmentOptions = adminData?.equipment ?? []

  useEffect(() => {
    if (birdOptions.length === 0) {
      return
    }
    if (!selectedBirdId || !birdOptions.some((bird) => bird.id === selectedBirdId)) {
      setSelectedBirdId(birdOptions[0]?.id ?? '')
    }
  }, [birdOptions, selectedBirdId])

  const selectedBird = useMemo(
    () => birdOptions.find((bird) => bird.id === selectedBirdId) ?? birdOptions[0] ?? null,
    [birdOptions, selectedBirdId],
  )

  useEffect(() => {
    if (!selectedBird) {
      return
    }
    if (!selectedBehaviorId || !selectedBird.behaviors.some((behavior) => behavior.id === selectedBehaviorId)) {
      setSelectedBehaviorId(selectedBird.behaviors[0]?.id ?? '')
    }
  }, [selectedBird, selectedBehaviorId])

  useEffect(() => {
    if (cardRarityOptions.length === 0) {
      return
    }
    if (!cardRarityOptions.some((rarity) => rarity.id === selectedCardRarity)) {
      setSelectedCardRarity(cardRarityOptions[0]?.id ?? 'normal')
    }
  }, [cardRarityOptions, selectedCardRarity])

  useEffect(() => {
    if (equipmentOptions.length === 0) {
      return
    }
    if (!selectedEquipmentId || !equipmentOptions.some((item) => item.id === selectedEquipmentId)) {
      setSelectedEquipmentId(equipmentOptions[0]?.id ?? '')
    }
  }, [equipmentOptions, selectedEquipmentId])

  const removableStacks = useMemo(
    () => [...cardStacks].sort((left, right) => Date.parse(right.last_obtained_at) - Date.parse(left.last_obtained_at)),
    [cardStacks],
  )

  useEffect(() => {
    if (removableStacks.length === 0) {
      setSelectedRemoveStackId(null)
      return
    }

    if (selectedRemoveStackId === null || !removableStacks.some((stack) => stack.id === selectedRemoveStackId)) {
      setSelectedRemoveStackId(removableStacks[0]?.id ?? null)
    }
  }, [removableStacks, selectedRemoveStackId])

  const selectedRemoveStack = useMemo(
    () => removableStacks.find((stack) => stack.id === selectedRemoveStackId) ?? null,
    [removableStacks, selectedRemoveStackId],
  )

  useEffect(() => {
    if (!selectedRemoveStack) {
      return
    }
    setRemoveQuantity((current) => Math.min(Math.max(current, 1), selectedRemoveStack.quantity))
  }, [selectedRemoveStack])

  if (!player) {
    return null
  }

  const handleAdjustMoney = async () => {
    if (!Number.isFinite(moneyDelta) || moneyDelta === 0) {
      addToast('请输入非 0 的金钱变化值', 'error')
      return
    }

    try {
      setBusyAction('money')
      const result = await api.adminAdjustMoney(moneyDelta)
      addToast(result.message, 'success')
    } catch (error) {
      addToast(error instanceof Error ? error.message : '金钱调整失败', 'error')
    } finally {
      setBusyAction(null)
    }
  }

  const handleAddCard = async () => {
    if (!selectedBird || !selectedBehaviorId || !selectedCardRarity) {
      addToast('请先选择完整的卡片参数', 'error')
      return
    }

    try {
      setBusyAction('add-card')
      const obtainedAt = cardObtainedAt ? new Date(cardObtainedAt).toISOString() : null
      const result = await api.adminAddCard(
        selectedBird.id,
        selectedBehaviorId,
        selectedTemplateNumber,
        selectedCardRarity,
        Math.max(1, cardQuantity),
        obtainedAt,
      )
      await refreshInventory()
      invalidateDexCache()
      addToast(result.message, 'success')
    } catch (error) {
      addToast(error instanceof Error ? error.message : '添加卡片失败', 'error')
    } finally {
      setBusyAction(null)
    }
  }

  const handleRemoveCard = async () => {
    if (!selectedRemoveStack) {
      addToast('当前没有可删除的卡片', 'error')
      return
    }

    try {
      setBusyAction('remove-card')
      const result = await api.adminRemoveCard(selectedRemoveStack.id, Math.max(1, removeQuantity))
      await refreshInventory()
      invalidateDexCache()
      addToast(result.message, 'success')
    } catch (error) {
      addToast(error instanceof Error ? error.message : '删除卡片失败', 'error')
    } finally {
      setBusyAction(null)
    }
  }

  const handleRegenerateCardArt = async () => {
    if (!selectedBird || !selectedBehaviorId) {
      addToast('请先选择要重绘的鸟类素材', 'error')
      return
    }

    try {
      setBusyAction('regen-card-art')
      const result = await api.adminRegenerateCardArt(
        selectedBird.id,
        selectedBehaviorId,
        selectedTemplateNumber,
        cardPrompt,
      )
      addToast(result.message, 'success')
    } catch (error) {
      addToast(error instanceof Error ? error.message : '鸟类图片重绘失败', 'error')
    } finally {
      setBusyAction(null)
    }
  }

  const handleRegenerateEquipmentArt = async () => {
    if (!selectedEquipmentId) {
      addToast('请先选择装备', 'error')
      return
    }

    try {
      setBusyAction('regen-equipment-art')
      const result = await api.adminRegenerateEquipmentArt(selectedEquipmentId, equipmentPrompt)
      addToast(result.message, 'success')
    } catch (error) {
      addToast(error instanceof Error ? error.message : '装备图片重绘失败', 'error')
    } finally {
      setBusyAction(null)
    }
  }

  return (
    <div className="help-page">
      <h2 className="page-title"><Question weight="bold" size={20} /> 帮助</h2>

      <section className="card help-section help-warning">
        <h3>AI生成声明</h3>
        <p>Birdollect! 的图片全部使用付费AI生成，版权归属于作者BKN，分享遵循CC协议</p>
        <p>所生成鸟类生物学图片会存在事实性错误以及误导性内容，切勿作为严谨科普传播</p>
        <a href='https://afdian.com/a/ToogleBot' target="_blank" style={{fontSize: 12}}>这是一个非盈利兴趣项目，可以点击赞助帮忙回血</a>
      </section>
      <section className="card help-section">
        <div className="help-section-header">
          <Camera weight="bold" size={20} />
          <div>
            <h3>游戏玩法说明</h3>
            <p>Birdollect! 的核心循环是准备、挂机观察、回收照片与持续成长。</p>
          </div>
        </div>
        <div className="help-bullet-list">
          {GAMEPLAY_STEPS.map((item) => (
            <p key={item}>{item}</p>
          ))}
        </div>
      </section>

      <section className="card help-section">
        <div className="help-section-header">
          <Stack weight="bold" size={20} />
          <div>
            <h3>稀有度说明</h3>
            <p>玩法稀有度与卡片稀有度是两套不同的系统。</p>
          </div>
        </div>
        <div className="help-definition-grid">
          {RARITY_EXPLANATIONS.map((item) => (
            <article key={item.label} className="help-definition-card">
              <strong>{item.label}</strong>
              <span>{item.value}</span>
              <p>{item.description}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="card help-section">
        <div className="help-section-header">
          <Image weight="bold" size={20} />
          <div>
            <h3>濒危度分级说明</h3>
            <p>图鉴中的 IUCN 标记主要反映保护学意义上的濒危程度。</p>
          </div>
        </div>
        <div className="help-definition-grid">
          {IUCN_LEVELS.map((item) => (
            <article key={item.code} className="help-definition-card">
              <div className="help-iucn-row">
                <span className="help-iucn-badge" style={{ backgroundColor: item.color }}>{item.code}</span>
                <strong>{item.name}</strong>
              </div>
              <p>{item.description}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="card help-section">
        <div className="help-section-header">
          <Backpack weight="bold" size={20} />
          <div>
            <h3>设备说明</h3>
            <p>不同装备会影响拍摄效率、携行能力和长期收藏节奏。</p>
          </div>
        </div>
        <div className="help-definition-grid">
          {EQUIPMENT_HELP.map((item) => (
            <article key={item.label} className="help-definition-card">
              <strong>{item.label}</strong>
              <p>{item.description}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="card help-section">
        <div className="help-section-header">
          <Question weight="bold" size={20} />
          <div>
            <h3>技能说明</h3>
            <p>技能会随着拍摄进度自然成长，并持续改善挂机表现。</p>
          </div>
        </div>
        <div className="help-definition-grid">
          {Object.values(SKILL_INFO).map((item) => (
            <article key={item.name} className="help-definition-card">
              <strong>{item.name}</strong>
              <p>{item.desc}</p>
            </article>
          ))}
        </div>
      </section>

      {isAdmin && (
        <section className="card help-section admin-section">
          <div className="help-section-header admin-section-header">
            <Coins weight="bold" size={20} />
            <div>
              <h3>管理界面</h3>
              <p>BKN 账号专用测试工具。素材重绘会异步排队，完成后会自动覆盖原图。</p>
            </div>
          </div>

          {adminLoading && <div className="help-admin-status">正在载入管理数据…</div>}

          <div className="help-admin-grid">
            <article className="help-admin-card">
              <h4>金钱调整</h4>
              <label className="help-field">
                <span>变化值</span>
                <input
                  type="number"
                  value={moneyDelta}
                  onChange={(event) => setMoneyDelta(Number(event.target.value))}
                />
              </label>
              <p className="help-admin-note">输入正数增加，输入负数减少，最低不会小于 0。</p>
              <button
                type="button"
                className="btn btn-primary"
                disabled={busyAction === 'money'}
                onClick={() => void handleAdjustMoney()}
              >
                {busyAction === 'money' ? '处理中...' : '应用金钱变更'}
              </button>
            </article>

            <article className="help-admin-card">
              <h4>添加卡片</h4>
              <div className="help-field-grid">
                <label className="help-field">
                  <span>鸟类</span>
                  <select value={selectedBirdId} onChange={(event) => setSelectedBirdId(event.target.value)}>
                    {birdOptions.map((bird) => (
                      <option key={bird.id} value={bird.id}>{bird.name_cn}</option>
                    ))}
                  </select>
                </label>

                <label className="help-field">
                  <span>动作</span>
                  <select value={selectedBehaviorId} onChange={(event) => setSelectedBehaviorId(event.target.value)}>
                    {(selectedBird?.behaviors ?? []).map((behavior) => (
                      <option key={behavior.id} value={behavior.id}>{behavior.name_cn}</option>
                    ))}
                  </select>
                </label>

                <label className="help-field">
                  <span>模板</span>
                  <select
                    value={selectedTemplateNumber}
                    onChange={(event) => setSelectedTemplateNumber(Number(event.target.value))}
                  >
                    <option value={1}>I</option>
                    <option value={2}>II</option>
                    <option value={3}>III</option>
                  </select>
                </label>

                <label className="help-field">
                  <span>稀有度</span>
                  <select value={selectedCardRarity} onChange={(event) => setSelectedCardRarity(event.target.value)}>
                    {cardRarityOptions.map((rarity) => (
                      <option key={rarity.id} value={rarity.id}>{rarity.name_cn}</option>
                    ))}
                  </select>
                </label>

                <label className="help-field">
                  <span>数量</span>
                  <input
                    type="number"
                    min={1}
                    value={cardQuantity}
                    onChange={(event) => setCardQuantity(Number(event.target.value) || 1)}
                  />
                </label>

                <label className="help-field">
                  <span>获得时间</span>
                  <input
                    type="datetime-local"
                    value={cardObtainedAt}
                    onChange={(event) => setCardObtainedAt(event.target.value)}
                  />
                </label>
              </div>
              <button
                type="button"
                className="btn btn-primary"
                disabled={busyAction === 'add-card'}
                onClick={() => void handleAddCard()}
              >
                {busyAction === 'add-card' ? '添加中...' : '添加卡片'}
              </button>
            </article>

            <article className="help-admin-card">
              <h4>删除卡片</h4>
              <label className="help-field">
                <span>卡堆</span>
                <select
                  value={selectedRemoveStackId ?? ''}
                  onChange={(event) => setSelectedRemoveStackId(Number(event.target.value))}
                >
                  {removableStacks.map((stack: CardStack) => (
                    <option key={stack.id} value={stack.id}>
                      {stack.display_name} · ×{stack.quantity}
                    </option>
                  ))}
                </select>
              </label>
              <label className="help-field">
                <span>删除数量</span>
                <input
                  type="number"
                  min={1}
                  max={selectedRemoveStack?.quantity ?? 1}
                  value={removeQuantity}
                  onChange={(event) => setRemoveQuantity(Number(event.target.value) || 1)}
                />
              </label>
              <button
                type="button"
                className="btn btn-danger"
                disabled={busyAction === 'remove-card' || !selectedRemoveStack}
                onClick={() => void handleRemoveCard()}
              >
                {busyAction === 'remove-card' ? '删除中...' : '删除卡片'}
              </button>
            </article>

            <article className="help-admin-card">
              <h4>重绘鸟类图片</h4>
              <div className="help-field-grid">
                <label className="help-field">
                  <span>鸟类</span>
                  <select value={selectedBirdId} onChange={(event) => setSelectedBirdId(event.target.value)}>
                    {birdOptions.map((bird) => (
                      <option key={bird.id} value={bird.id}>{bird.name_cn}</option>
                    ))}
                  </select>
                </label>

                <label className="help-field">
                  <span>动作</span>
                  <select value={selectedBehaviorId} onChange={(event) => setSelectedBehaviorId(event.target.value)}>
                    {(selectedBird?.behaviors ?? []).map((behavior) => (
                      <option key={behavior.id} value={behavior.id}>{behavior.name_cn}</option>
                    ))}
                  </select>
                </label>

                <label className="help-field">
                  <span>模板</span>
                  <select
                    value={selectedTemplateNumber}
                    onChange={(event) => setSelectedTemplateNumber(Number(event.target.value))}
                  >
                    <option value={1}>I</option>
                    <option value={2}>II</option>
                    <option value={3}>III</option>
                  </select>
                </label>
              </div>
              <label className="help-field">
                <span>提示词</span>
                <textarea
                  rows={4}
                  value={cardPrompt}
                  onChange={(event) => setCardPrompt(event.target.value)}
                  placeholder="留空则使用系统默认提示词"
                />
              </label>
              <button
                type="button"
                className="btn btn-primary"
                disabled={busyAction === 'regen-card-art'}
                onClick={() => void handleRegenerateCardArt()}
              >
                {busyAction === 'regen-card-art' ? '提交中...' : '重绘鸟类图片'}
              </button>
            </article>

            <article className="help-admin-card">
              <h4>重绘装备图片</h4>
              <label className="help-field">
                <span>装备</span>
                <select value={selectedEquipmentId} onChange={(event) => {
                  setSelectedEquipmentId(event.target.value)
                  setEquipmentPrompt(`生成一张${event.target.value}的手绘风格的彩色图片，不添加任何文字，正侧面45度视角，背景白色`)
                }}>
                  {equipmentOptions.map((item) => (
                    <option key={item.id} value={item.id}>{item.name_cn}</option>
                  ))}
                </select>
              </label>
              <label className="help-field">
                <span>提示词</span>
                <textarea
                  rows={4}
                  value={equipmentPrompt}
                  onChange={(event) => setEquipmentPrompt(event.target.value)}
                  placeholder="留空则使用系统默认提示词"
                />
              </label>
              <button
                type="button"
                className="btn btn-primary"
                disabled={busyAction === 'regen-equipment-art'}
                onClick={() => void handleRegenerateEquipmentArt()}
              >
                {busyAction === 'regen-equipment-art' ? '提交中...' : '重绘装备图片'}
              </button>
            </article>
          </div>
        </section>
      )}

      {isAdmin && shopCategories.length > 0 && (
        <section className="card help-section admin-section-summary">
          <div className="help-section-header">
            <Backpack weight="bold" size={20} />
            <div>
              <h3>管理数据概览</h3>
              <p>当前已载入 {birdOptions.length} 种鸟类、{cardRarityOptions.length} 档卡片稀有度、{equipmentOptions.length} 件装备。</p>
            </div>
          </div>
        </section>
      )}
    </div>
  )
}