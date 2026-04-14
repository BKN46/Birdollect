/** Login and registration page */

import { useState } from 'react'
import { usePlayerStore } from '../stores/playerStore'
import { api } from '../services/api'
import { connectWebSocket } from '../services/websocket'
import { HOME_REGION_NAMES } from '../types'
import type { HomeRegion } from '../types'
import { Bird } from '@phosphor-icons/react'
import './LoginPage.css'

export default function LoginPage() {
  const setPlayer = usePlayerStore((s) => s.setPlayer)
  const [isRegister, setIsRegister] = useState(false)
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [homeRegion, setHomeRegion] = useState<HomeRegion>('north_china')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setLoading(true)

    try {
      const res = isRegister
        ? await api.register(username, password, homeRegion)
        : await api.login(username, password)

      setPlayer(res.player)
      localStorage.setItem('birdollect_session', JSON.stringify({ player: res.player }))
      connectWebSocket(res.player.id)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'An error occurred')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="login-page">
      <div className="login-hero">
        <div className="login-bird-icon"><Bird weight="bold" size={48} /></div>
        <h1 className="login-title">Birdollect!</h1>
        <p className="login-subtitle">拍鸟！</p>
        <p className="login-desc">
          
        </p>
      </div>

      <form className="login-form card" onSubmit={handleSubmit}>
        <h2 className="form-title">{isRegister ? '注册新账号' : '登录'}</h2>

        {error && <div className="form-error">{error}</div>}

        <div className="form-field">
          <label htmlFor="username">用户名</label>
          <input
            id="username"
            className="input"
            type="text"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            placeholder="输入用户名"
            required
            minLength={2}
            maxLength={32}
          />
        </div>

        <div className="form-field">
          <label htmlFor="password">密码</label>
          <input
            id="password"
            className="input"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="输入密码"
            required
            minLength={6}
          />
        </div>

        {isRegister && (
          <div className="form-field animate-fade-in">
            <label htmlFor="region">选择常驻地区</label>
            <div className="region-grid">
              {(Object.entries(HOME_REGION_NAMES) as [HomeRegion, string][]).map(
                ([key, name]) => (
                  <button
                    key={key}
                    type="button"
                    className={`region-option ${homeRegion === key ? 'selected' : ''}`}
                    onClick={() => setHomeRegion(key)}
                  >
                    {name}
                  </button>
                ),
              )}
            </div>
          </div>
        )}

        <button className="btn btn-primary login-btn" type="submit" disabled={loading}>
          {loading ? '请稍候...' : isRegister ? '注册' : '登录'}
        </button>

        <button
          type="button"
          className="toggle-mode"
          onClick={() => {
            setIsRegister(!isRegister)
            setError('')
          }}
        >
          {isRegister ? '已有账号？点击登录' : '没有账号？点击注册'}
        </button>
      </form>
    </div>
  )
}
