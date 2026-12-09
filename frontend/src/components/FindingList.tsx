import { AlertTriangle, ChevronRight, Loader2, SearchX } from 'lucide-react'

import type { Finding } from '../types/scan'
import { SeverityBadge } from './SeverityBadge'

const CATEGORY_LABELS: Record<string, string> = {
  security: '安全',
  reliability: '可靠性',
  maintainability: '可维护性',
  dependency: '依赖',
  deployment: '部署',
  architecture: '架构',
}

interface FindingListProps {
  findings: Finding[]
  selectedId: string | null
  onSelect: (finding: Finding) => void
  total: number
  loading: boolean
  error: string | null
}

export function FindingList({
  findings,
  selectedId,
  onSelect,
  total,
  loading,
  error,
}: FindingListProps) {
  if (loading) {
    return (
      <div className="space-y-2">
        {Array.from({ length: 4 }).map((_, index) => (
          <div key={index} className="h-16 animate-pulse rounded-lg bg-white/[0.035]" />
        ))}
      </div>
    )
  }

  if (error) {
    return (
      <div className="flex items-start gap-2 rounded-lg border border-rose-400/20 bg-rose-500/[0.04] px-3 py-3 text-[11px] leading-relaxed text-rose-200">
        <AlertTriangle size={13} className="mt-0.5 shrink-0" aria-hidden="true" />
        {error}
      </div>
    )
  }

  if (findings.length === 0) {
    return (
      <div className="flex flex-col items-center rounded-lg border border-dashed border-white/10 px-4 py-10 text-center">
        <SearchX size={20} className="text-mist-500" aria-hidden="true" />
        <p className="mt-2 text-xs text-mist-400">当前筛选下没有 Finding</p>
        <p className="mt-1 text-[10px] text-mist-500">
          0 条结果不代表项目安全，仍需检查扫描覆盖范围。
        </p>
      </div>
    )
  }

  return (
    <div className="min-w-0">
      <div className="mb-2 flex items-center justify-between font-mono text-[10px] text-mist-500">
        <span>FINDINGS</span>
        <span>{total} 条</span>
      </div>
      <div className="max-h-[520px] space-y-1.5 overflow-y-auto pr-1">
        {findings.map((finding) => {
          const selected = finding.id === selectedId
          return (
            <button
              key={finding.id}
              type="button"
              onClick={() => onSelect(finding)}
              className={[
                'flex w-full items-start gap-2.5 rounded-lg border px-3 py-2.5 text-left transition',
                selected
                  ? 'border-signal-400/40 bg-signal-400/[0.07]'
                  : 'border-white/[0.06] bg-ink-900/30 hover:border-white/15 hover:bg-white/[0.025]',
              ].join(' ')}
            >
              <SeverityBadge severity={finding.severity} />
              <span className="min-w-0 flex-1">
                <span className="line-clamp-2 text-[11px] font-medium leading-snug text-mist-100">
                  {finding.title}
                </span>
                <span className="mt-1 flex flex-wrap items-center gap-1.5 font-mono text-[9px] text-mist-500">
                  <span>{CATEGORY_LABELS[finding.category] ?? finding.category}</span>
                  <span>·</span>
                  <span>{finding.file_path || 'project'}{finding.line_start ? `:${finding.line_start}` : ''}</span>
                  {finding.evidence_kind === 'inferred' ? (
                    <span className="rounded border border-amber-400/20 px-1 py-px text-amber-300">
                      AI 推断
                    </span>
                  ) : null}
                </span>
              </span>
              <ChevronRight
                size={13}
                className={selected ? 'mt-1 shrink-0 text-signal-300' : 'mt-1 shrink-0 text-mist-500'}
                aria-hidden="true"
              />
            </button>
          )
        })}
      </div>
    </div>
  )
}

export { CATEGORY_LABELS }
