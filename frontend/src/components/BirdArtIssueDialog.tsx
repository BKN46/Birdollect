import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import { WarningCircle, X } from '@phosphor-icons/react'

import { api } from '../services/api'
import { usePlayerStore } from '../stores/playerStore'
import './BirdArtIssueDialog.css'

export interface BirdArtIssueTarget {
  birdId: string
  birdNameCn: string
  behaviorId: string
  behaviorNameCn: string
  templateNumber: number
  displayName: string
  imageUrl: string
}

interface BirdArtIssueDialogProps {
  targets: BirdArtIssueTarget[]
  onClose: () => void
}

const ISSUE_OPTIONS = [
  { id: 'bird_traits', label: '错误鸟类特征' },
  { id: 'behavior', label: '错误行为' },
  { id: 'anomaly', label: '明显异常' },
  { id: 'quality', label: '图片质量' },
  { id: 'other', label: '其他' },
] as const

function buildTargetKey(target: BirdArtIssueTarget): string {
  return `${target.birdId}-${target.behaviorId}-${target.templateNumber}`
}

export default function BirdArtIssueDialog({ targets, onClose }: BirdArtIssueDialogProps) {
  const addToast = usePlayerStore((state) => state.addToast)
  const [selectedTargetKey, setSelectedTargetKey] = useState(() => (targets[0] ? buildTargetKey(targets[0]) : ''))
  const [issueType, setIssueType] = useState<(typeof ISSUE_OPTIONS)[number]['id']>('bird_traits')
  const [description, setDescription] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)

  useEffect(() => {
    setSelectedTargetKey(targets[0] ? buildTargetKey(targets[0]) : '')
  }, [targets])

  const selectedTarget = targets.find((target) => buildTargetKey(target) === selectedTargetKey) ?? targets[0]
  const portalElement = typeof document !== 'undefined' ? document.body : null
  if (!selectedTarget) {
    return null
  }
  if (portalElement === null) {
    return null
  }

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!selectedTarget) {
      return
    }

    try {
      setIsSubmitting(true)
      const result = await api.reportBirdArtIssue(
        selectedTarget.birdId,
        selectedTarget.behaviorId,
        selectedTarget.templateNumber,
        issueType,
        description.trim(),
      )
      addToast(result.message, 'success')
      addToast('提交成功后会继续在后台分析和重绘，原图不会立刻刷新，请耐心等待。', 'info')
      onClose()
    } catch (error) {
      addToast(error instanceof Error ? error.message : '图片问题提交失败', 'error')
    } finally {
      setIsSubmitting(false)
    }
  }

  return createPortal(
    <div className="bird-art-issue-dialog-backdrop" onClick={onClose}>
      <div className="card bird-art-issue-dialog" onClick={(event) => event.stopPropagation()}>
        <div className="bird-art-issue-dialog-header">
          <div>
            <h3 className="bird-art-issue-dialog-title">
              <WarningCircle weight="bold" size={18} /> 报告图片存在错误
            </h3>
            <p className="bird-art-issue-dialog-subtitle">提交后会将当前图片和描述交给大模型分析，并更新该鸟类后续生成提示。</p>
          </div>
          <button type="button" className="bird-art-issue-dialog-close" onClick={onClose}>
            <X weight="bold" size={18} />
          </button>
        </div>

        <form className="bird-art-issue-dialog-form" onSubmit={handleSubmit}>
          {targets.length > 1 && (
            <label className="bird-art-issue-field">
              <span>目标图片</span>
              <select
                value={selectedTargetKey}
                onChange={(event) => setSelectedTargetKey(event.target.value)}
                disabled={isSubmitting}
              >
                {targets.map((target) => (
                  <option key={buildTargetKey(target)} value={buildTargetKey(target)}>
                    {target.displayName}
                  </option>
                ))}
              </select>
            </label>
          )}

          <div className="bird-art-issue-preview">
            <div className="bird-art-issue-preview-image">
              <img src={selectedTarget.imageUrl} alt={selectedTarget.displayName} />
            </div>
            <div className="bird-art-issue-preview-meta">
              <strong>{selectedTarget.displayName}</strong>
              <span>{selectedTarget.birdNameCn} · {selectedTarget.behaviorNameCn}</span>
              <span>模板 {selectedTarget.templateNumber}</span>
            </div>
          </div>

          <label className="bird-art-issue-field">
            <span>问题类型</span>
            <select
              value={issueType}
              onChange={(event) => setIssueType(event.target.value as (typeof ISSUE_OPTIONS)[number]['id'])}
              disabled={isSubmitting}
            >
              {ISSUE_OPTIONS.map((option) => (
                <option key={option.id} value={option.id}>{option.label}</option>
              ))}
            </select>
          </label>

          <label className="bird-art-issue-field">
            <span>问题描述</span>
            <textarea
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              placeholder="例如：尾巴颜色不对、嘴型偏粗、停栖动作不自然。"
              rows={4}
              disabled={isSubmitting}
            />
          </label>

          <p className="bird-art-issue-note">
            提交成功后系统会继续在后台分析并重新生成图片，期间原图可能暂时不变，请等待片刻后再查看。
          </p>

          <div className="bird-art-issue-dialog-actions">
            <button type="button" className="btn btn-secondary" onClick={onClose} disabled={isSubmitting}>
              取消
            </button>
            <button type="submit" className="btn" disabled={isSubmitting}>
              {isSubmitting ? '提交中...' : '提交报告'}
            </button>
          </div>
        </form>
      </div>
    </div>,
    portalElement,
  )
}