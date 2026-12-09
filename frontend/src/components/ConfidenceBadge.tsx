import { twMerge } from 'tailwind-merge'

import type { Confidence } from '../types/project'

const STYLES: Record<Confidence, { label: string; className: string }> = {
  high: {
    label: '高置信度',
    className: 'border-emerald-400/25 bg-emerald-400/10 text-emerald-300',
  },
  medium: {
    label: '中置信度',
    className: 'border-amber-400/25 bg-amber-400/10 text-amber-300',
  },
  low: {
    label: '低置信度',
    className: 'border-white/10 bg-white/[0.03] text-mist-300',
  },
}

interface ConfidenceBadgeProps {
  confidence: Confidence
  className?: string
}

export function ConfidenceBadge({ confidence, className }: ConfidenceBadgeProps) {
  const style = STYLES[confidence]
  return (
    <span
      className={twMerge(
        'inline-flex shrink-0 items-center rounded border px-1.5 py-0.5 font-mono text-[10px] tracking-wide',
        style.className,
        className,
      )}
    >
      {style.label}
    </span>
  )
}
