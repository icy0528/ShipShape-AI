import { twMerge } from 'tailwind-merge'

import type { Severity } from '../types/scan'

const SEVERITY_META: Record<
  Severity,
  { label: string; className: string; dot: string }
> = {
  critical: {
    label: '严重',
    className: 'border-rose-500/40 bg-rose-500/15 text-rose-200',
    dot: 'bg-rose-500',
  },
  high: {
    label: '高危',
    className: 'border-rose-400/30 bg-rose-400/10 text-rose-300',
    dot: 'bg-rose-400',
  },
  medium: {
    label: '中危',
    className: 'border-amber-400/30 bg-amber-400/10 text-amber-300',
    dot: 'bg-amber-400',
  },
  low: {
    label: '低危',
    className: 'border-sky-400/25 bg-sky-400/10 text-sky-300',
    dot: 'bg-sky-400',
  },
  info: {
    label: '提示',
    className: 'border-white/10 bg-white/[0.03] text-mist-300',
    dot: 'bg-mist-500',
  },
}

interface SeverityBadgeProps {
  severity: Severity
  count?: number
  className?: string
}

export function SeverityBadge({ severity, count, className }: SeverityBadgeProps) {
  const meta = SEVERITY_META[severity]
  return (
    <span
      className={twMerge(
        'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold',
        meta.className,
        className,
      )}
      title={severity}
    >
      <span className={twMerge('h-1.5 w-1.5 rounded-full', meta.dot)} aria-hidden="true" />
      {meta.label}
      {count !== undefined ? (
        <span className="font-mono tabular-nums opacity-80">{count}</span>
      ) : null}
    </span>
  )
}

export { SEVERITY_META }
