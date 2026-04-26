import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'

import './LoginNoticeDialog.css'

const NOTICE_MANIFEST_URL = '/tmp/notices.json'
const DISMISSED_NOTICE_STORAGE_KEY = 'birdollect_dismissed_notice_ids'

interface LoginNoticeDialogProps {
  playerId: number
}

interface LoginNotice {
  id: string
  title: string
  body: string[]
  imageUrl: string | null
}

interface NoticeRecord {
  id?: unknown
  title?: unknown
  body?: unknown
  content?: unknown
  image?: unknown
  image_url?: unknown
  active?: unknown
  notices?: unknown
}

function readDismissedNoticeIds(): Set<string> {
  if (typeof window === 'undefined') {
    return new Set<string>()
  }

  try {
    const raw = window.localStorage.getItem(DISMISSED_NOTICE_STORAGE_KEY)
    if (!raw) {
      return new Set<string>()
    }

    const parsed = JSON.parse(raw) as unknown
    if (!Array.isArray(parsed)) {
      return new Set<string>()
    }

    return new Set(
      parsed.filter((value): value is string => typeof value === 'string' && value.trim().length > 0),
    )
  } catch {
    return new Set<string>()
  }
}

function writeDismissedNoticeIds(ids: Set<string>): void {
  if (typeof window === 'undefined') {
    return
  }

  window.localStorage.setItem(DISMISSED_NOTICE_STORAGE_KEY, JSON.stringify([...ids]))
}

function normalizeBody(value: unknown): string[] {
  if (typeof value === 'string') {
    const trimmed = value.trim()
    return trimmed ? [trimmed] : []
  }

  if (!Array.isArray(value)) {
    return []
  }

  return value
    .filter((item): item is string => typeof item === 'string')
    .map((item) => item.trim())
    .filter((item) => item.length > 0)
}

function normalizeImageUrl(value: unknown): string | null {
  if (typeof value !== 'string') {
    return null
  }

  const trimmed = value.trim()
  if (!trimmed) {
    return null
  }

  if (/^(?:[a-z]+:)?\/\//i.test(trimmed) || trimmed.startsWith('/')) {
    return trimmed
  }

  return `/tmp/${trimmed.replace(/^\.\//, '')}`
}

function toNoticeRecord(value: unknown): NoticeRecord | null {
  if (typeof value !== 'object' || value === null) {
    return null
  }

  return value as NoticeRecord
}

function parseNotice(value: unknown): LoginNotice | null {
  const record = toNoticeRecord(value)
  if (!record || record.active === false) {
    return null
  }

  const id = typeof record.id === 'string' ? record.id.trim() : ''
  const title = typeof record.title === 'string' ? record.title.trim() : ''
  const body = normalizeBody(record.body ?? record.content)

  if (!id || !title || body.length === 0) {
    return null
  }

  return {
    id,
    title,
    body,
    imageUrl: normalizeImageUrl(record.image ?? record.image_url),
  }
}

function parseNoticeManifest(value: unknown): LoginNotice[] {
  if (Array.isArray(value)) {
    return value.map(parseNotice).filter((notice): notice is LoginNotice => notice !== null)
  }

  const record = toNoticeRecord(value)
  const rawNotices = record?.notices
  if (!Array.isArray(rawNotices)) {
    return []
  }

  return rawNotices.map(parseNotice).filter((notice): notice is LoginNotice => notice !== null)
}

export default function LoginNoticeDialog({ playerId }: LoginNoticeDialogProps) {
  const [pendingNotices, setPendingNotices] = useState<LoginNotice[]>([])

  useEffect(() => {
    let cancelled = false

    const loadNotices = async () => {
      const dismissedIds = readDismissedNoticeIds()

      try {
        const response = await fetch(NOTICE_MANIFEST_URL, { cache: 'no-store' })
        if (!response.ok) {
          if (!cancelled) {
            setPendingNotices([])
          }
          return
        }

        const manifest = await response.json() as unknown
        const visibleNotices = parseNoticeManifest(manifest).filter(
          (notice) => !dismissedIds.has(notice.id),
        )

        if (!cancelled) {
          setPendingNotices(visibleNotices)
        }
      } catch {
        if (!cancelled) {
          setPendingNotices([])
        }
      }
    }

    void loadNotices()

    return () => {
      cancelled = true
    }
  }, [playerId])

  const currentNotice = pendingNotices[0] ?? null
  const portalElement = typeof document !== 'undefined' ? document.body : null

  const closeCurrentNotice = () => {
    setPendingNotices((current) => current.slice(1))
  }

  const dismissCurrentNotice = () => {
    if (!currentNotice) {
      return
    }

    const dismissedIds = readDismissedNoticeIds()
    dismissedIds.add(currentNotice.id)
    writeDismissedNoticeIds(dismissedIds)
    closeCurrentNotice()
  }

  if (!currentNotice || portalElement === null) {
    return null
  }

  return createPortal(
    <div className="login-notice-backdrop">
      <section
        className="card login-notice-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby={`login-notice-title-${currentNotice.id}`}
      >
        <div className="login-notice-header">
          <span className="login-notice-eyebrow">登录通知</span>
          <h2 className="login-notice-title" id={`login-notice-title-${currentNotice.id}`}>
            {currentNotice.title}
          </h2>
        </div>

        <div className="login-notice-body">
          {currentNotice.body.map((paragraph, index) => (
            <p key={`${currentNotice.id}-${index}`}>{paragraph}</p>
          ))}
        </div>

        {currentNotice.imageUrl && (
          <div className="login-notice-image-shell">
            <img
              className="login-notice-image"
              src={currentNotice.imageUrl}
              alt={`${currentNotice.title} 配图`}
              loading="eager"
            />
          </div>
        )}

        <div className="login-notice-actions">
          <button
            type="button"
            className="btn btn-secondary login-notice-action login-notice-action-muted"
            onClick={dismissCurrentNotice}
          >
            不再提示
          </button>
          <button
            type="button"
            className="btn btn-primary login-notice-action"
            onClick={closeCurrentNotice}
          >
            好的
          </button>
        </div>
      </section>
    </div>,
    portalElement,
  )
}