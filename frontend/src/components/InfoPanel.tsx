import type { ReactNode } from 'react'

import { StatusBadge } from './StatusBadge'

export interface InfoItem {
  label: string
  value: ReactNode
  mono?: boolean
  hint?: string
}

interface InfoPanelProps {
  title: string
  items: InfoItem[]
  footer?: ReactNode
}

export function InfoPanel({ title, items, footer }: InfoPanelProps) {
  return (
    <section className="panel flex h-full flex-col overflow-hidden">
      <header className="flex items-center justify-between border-b border-white/[0.06] px-5 py-4">
        <h2 className="text-sm font-semibold text-mist-100">{title}</h2>
        <StatusBadge status="available" label="实时" />
      </header>

      <dl className="divide-y divide-white/[0.05]">
        {items.map((item) => (
          <div
            key={item.label}
            className="row-hover flex items-start justify-between gap-4 px-5 py-3"
          >
            <div className="min-w-0">
              <dt className="text-xs text-mist-500">{item.label}</dt>
              {item.hint ? (
                <p className="mt-0.5 text-[11px] leading-relaxed text-mist-500/80">
                  {item.hint}
                </p>
              ) : null}
            </div>
            <dd
              className={
                item.mono
                  ? 'max-w-[60%] truncate text-right font-mono text-xs text-mist-100'
                  : 'max-w-[60%] text-right text-sm font-medium text-mist-100'
              }
              title={typeof item.value === 'string' ? item.value : undefined}
            >
              {item.value}
            </dd>
          </div>
        ))}
      </dl>

      {footer ? (
        <div className="mt-auto border-t border-white/[0.06] px-5 py-3 text-[11px] leading-relaxed text-mist-500">
          {footer}
        </div>
      ) : null}
    </section>
  )
}
