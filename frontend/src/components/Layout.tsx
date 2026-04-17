/** Main layout with bottom navigation */

import { useEffect, useState } from 'react'
import { NavLink } from 'react-router-dom'
import { usePlayerStore } from '../stores/playerStore'
import { connectWebSocket } from '../services/websocket'
import type { ReactNode } from 'react'
import { Bird, ThumbsUp, Coins, Camera, Stack, BookOpen, Backpack, Trophy, Question } from '@phosphor-icons/react'
import './Layout.css'

interface LayoutProps {
  children: ReactNode
}

export default function Layout({ children }: LayoutProps) {
  const player = usePlayerStore((s) => s.player)
  const isConnected = usePlayerStore((s) => s.isConnected)
  const reconnectPrompt = usePlayerStore((s) => s.reconnectPrompt)
  const toasts = usePlayerStore((s) => s.toasts)
  const removeToast = usePlayerStore((s) => s.removeToast)
  const [now, setNow] = useState(() => Date.now())

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 250)
    return () => window.clearInterval(timer)
  }, [])

  const isTicking = player?.current_state === 'shooting' && isConnected
  const nextTickAt = player?.next_tick_at ? Date.parse(player.next_tick_at) : Number.NaN
  const hasNextTick = Number.isFinite(nextTickAt)
  const remainingMs = isTicking && hasNextTick ? Math.max(0, nextTickAt - now) : 0
  const remainingSeconds = Math.ceil(remainingMs / 1000)
  const progressPercent = isTicking && hasNextTick
    ? Math.min(100, Math.max(0, ((60000 - remainingMs) / 60000) * 100))
    : 0
  const progressDegrees = progressPercent * 3.6
  const progressLabel = !isConnected
    ? '连接中断'
    : isTicking
      ? hasNextTick
        ? `距下次结算 ${remainingSeconds} 秒`
        : '同步结算时钟中'
      : '未在拍摄'
  const tickRingState = !isConnected
    ? 'offline'
    : isTicking
      ? hasNextTick
        ? 'active'
        : 'syncing'
      : 'idle'
  const tickRingBackground = !isConnected
    ? 'conic-gradient(#ef5350 360deg, rgba(239, 83, 80, 0.18) 0deg)'
    : isTicking && hasNextTick
      ? `conic-gradient(var(--color-moss) ${progressDegrees}deg, rgba(184, 149, 106, 0.18) ${progressDegrees}deg 360deg)`
      : 'conic-gradient(rgba(184, 149, 106, 0.26) 360deg, rgba(184, 149, 106, 0.18) 0deg)'

  const handleManualReconnect = () => {
    if (!player) {
      return
    }
    connectWebSocket(player.id, { force: true })
  }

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
      <header className="top-shell">
        <div className="top-bar">
          <div className="top-bar-inner container">
            <div className="logo-cluster">
              <h1 className="logo"><Bird weight="bold" size={20} /> Birdollect!</h1>
              <div
                className={`tick-ring ${tickRingState}`}
                style={{ background: tickRingBackground }}
                title={progressLabel}
                aria-label={progressLabel}
              >
                {/* <span className="tick-ring-center">{tickRingValue}</span> */}
              </div>
            </div>
            <div className="top-stats">
              <span className="stat">
                <ThumbsUp weight="bold" size={16} />
                {player?.likes ?? 0}
              </span>
              <span className="stat">
                <Coins weight="bold" size={16} />
                {player?.money ?? 0}
              </span>
            </div>
          </div>
        </div>
      </header>

      {/* Main content */}
      <main className="main-content container">
        {reconnectPrompt && player && (
          <section className="card connection-alert" role="alert">
            <div className="connection-alert-copy">
              <strong>连接已被其他登录接管</strong>
              <p>{reconnectPrompt}</p>
            </div>
            <button type="button" className="btn btn-primary btn-sm" onClick={handleManualReconnect}>
              手动重连
            </button>
          </section>
        )}
        {children}
      </main>

      {/* Bottom navigation */}
      <nav className="bottom-nav">
        <NavLink to="/" className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}>
          <span className="nav-icon"><Camera weight="bold" /></span>
          <span className="nav-label">拍摄</span>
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
        <NavLink to="/rankings" className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}>
          <span className="nav-icon"><Trophy weight="bold" /></span>
          <span className="nav-label">排行</span>
        </NavLink>
        <NavLink to="/help" className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}>
          <span className="nav-icon"><Question weight="bold" /></span>
          <span className="nav-label">帮助</span>
        </NavLink>
      </nav>
    </div>
  )
}
