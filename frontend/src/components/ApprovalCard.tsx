import { useState } from 'react'
import { Check, Clock3, FileCode2, ShieldAlert, X } from 'lucide-react'
import { Link } from 'react-router-dom'

import type { Approval, ApprovalDecision } from '../types/scan'
import { formatDate } from '../utils/format'

const STATUS_STYLES: Record<Approval['status'], string> = {
  pending: 'border-amber-400/30 bg-amber-400/10 text-amber-300',
  approved: 'border-emerald-400/25 bg-emerald-400/10 text-emerald-300',
  rejected: 'border-rose-400/30 bg-rose-400/10 text-rose-300',
  expired: 'border-white/10 bg-white/[0.03] text-mist-300',
}

const STATUS_LABELS: Record<Approval['status'], string> = {
  pending: '待审批',
  approved: '已批准',
  rejected: '已拒绝',
  expired: '已过期',
}

interface ApprovalCardProps {
  approval: Approval
  busy?: boolean
  onDecision: (approvalId: string, decision: ApprovalDecision) => void
  showScanLink?: boolean
}

export function ApprovalCard({
  approval,
  busy = false,
  onDecision,
  showScanLink = false,
}: ApprovalCardProps) {
  const [confirming, setConfirming] = useState<ApprovalDecision | null>(null)
  const snapshot = approval.action_snapshot as {
    target_files?: string[]
    strategy?: string
    required_permission?: string
    approval_required?: boolean
    patch?: { file_path?: string; summary?: string; line_start?: number }
  }
  const pending = approval.status === 'pending'
  const manual = snapshot.approval_required === true

  return (
    <article className="panel overflow-hidden">
      <div className="space-y-3 px-5 py-4">
        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`rounded-full border px-2 py-0.5 text-[10px] ${STATUS_STYLES[approval.status]}`}
          >
            {STATUS_LABELS[approval.status]}
          </span>
          <span className="font-mono text-[10px] text-mist-500">
            {manual ? '人工确认' : 'L2'} · plan v{approval.plan_version}
          </span>
          <span className="ml-auto inline-flex items-center gap-1 font-mono text-[10px] text-mist-500">
            <Clock3 size={11} aria-hidden="true" />
            {formatDate(approval.expires_at)} 过期
          </span>
        </div>

        <div>
          <h3 className="text-sm font-semibold text-mist-100">{approval.action_title}</h3>
          <p className="mt-1 font-mono text-[10px] text-mist-500">
            approval {approval.id.slice(0, 8)} · action {approval.action_hash.slice(0, 12)}
          </p>
        </div>

        {snapshot.target_files?.length ? (
          <p className="inline-flex items-center gap-1.5 font-mono text-[11px] text-mist-400">
            <FileCode2 size={12} aria-hidden="true" />
            {snapshot.target_files.join(', ')}
          </p>
        ) : null}

        {snapshot.patch ? (
          <div className="rounded-md border border-signal-400/20 bg-signal-400/[0.04] px-3 py-2 text-[11px] leading-relaxed text-mist-300">
            <p className="font-mono text-[10px] text-signal-200">
              {snapshot.patch.file_path}:{snapshot.patch.line_start}
            </p>
            <p className="mt-1">{snapshot.patch.summary || '结构化补丁'}</p>
          </div>
        ) : null}

        {snapshot.strategy ? (
          <p className="text-[11px] leading-relaxed text-mist-500">{snapshot.strategy}</p>
        ) : null}

        {manual ? (
          <p className="rounded-md border border-amber-400/20 bg-amber-400/[0.04] px-3 py-2 text-[11px] leading-relaxed text-amber-200/80">
            该审批只确认人工修复方案，不会修改任何文件。请按计划人工实施后重新扫描验证。
          </p>
        ) : null}

        <div className="flex flex-wrap items-center gap-2 border-t border-white/[0.06] pt-3">
          {pending ? (
            confirming ? (
              <>
                <span className="text-[11px] text-amber-200">
                  确认{confirming === 'approved' ? '批准' : '拒绝'}此操作？
                </span>
                <button
                  type="button"
                  className="btn-primary px-3 py-1.5 text-xs"
                  disabled={busy}
                  onClick={() => {
                    onDecision(approval.id, confirming)
                    setConfirming(null)
                  }}
                >
                  确认
                </button>
                <button
                  type="button"
                  className="btn-ghost px-3 py-1.5 text-xs"
                  onClick={() => setConfirming(null)}
                >
                  取消
                </button>
              </>
            ) : (
              <>
                <button
                  type="button"
                  className="btn-primary px-3 py-1.5 text-xs"
                  disabled={busy}
                  onClick={() => setConfirming('approved')}
                >
                  <Check size={13} aria-hidden="true" />
                  {manual ? '确认方案' : '批准'}
                </button>
                <button
                  type="button"
                  className="btn-ghost px-3 py-1.5 text-xs"
                  disabled={busy}
                  onClick={() => setConfirming('rejected')}
                >
                  <X size={13} aria-hidden="true" />
                  拒绝
                </button>
              </>
            )
          ) : (
            <span className="text-[11px] text-mist-500">
              {approval.decision ? `决定：${approval.decision}` : '已处理'}
            </span>
          )}
          {showScanLink ? (
            <Link
              to={`/scans/${approval.scan_id}`}
              className="ml-auto text-[11px] text-signal-300 transition hover:text-signal-200"
            >
              查看扫描
            </Link>
          ) : null}
        </div>

        {approval.status === 'rejected' ? (
          <p className="inline-flex items-center gap-1.5 text-[11px] text-rose-300">
            <ShieldAlert size={12} aria-hidden="true" />
            {manual ? '拒绝后不会记录该修复方案。' : '拒绝后不会执行任何补丁。'}
          </p>
        ) : null}
      </div>
    </article>
  )
}
