import { useState, useEffect } from 'react'
import { Routes, Route, Navigate } from 'react-router-dom'
import { usePlayerStore } from './stores/playerStore'
import { connectWebSocket } from './services/websocket'
import type { Player } from './types'
import Layout from './components/Layout'
import LoginNoticeDialog from './components/LoginNoticeDialog'
import LoginPage from './pages/LoginPage'
import HomePage from './pages/HomePage'
import RegionsPage from './pages/RegionsPage'
import InventoryPage from './pages/InventoryPage'
import DexPage from './pages/DexPage'
import EquipmentPage from './pages/ShopPage'
import RankingsPage from './pages/RankingsPage'
import SkillsPage from './pages/SkillsPage'
import HelpPage from './pages/HelpPage'

function App() {
  const player = usePlayerStore((s) => s.player)
  const [restoring, setRestoring] = useState(true)

  // Restore session from localStorage on mount
  useEffect(() => {
    const saved = localStorage.getItem('birdollect_session')
    if (saved) {
      try {
        const session = JSON.parse(saved) as { player?: Player | { id?: unknown } }
        if (!session.player || typeof session.player.id !== 'number') {
          throw new Error('Invalid session')
        }

        usePlayerStore.getState().setPlayer(session.player as Player)
        connectWebSocket(session.player.id)
      } catch {
        localStorage.removeItem('birdollect_session')
      }
    }
    setRestoring(false)
  }, [])

  if (restoring) return null
  if (!player) return <LoginPage />

  return (
    <>
      <Layout>
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/regions" element={<RegionsPage />} />
          <Route path="/inventory" element={<InventoryPage />} />
          <Route path="/dex" element={<DexPage />} />
          <Route path="/equipment" element={<EquipmentPage />} />
          <Route path="/skills" element={<SkillsPage />} />
          <Route path="/rankings" element={<RankingsPage />} />
          <Route path="/help" element={<HelpPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Layout>
      <LoginNoticeDialog playerId={player.id} />
    </>
  )
}

export default App
