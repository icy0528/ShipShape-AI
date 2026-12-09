import { Route } from 'lucide-react'

import type { RoadmapPhase } from '../types/system'
import { StatusBadge } from './StatusBadge'

interface RoadmapPanelProps {
  phases: RoadmapPhase[]
}

export function RoadmapPanel({ phases }: RoadmapPanelProps) {
  return (
    <section className="space-y-4">
      <header className="flex items-center gap-2">
        <Route size={15} className="text-signal-300" aria-hidden="true" />
        <h2 className="text-sm font-semibold text-mist-100">阶段路线</h2>
        <span className="eyebrow ml-1">Delivery roadmap</span>
      </header>

      <ol className="panel divide-y divide-white/[0.05] overflow-hidden">
        {phases.map((phase) => {
          const isCurrent = phase.status === 'completed' && phase.phase === 'Phase 1'
          return (
            <li
              key={phase.phase}
              className="row-hover flex items-center justify-between gap-4 px-5 py-3"
            >
              <div className="flex items-center gap-3">
                <span
                  className={
                    isCurrent
                      ? 'h-2 w-2 rounded-full bg-signal-300 shadow-[0_0_12px_rgba(34,211,238,0.8)]'
                      : phase.status === 'completed'
                        ? 'h-2 w-2 rounded-full bg-emerald-400/70'
                        : 'h-2 w-2 rounded-full bg-ink-500'
                  }
                  aria-hidden="true"
                />
                <span className="w-16 font-mono text-[11px] uppercase tracking-[0.12em] text-mist-500">
                  {phase.phase}
                </span>
                <span className="text-sm text-mist-100">{phase.title}</span>
              </div>
              <StatusBadge status={phase.status} />
            </li>
          )
        })}
      </ol>
    </section>
  )
}
