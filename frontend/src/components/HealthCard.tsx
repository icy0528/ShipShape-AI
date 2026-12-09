import type { LucideIcon } from 'lucide-react'
import { twMerge } from 'tailwind-merge'

import { StatusBadge, type BadgeStatus } from './StatusBadge'

interface HealthCardProps {
  title: string
  description: string
  icon: LucideIcon
  status: BadgeStatus
  statusLabel?: string
  value: string
  detail: string
  latencyMs?: number | null
  loading?: boolean
  error?: string | null
}

export function HealthCard({
  title,
  description,
  icon: Icon,
  status,
  statusLabel,
  value,
  detail,
  latencyMs,
  loading = false,
  error,
}: HealthCardProps) {
  return (
    <article
      className={twMerge(
        'panel-interactive group relative overflow-hidden p-5',
        error && 'border-rose-400/30',
      )}
    >
      <div className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-signal-400/40 to-transparent opacity-0 transition-opacity group-hover:opacity-100" />

      <header className="flex items-start justify-between gap-3">
        <div className="flex items-center gap-3">
          <span className="flex h-9 w-9 items-center justify-center rounded-lg border border-white/10 bg-white/[0.04] text-signal-300">
            <Icon size={17} strokeWidth={1.8} aria-hidden="true" />
          </span>
          <div>
            <h3 className="text-sm font-semibold text-mist-100">{title}</h3>
            <p className="text-xs text-mist-500">{description}</p>
          </div>
        </div>
        {loading ? (
          <span className="h-5 w-16 animate-pulse rounded-full bg-white/[0.06]" />
        ) : (
          <StatusBadge status={status} label={statusLabel} pulse={status === 'ok'} />
        )}
      </header>

      <div className="mt-5">
        {loading ? (
          <div className="space-y-2.5">
            <div className="h-7 w-32 animate-pulse rounded bg-white/[0.06]" />
            <div className="h-3.5 w-full animate-pulse rounded bg-white/[0.04]" />
          </div>
        ) : (
          <>
            <p className="text-2xl font-semibold tracking-tight text-mist-100">{value}</p>
            <p className="mt-1.5 text-sm leading-relaxed text-mist-300">{detail}</p>
          </>
        )}
      </div>

      <footer className="mt-4 flex items-center justify-between border-t border-white/[0.06] pt-3">
        <span className="eyebrow">{error ? '探测失败' : '最近一次探测'}</span>
        <span className="font-mono text-[11px] tabular-nums text-mist-500">
          {error ? '—' : latencyMs != null ? `${latencyMs.toFixed(1)} ms` : '即时'}
        </span>
      </footer>

      {error ? (
        <p className="mt-3 rounded-md border border-rose-400/20 bg-rose-500/[0.07] px-2.5 py-2 text-xs leading-relaxed text-rose-200">
          {error}
        </p>
      ) : null}
    </article>
  )
}
