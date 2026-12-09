import { CircleAlert, Layers } from 'lucide-react'

import type { Capability } from '../types/system'
import { StatusBadge } from './StatusBadge'

interface CapabilityListProps {
  capabilities: Capability[]
  limitations: string[]
}

export function CapabilityList({ capabilities, limitations }: CapabilityListProps) {
  return (
    <section className="space-y-4">
      <header className="flex items-center gap-2">
        <Layers size={15} className="text-signal-300" aria-hidden="true" />
        <h2 className="text-sm font-semibold text-mist-100">能力边界</h2>
        <span className="eyebrow ml-1">Capability matrix</span>
      </header>

      <div className="grid gap-3 sm:grid-cols-2">
        {capabilities.map((capability) => (
          <article
            key={capability.key}
            className="panel-interactive flex flex-col gap-2 p-4"
          >
            <div className="flex items-start justify-between gap-3">
              <h3 className="text-sm font-semibold text-mist-100">{capability.label}</h3>
              <StatusBadge status={capability.status} />
            </div>
            <p className="text-xs leading-relaxed text-mist-300">{capability.description}</p>
            <span className="mt-auto font-mono text-[10px] uppercase tracking-[0.16em] text-mist-500">
              {capability.phase}
            </span>
          </article>
        ))}
      </div>

      <div className="rounded-xl border border-amber-400/20 bg-amber-400/[0.05] p-4">
        <div className="flex items-center gap-2 text-amber-200">
          <CircleAlert size={15} aria-hidden="true" />
          <h3 className="text-sm font-semibold">当前阶段的明确限制</h3>
        </div>
        <ul className="mt-3 space-y-2">
          {limitations.map((limitation) => (
            <li key={limitation} className="flex gap-2 text-xs leading-relaxed text-mist-300">
              <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-amber-400/70" />
              {limitation}
            </li>
          ))}
        </ul>
      </div>
    </section>
  )
}
