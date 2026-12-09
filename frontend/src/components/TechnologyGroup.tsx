import { ChevronDown, FileSearch } from 'lucide-react'

import type { DetectedTechnology } from '../types/project'
import { ConfidenceBadge } from './ConfidenceBadge'

interface TechnologyGroupProps {
  title: string
  hint: string
  technologies: DetectedTechnology[]
  emptyHint: string
}

export function TechnologyGroup({
  title,
  hint,
  technologies,
  emptyHint,
}: TechnologyGroupProps) {
  return (
    <section className="panel overflow-hidden">
      <header className="flex items-start justify-between gap-3 border-b border-white/[0.06] px-5 py-4">
        <div>
          <h2 className="text-sm font-semibold text-mist-100">{title}</h2>
          <p className="mt-0.5 text-[11px] text-mist-500">{hint}</p>
        </div>
        <span className="font-mono text-[11px] tabular-nums text-mist-500">
          {technologies.length} 项
        </span>
      </header>

      {technologies.length === 0 ? (
        <p className="px-5 py-6 text-xs leading-relaxed text-mist-500">{emptyHint}</p>
      ) : (
        <ul className="divide-y divide-white/[0.05]">
          {technologies.map((technology) => (
            <li key={technology.key} className="px-5 py-4">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <h3 className="text-sm font-medium text-mist-100">{technology.name}</h3>
                  <p className="mt-1 text-xs leading-relaxed text-mist-300">
                    {technology.confidence_reason}
                  </p>
                </div>
                <ConfidenceBadge confidence={technology.confidence} />
              </div>

              {technology.evidence.length > 0 ? (
                <details className="group mt-2">
                  <summary className="flex w-fit cursor-pointer list-none items-center gap-1 rounded text-[11px] font-medium text-signal-300 transition hover:text-signal-200 [&::-webkit-details-marker]:hidden">
                    <FileSearch size={12} aria-hidden="true" />
                    证据（{technology.evidence.length}）
                    <ChevronDown
                      size={12}
                      className="transition group-open:rotate-180"
                      aria-hidden="true"
                    />
                  </summary>
                  <ul className="mt-2 space-y-1.5">
                    {technology.evidence.map((evidence) => (
                      <li
                        key={`${evidence.rule_id}-${evidence.path}`}
                        className="rounded-md border border-white/[0.06] bg-ink-900/50 px-3 py-2"
                      >
                        <div className="flex flex-wrap items-center gap-2 font-mono text-[10px]">
                          <span className="text-signal-300">{evidence.rule_id}</span>
                          <span className="truncate text-mist-500">{evidence.path}</span>
                        </div>
                        <p className="mt-1 text-[11px] leading-relaxed text-mist-300">
                          {evidence.detail}
                        </p>
                      </li>
                    ))}
                  </ul>
                </details>
              ) : null}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
