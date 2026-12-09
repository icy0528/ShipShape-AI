import { FlaskConical, Info } from 'lucide-react'

import type { AnalyzerRun } from '../types/scan'
import { AnalyzerStatusBadge } from './ScanStatusBadge'

const TOOL_LABELS: Record<string, string> = {
  bandit: 'Bandit',
  ruff: 'Ruff',
}

interface AnalyzerRunsPanelProps {
  runs: AnalyzerRun[]
}

export function AnalyzerRunsPanel({ runs }: AnalyzerRunsPanelProps) {
  return (
    <section className="panel overflow-hidden">
      <header className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.06] px-5 py-4">
        <div className="flex items-center gap-2">
          <FlaskConical size={15} className="text-signal-300" aria-hidden="true" />
          <h2 className="text-sm font-semibold text-mist-100">分析器覆盖</h2>
        </div>
        <span className="font-mono text-[10px] uppercase tracking-[0.16em] text-mist-500">
          Deterministic tools
        </span>
      </header>

      {runs.length === 0 ? (
        <p className="px-5 py-6 text-xs leading-relaxed text-mist-500">
          尚未记录分析器运行。扫描排队或准备阶段可能还没有结果。
        </p>
      ) : (
        <ul className="divide-y divide-white/[0.05]">
          {runs.map((run) => (
            <li key={run.tool_name} className="px-5 py-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  <span className="text-sm font-medium text-mist-100">
                    {TOOL_LABELS[run.tool_name] ?? run.tool_name}
                  </span>
                  <AnalyzerStatusBadge status={run.status} />
                </div>
                <div className="flex items-center gap-4 font-mono text-[11px] text-mist-500">
                  <span>{run.finding_count} 条发现</span>
                  <span>
                    {run.duration_ms !== null ? `${run.duration_ms} ms` : '—'}
                  </span>
                </div>
              </div>

              {run.error_summary ? (
                <p className="mt-2 rounded-md border border-amber-400/15 bg-amber-400/[0.04] px-3 py-2 text-[11px] leading-relaxed text-amber-200">
                  {run.error_summary}
                </p>
              ) : null}

              {run.limitations.length > 0 ? (
                <details className="mt-2">
                  <summary className="flex w-fit cursor-pointer list-none items-center gap-1 text-[11px] text-mist-500 transition hover:text-mist-300 [&::-webkit-details-marker]:hidden">
                    <Info size={12} aria-hidden="true" />
                    工具限制（{run.limitations.length}）
                  </summary>
                  <ul className="mt-2 space-y-1">
                    {run.limitations.map((limitation) => (
                      <li
                        key={limitation}
                        className="flex gap-2 text-[11px] leading-relaxed text-mist-500"
                      >
                        <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-mist-500/60" />
                        {limitation}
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
