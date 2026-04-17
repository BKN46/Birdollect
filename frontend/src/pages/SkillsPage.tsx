/** Skills page - View and track skill progression */

import { usePlayerStore } from '../stores/playerStore'
import { MagnifyingGlass, EyeSlash, Camera, Binoculars, Palette, Backpack, MapTrifold, Star } from '@phosphor-icons/react'
import type { Icon } from '@phosphor-icons/react'
import './SkillsPage.css'

export const SKILL_INFO: Record<string, { icon: Icon; name: string; desc: string }> = {
  scouting: { icon: MagnifyingGlass, name: '寻鸟', desc: '探索能力与高级地点解锁' },
  stealth: { icon: EyeSlash, name: '隐匿', desc: '降低鸟类警觉度的影响' },
  snap: { icon: Camera, name: '抓拍', desc: '提升高敏捷行为的成片率' },
  telephoto: { icon: Binoculars, name: '长焦使用', desc: '降低长焦镜头操作负担' },
  aesthetics: { icon: Palette, name: '审美', desc: '提升高稀有度卡片概率' },
  packing: { icon: Backpack, name: '收纳', desc: '提高负重上限并减轻高负重压力' },
  travel: { icon: MapTrifold, name: '旅行', desc: '缩短旅行时间' },
}

export function SkillsContent() {
  const player = usePlayerStore((s) => s.player)

  if (!player) return null

  return (
    <div className="skills-list">
      {Object.entries(SKILL_INFO).map(([key, info]) => {
        const skill = player.skills[key]
        const level = skill?.level ?? 1
        const xp = skill?.experience ?? 0
        const xpNeeded = Math.round(100 * Math.pow(level, 1.5))
        const xpPercent = Math.min(100, Math.round((xp / xpNeeded) * 100))
        const IconComp = info.icon

        return (
          <div key={key} className="card skill-card animate-fade-in">
            <div className="skill-header">
              <span className="skill-icon"><IconComp weight="bold" size={22} /></span>
              <div className="skill-info">
                <span className="skill-name">{info.name}</span>
                <span className="skill-desc">{info.desc}</span>
              </div>
              <span className="skill-level">Lv.{level}</span>
            </div>
            <div className="skill-xp">
              <div className="supply-track">
                <div
                  className="supply-fill"
                  style={{
                    width: `${xpPercent}%`,
                    background: 'var(--color-moss)',
                  }}
                />
              </div>
              <span className="xp-text">{Math.round(xp)} / {xpNeeded}</span>
            </div>
          </div>
        )
      })}
    </div>
  )
}

export default function SkillsPage() {
  const player = usePlayerStore((s) => s.player)

  if (!player) return null

  return (
    <div className="skills-page">
      <h2 className="page-title"><Star weight="bold" size={20} /> 技能成长</h2>
      <SkillsContent />
    </div>
  )
}
