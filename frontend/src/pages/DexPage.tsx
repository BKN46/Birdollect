/** Dex page - Bird collection progress */

import { useEffect, useState } from 'react'
import { api } from '../services/api'
import { BookOpen, Image, MagnifyingGlass, MagnifyingGlassPlus, X } from '@phosphor-icons/react'
import { IUCN_COLORS, formatPhotoFileSize } from '../types'
import type { DexCard, DexData, DexEntry } from '../types'
import './DexPage.css'

export default function DexPage() {
  const [dex, setDex] = useState<DexData | null>(null)
  const [loading, setLoading] = useState(true)
  const [selectedEntry, setSelectedEntry] = useState<DexEntry | null>(null)
  const [selectedCard, setSelectedCard] = useState<DexCard | null>(null)

  useEffect(() => {
    api.getDex().then(setDex).finally(() => setLoading(false))
  }, [])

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

  if (loading) return <div className="loading">加载中...</div>
  if (!dex) return null

  const closeEntry = () => {
    setSelectedCard(null)
    setSelectedEntry(null)
  }

  return (
    <div className="dex-page">
      <h2 className="page-title"><BookOpen weight="bold" size={20} /> 鸟类图鉴</h2>

      {/* Progress overview */}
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

      {/* Dex entries */}
      {dex.entries.length === 0 ? (
        <div className="card empty-dex">
          <div className="empty-icon"><MagnifyingGlass weight="bold" size={40} /></div>
          <p>还没有发现任何鸟类</p>
          <p className="hint">开始拍摄来解锁图鉴吧！</p>
        </div>
      ) : (
        <div className="dex-grid">
          {dex.entries.map((entry) => (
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
                <span
                  className="iucn-badge"
                  style={{ background: IUCN_COLORS[entry.iucn_level] ?? '#999' }}
                >
                  {entry.iucn_level}
                </span>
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

      {selectedEntry && (
        <div className="dex-modal-backdrop" onClick={closeEntry}>
          <div className="card dex-modal" onClick={(event) => event.stopPropagation()}>
            <div className="dex-modal-header">
              <div>
                <div className="dex-modal-title-row">
                  <h3 className="dex-modal-title">{selectedEntry.name_cn}</h3>
                  <span
                    className="iucn-badge"
                    style={{ background: IUCN_COLORS[selectedEntry.iucn_level] ?? '#999' }}
                  >
                    {selectedEntry.iucn_level}
                  </span>
                </div>
                <p className="dex-modal-subtitle">{selectedEntry.name_en} · {selectedEntry.scientific_name}</p>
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
                      稀有度 {selectedCard.card_rarity} · 文件 {formatPhotoFileSize(selectedCard.file_size)} · 数量 ×{selectedCard.quantity}
                    </p>
                    <p>点赞 {selectedCard.like_value} · 硬盘售价 {selectedCard.money_value}</p>
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
