import { twMerge } from 'tailwind-merge'

import type { AnalyzerStatus, ScanStatus } from '../types/scan'

const SCAN_META: Record<ScanStatus, { label: string; className: string; dot: string }> = {
  queued: {
    label: '排队中',
    className: 'border-white/10 bg-white/[0.03] text-mist-300',
    dot: 'bg-mist-500',
  },
  running: {
    label: '扫描中',
    className: 'border-signal-400/30 bg-signal-400/10 text-signal-200',
    dot: 'bg-signal-300 animate-pulse-dot',
  },
  waiting_for_approval: {
    label: '待审批',
    className: 'border-amber-400/30 bg-amber-400/10 text-amber-300',
    dot: 'bg-amber-400',
  },
  blocked: {
    label: '已阻止',
    className: 'border-rose-400/25 bg-rose-400/[0.08] text-rose-300',
    dot: 'bg-rose-400',
  },
  completed: {
    label: '已完成',
    className: 'border-emerald-400/25 bg-emerald-400/10 text-emerald-300',
    dot: 'bg-emerald-400',
  },
  failed: {
    label: '失败',
    className: 'border-rose-400/30 bg-rose-400/10 text-rose-300',
    dot: 'bg-rose-400',
  },
}

const ANALYZER_META: Record<
  AnalyzerStatus,
  { label: string; className: string; dot: string }
> = {
  completed: {
    label: '完成',
    className: 'border-emerald-400/25 bg-emerald-400/10 text-emerald-300',
    dot: 'bg-emerald-400',
  },
  partial: {
    label: '部分完成',
    className: 'border-amber-400/25 bg-amber-400/10 text-amber-300',
    dot: 'bg-amber-400',
  },
  skipped: {
    label: '跳过',
    className: 'border-white/10 bg-white/[0.03] text-mist-300',
    dot: 'bg-mist-500',
  },
  failed: {
    label: '失败',
    className: 'border-rose-400/30 bg-rose-400/10 text-rose-300',
    dot: 'bg-rose-400',
  },
}

interface ScanStatusBadgeProps {
  status: ScanStatus
  className?: string
}

export function ScanStatusBadge({ status, className }: ScanStatusBadgeProps) {
  const meta = SCAN_META[status]
  return (
    <span
      className={twMerge(
        'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold',
        meta.className,
        className,
      )}
    >
      <span className={twMerge('h-1.5 w-1.5 rounded-full', meta.dot)} aria-hidden="true" />
      {meta.label}
    </span>
  )
}

export function AnalyzerStatusBadge({ status }: { status: AnalyzerStatus }) {
  const meta = ANALYZER_META[status]
  return (
    <span
      className={twMerge(
        'inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 font-mono text-[10px] tracking-wide',
        meta.className,
      )}
    >
      <span className={twMerge('h-1 w-1 rounded-full', meta.dot)} aria-hidden="true" />
      {meta.label}
    </span>
  )
}
