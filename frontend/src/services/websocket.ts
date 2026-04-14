/** WebSocket service for real-time game updates and action requests.
 *
 * Provides request/response over WS via wsRequest(), exponential-backoff
 * reconnect, heartbeat, and auto-sync on (re)connect.
 */

import { usePlayerStore } from '../stores/playerStore'
import type { ArtReadyData, EquipmentArtReadyData, Player, TickResultData, WsMessage } from '../types'

export const EQUIPMENT_ART_READY_EVENT = 'birdollect:equipment-art-ready'

let ws: WebSocket | null = null
let activePlayerId: number | null = null
let reconnectTimer: ReturnType<typeof setTimeout> | null = null
let heartbeatTimer: ReturnType<typeof setInterval> | null = null
let reconnectDelay = 1000
const MAX_RECONNECT_DELAY = 30000
let storedPlayerId: number | null = null

// Connection-readiness promise (resolves when WS opens)
let _openPromise: Promise<void> | null = null
let _openResolve: (() => void) | null = null
let _openReject: ((err: Error) => void) | null = null

// ── Request / response tracking ──────────────────────────

interface PendingRequest {
  resolve: (data: unknown) => void
  reject: (error: Error) => void
  timer: ReturnType<typeof setTimeout>
}

const pendingRequests = new Map<string, PendingRequest>()

/**
 * Send an action over WebSocket and await the response.
 * Player state is automatically updated when the server includes it.
 * If the WS is still connecting, waits for it to open first.
 */
export async function wsRequest<T = Record<string, unknown>>(
  action: string,
  data?: Record<string, unknown>,
): Promise<T> {
  // Wait for WS to finish connecting
  if (_openPromise) {
    await _openPromise
  }

  if (!ws || ws.readyState !== WebSocket.OPEN) {
    throw new Error('未连接到服务器')
  }

  return new Promise<T>((resolve, reject) => {
    const reqId = crypto.randomUUID()
    const timer = setTimeout(() => {
      pendingRequests.delete(reqId)
      reject(new Error('请求超时'))
    }, 30000)

    pendingRequests.set(reqId, {
      resolve: resolve as (data: unknown) => void,
      reject,
      timer,
    })

    ws!.send(JSON.stringify({ action, data: data ?? {}, req_id: reqId }))
  })
}

// ── Connection management ────────────────────────────────

export function connectWebSocket(playerId: number): void {
  storedPlayerId = playerId
  if (reconnectTimer) {
    clearTimeout(reconnectTimer)
    reconnectTimer = null
  }

  const hasReusableConnection = (
    ws
    && activePlayerId === playerId
    && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)
  )
  if (hasReusableConnection) return

  // Clean up any existing socket
  if (ws) {
    _closeActiveSocket('连接已重置')
  }

  // Create open-readiness promise
  _openPromise = new Promise<void>((resolve, reject) => {
    _openResolve = resolve
    _openReject = reject
  })

  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  const url = `${protocol}//${window.location.host}/ws/${playerId}`
  const socket = new WebSocket(url)
  ws = socket
  activePlayerId = playerId

  socket.onopen = () => {
    if (!_isActiveSocket(socket)) {
      socket.close()
      return
    }

    reconnectDelay = 1000 // reset backoff
    _openResolve?.()
    _openResolve = null
    _openReject = null
    _openPromise = null
    usePlayerStore.getState().setConnected(true)
    startHeartbeat(socket)

    // Auto-sync to get fresh player state
    void wsRequest<Player>('sync').catch((error) => {
      if (!_isActiveSocket(socket)) {
        return
      }

      if (_isSessionInvalidError(error)) {
        localStorage.removeItem('birdollect_session')
        usePlayerStore.getState().setPlayer(null)
        disconnectWebSocket()
      }
    })
  }

  socket.onmessage = (event: MessageEvent) => {
    if (!_isActiveSocket(socket)) {
      return
    }

    try {
      const msg = JSON.parse(event.data as string) as WsMessage
      handleMessage(msg)
    } catch {
      // Ignore malformed messages.
    }
  }

  socket.onclose = () => {
    if (!_isActiveSocket(socket)) {
      return
    }

    ws = null
    activePlayerId = null
    usePlayerStore.getState().setConnected(false)
    stopHeartbeat()

    // Reject open promise if connection never succeeded
    if (_openReject) {
      _openReject(new Error('连接失败'))
    }
    _openResolve = null
    _openReject = null
    _openPromise = null

    _rejectAllPending('连接已断开')

    // Exponential-backoff reconnect
    if (storedPlayerId !== null) {
      reconnectTimer = setTimeout(() => {
        if (storedPlayerId !== null) connectWebSocket(storedPlayerId)
      }, reconnectDelay)
      reconnectDelay = Math.min(reconnectDelay * 2, MAX_RECONNECT_DELAY)
    }
  }

  socket.onerror = (error) => {
    void error
  }
}

export function disconnectWebSocket(): void {
  storedPlayerId = null
  if (reconnectTimer) {
    clearTimeout(reconnectTimer)
    reconnectTimer = null
  }
  _closeActiveSocket('连接已关闭')
}

// ── Internal helpers ─────────────────────────────────────

function _isActiveSocket(socket: WebSocket): boolean {
  return ws === socket
}

function _closeActiveSocket(reason: string): void {
  usePlayerStore.getState().setConnected(false)
  stopHeartbeat()
  _rejectAllPending(reason)
  if (_openReject) {
    _openReject(new Error(reason))
  }
  _openResolve = null
  _openReject = null
  _openPromise = null
  if (ws) {
    ws.onopen = null
    ws.onmessage = null
    ws.onclose = null
    ws.onerror = null
    ws.close()
    ws = null
  }
  activePlayerId = null
}

function _isSessionInvalidError(error: unknown): boolean {
  if (!(error instanceof Error)) {
    return false
  }

  return error.message === 'Player not found'
}

function _rejectAllPending(reason: string): void {
  for (const [, pending] of pendingRequests) {
    clearTimeout(pending.timer)
    pending.reject(new Error(reason))
  }
  pendingRequests.clear()
}

function startHeartbeat(socket: WebSocket): void {
  stopHeartbeat()
  heartbeatTimer = setInterval(() => {
    if (!_isActiveSocket(socket)) {
      stopHeartbeat()
      return
    }

    if (socket.readyState === WebSocket.OPEN) {
      socket.send('ping')
    }
  }, 30000)
}

function stopHeartbeat(): void {
  if (heartbeatTimer) {
    clearInterval(heartbeatTimer)
    heartbeatTimer = null
  }
}

function handleMessage(msg: WsMessage): void {
  const store = usePlayerStore.getState()

  switch (msg.type) {
    case 'action_result': {
      // Auto-update player if server included fresh state
      if (msg.player) {
        store.setPlayer(msg.player)
      }
      // Resolve pending request
      if (msg.req_id) {
        const pending = pendingRequests.get(msg.req_id)
        if (pending) {
          clearTimeout(pending.timer)
          pendingRequests.delete(msg.req_id)
          pending.resolve(msg.data ?? {})
        }
      }
      break
    }

    case 'action_error': {
      if (msg.req_id) {
        const pending = pendingRequests.get(msg.req_id)
        if (pending) {
          clearTimeout(pending.timer)
          pendingRequests.delete(msg.req_id)
          pending.reject(new Error(msg.error ?? '操作失败'))
        }
      }
      break
    }

    case 'tick_result': {
      const data = msg.data as TickResultData
      store.addTickResult(data)
      store.updatePlayer({
        likes: (store.player?.likes ?? 0) + data.total_likes,
        battery_current: data.battery,
        food_current: data.food,
        storage_card_used: data.storage_card_used,
        backpack_capacity_remaining: data.backpack_capacity_remaining,
        backpack_capacity_total: data.backpack_capacity_total,
        last_tick_at: data.occurred_at,
        next_tick_at: data.next_tick_at,
      })
      break
    }

    case 'travel_arrived': {
      const data = (msg.data ?? {}) as { next_tick_at?: string }
      store.updatePlayer({
        current_state: 'shooting',
        ...(data.next_tick_at ? { next_tick_at: data.next_tick_at } : {}),
      })
      store.addToast('已到达目的地，开始拍摄！', 'success')
      break
    }

    case 'returned_home': {
      const data = (msg.data ?? {}) as {
        battery?: number
        food?: number
        storage_card_used?: number
        backpack_capacity_remaining?: number
        backpack_capacity_total?: number
        next_tick_at?: string
      }
      store.updatePlayer({
        current_state: 'home',
        current_location_id: null,
        battery_current: data.battery ?? store.player?.battery_max ?? 60,
        food_current: data.food ?? store.player?.food_current ?? 60,
        storage_card_used: data.storage_card_used ?? 0,
        backpack_capacity_remaining: data.backpack_capacity_remaining ?? store.player?.backpack_capacity_remaining ?? 0,
        backpack_capacity_total: data.backpack_capacity_total ?? store.player?.backpack_capacity_total ?? 0,
        next_tick_at: data.next_tick_at ?? store.player?.next_tick_at ?? '',
      })
      store.addToast('已返回家中', 'info')
      break
    }

    case 'pong':
      break

    case 'art_ready': {
      const artData = msg.data as ArtReadyData
      store.updateCardArt(artData.asset_key, artData.image_url)
      break
    }

    case 'equipment_art_ready': {
      const artData = msg.data as EquipmentArtReadyData
      store.updateEquipmentArt(artData.equipment_id, artData.image_url)
      break
    }

    default:
      break
  }
}
