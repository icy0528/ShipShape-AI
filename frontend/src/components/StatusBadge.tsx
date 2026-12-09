import { twMerge } from 'tailwind-merge'

export type BadgeStatus =
  | 'ok'
  | 'degraded'
  | 'unavailable'
  | 'unknown'
  | 'available'
  | 'planned'
  | 'restricted'
  | 'completed'
  | 'in_progress'

const TONES: Record<BadgeStatus, { label: string; className: string; dot: string }> = {
  ok: {
    label: '正常',
    className: 'border-emerald-400/25 bg-emerald-400/10 text-emerald-300',
    dot: 'bg-emerald-400',
  },
  available: {
    label: '可用',
    className: 'border-emerald-400/25 bg-emerald-400/10 text-emerald-300',
    dot: 'bg-emerald-400',
  },
  completed: {
    label: '已完成',
    className: 'border-emerald-400/25 bg-emerald-400/10 text-emerald-300',
    dot: 'bg-emerald-400',
  },
  degraded: {
    label: '降级',
    className: 'border-amber-400/25 bg-amber-400/10 text-amber-300',
    dot: 'bg-amber-400',
  },
  in_progress: {
    label: '进行中',
    className: 'border-amber-400/25 bg-amber-400/10 text-amber-300',
    dot: 'bg-amber-400',
  },
  restricted: {
    label: '受限',
    className: 'border-amber-400/25 bg-amber-400/10 text-amber-300',
    dot: 'bg-amber-400',
  },
  unavailable: {
    label: '不可用',
    className: 'border-rose-400/25 bg-rose-400/10 text-rose-300',
    dot: 'bg-rose-400',
  },
  planned: {
    label: '未启用',
    className: 'border-white/10 bg-white/[0.03] text-mist-300',
    dot: 'bg-mist-500',
  },
  unknown: {
    label: '未知',
    className: 'border-white/10 bg-white/[0.03] text-mist-300',
    dot: 'bg-mist-500',
  },
}

interface StatusBadgeProps {
  status: BadgeStatus
  label?: string
  pulse?: boolean
  className?: string
}

export function StatusBadge({ status, label, pulse = false, className }: StatusBadgeProps) {
  const tone = TONES[status]
  return (
    <span
      className={twMerge(
        'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold tracking-wide',
        tone.className,
        className,
      )}
    >
      <span
        className={twMerge('h-1.5 w-1.5 rounded-full', tone.dot, pulse && 'animate-pulse-dot')}
        aria-hidden="true"
      />
      {label ?? tone.label}
    </span>
  )
}
