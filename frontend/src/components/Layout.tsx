/** Main layout with bottom navigation */

import { NavLink } from 'react-router-dom'
import { usePlayerStore } from '../stores/playerStore'
import type { ReactNode } from 'react'
import { Bird, ThumbsUp, Coins, Camera, MapTrifold, Stack, BookOpen, Backpack, Star } from '@phosphor-icons/react'
import './Layout.css'

interface LayoutProps {
  children: ReactNode
}

export default function Layout({ children }: LayoutProps) {
  const player = usePlayerStore((s) => s.player)
  const isConnected = usePlayerStore((s) => s.isConnected)
  const toasts = usePlayerStore((s) => s.toasts)
  const removeToast = usePlayerStore((s) => s.removeToast)

  return (
    <div className="layout">
      {/* Toast notifications */}
      {toasts.length > 0 && (
        <div className="toast-container">
          {toasts.map((toast) => (
            <div
              key={toast.id}
              className={`toast toast-${toast.type}`}
              onClick={() => removeToast(toast.id)}
            >
              {toast.message}
            </div>
          ))}
        </div>
      )}

      {/* Top bar */}
      <header className="top-bar">
        <div className="top-bar-inner container">
          <h1 className="logo"><Bird weight="bold" size={20} /> Birdollect!</h1>
          <div className="top-stats">
            <span className="stat">
              <ThumbsUp weight="bold" size={16} />
              {player?.likes ?? 0}
            </span>
            <span className="stat">
              <Coins weight="bold" size={16} />
              {player?.money ?? 0}
            </span>
            <span className={`connection-dot ${isConnected ? 'online' : 'offline'}`} />
          </div>
        </div>
      </header>

      {/* Main content */}
      <main className="main-content container">
        {children}
      </main>

      {/* Bottom navigation */}
      <nav className="bottom-nav">
        <NavLink to="/" className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}>
          <span className="nav-icon"><Camera weight="bold" /></span>
          <span className="nav-label">拍摄</span>
        </NavLink>
        <NavLink to="/regions" className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}>
          <span className="nav-icon"><MapTrifold weight="bold" /></span>
          <span className="nav-label">地区</span>
        </NavLink>
        <NavLink to="/inventory" className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}>
          <span className="nav-icon"><Stack weight="bold" /></span>
          <span className="nav-label">硬盘</span>
        </NavLink>
        <NavLink to="/dex" className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}>
          <span className="nav-icon"><BookOpen weight="bold" /></span>
          <span className="nav-label">图鉴</span>
        </NavLink>
        <NavLink to="/equipment" className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}>
          <span className="nav-icon"><Backpack weight="bold" /></span>
          <span className="nav-label">装备</span>
        </NavLink>
        <NavLink to="/skills" className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}>
          <span className="nav-icon"><Star weight="bold" /></span>
          <span className="nav-label">技能</span>
        </NavLink>
      </nav>
    </div>
  )
}
