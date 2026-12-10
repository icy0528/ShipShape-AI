import { Bot, FileCode2, Info, ShieldQuestion, Wrench } from 'lucide-react'

import type { Finding } from '../types/scan'
import { SeverityBadge } from './SeverityBadge'

const STATUS_LABELS: Record<string, string> = {
  open: '待处理',
  fixed: '已修复',
  accepted: '已接受',
  false_positive: '误报',
  wont_fix: '不修复',
}

function readStringList(value: unknown): string[] {
  return Array.isArray(value)
    ? value.filter((item): item is string => typeof item === 'string')
    : []
}

function readLocations(value: unknown): Array<{ path: string; line: number | null }> {
  if (!Array.isArray(value)) return []
  return value.flatMap((item) => {
    if (!item || typeof item !== 'object') return []
    const record = item as Record<string, unknown>
    const path = typeof record.file_path === 'string' ? record.file_path : null
    if (!path) return []
    const line = typeof record.line_start === 'number' ? record.line_start : null
    return [{ path, line }]
  })
}

export function FindingDetail({
  finding,
  onAsk,
}: {
  finding: Finding
  onAsk: (finding: Finding) => void
}) {
  const location = `${finding.file_path || '项目级'}${
    finding.line_start ? `:${finding.line_start}` : ''
  }`
  const dependencyChain = readStringList(finding.details?.dependency_chain)
  const cyclePath = readStringList(finding.details?.cycle_path)
  const locations = readLocations(finding.details?.locations)
  const confidenceReason =
    typeof finding.details?.confidence_reason === 'string'
      ? finding.details.confidence_reason
      : null
  return (
    <article className="rounded-xl border border-white/[0.07] bg-ink-900/35">
      <header className="flex flex-wrap items-center gap-2 border-b border-white/[0.06] px-4 py-3">
        <SeverityBadge severity={finding.severity} />
        <span className="font-mono text-[10px] text-mist-500">
          {finding.category} · {finding.rule_id}
        </span>
        <span className="rounded border border-white/10 px-1.5 py-0.5 text-[9px] text-mist-400">
          {finding.evidence_kind === 'inferred' ? 'AI 推断' : '工具证据'}
        </span>
        <span className="ml-auto text-[10px] text-mist-500">
          {STATUS_LABELS[finding.status] ?? finding.status}
        </span>
      </header>

      <div className="space-y-4 px-4 py-4">
        <div>
          <h3 className="text-sm font-semibold leading-snug text-mist-100">{finding.title}</h3>
          <p className="mt-1 inline-flex items-center gap-1.5 font-mono text-[10px] text-mist-500">
            <FileCode2 size={11} aria-hidden="true" />
            {location}
          </p>
        </div>

        <p className="text-[12px] leading-relaxed text-mist-300">{finding.description}</p>

        {finding.evidence ? (
          <div>
            <p className="eyebrow">证据</p>
            <pre className="mt-1 max-h-48 overflow-auto whitespace-pre-wrap break-words rounded-md border border-white/[0.06] bg-ink-950/70 px-3 py-2 font-mono text-[10px] leading-relaxed text-mist-300">
              {finding.evidence}
            </pre>
          </div>
        ) : null}

        {dependencyChain.length > 0 ? (
          <div>
            <p className="eyebrow">依赖路径</p>
            <p className="mt-1 font-mono text-[11px] leading-relaxed text-mist-300">
              {dependencyChain.join(' → ')}
            </p>
          </div>
        ) : null}

        {cyclePath.length > 0 ? (
          <div>
            <p className="eyebrow">循环路径</p>
            <p className="mt-1 break-words font-mono text-[11px] leading-relaxed text-mist-300">
              {cyclePath.join(' → ')}
            </p>
          </div>
        ) : null}

        {locations.length > 1 ? (
          <div>
            <p className="eyebrow">涉及位置</p>
            <ul className="mt-1 space-y-1 font-mono text-[10px] text-mist-400">
              {locations.map((item) => (
                <li key={`${item.path}-${item.line ?? 0}`}>
                  {item.path}
                  {item.line ? `:${item.line}` : ''}
                </li>
              ))}
            </ul>
          </div>
        ) : null}

        {confidenceReason ? (
          <div>
            <p className="eyebrow">判定依据</p>
            <p className="mt-1 text-[10px] leading-relaxed text-mist-500">
              {confidenceReason}
            </p>
          </div>
        ) : null}

        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <p className="eyebrow inline-flex items-center gap-1">
              <Info size={10} aria-hidden="true" />
              影响
            </p>
            <p className="mt-1 text-[11px] leading-relaxed text-mist-300">{finding.impact}</p>
          </div>
          <div>
            <p className="eyebrow inline-flex items-center gap-1">
              <Wrench size={10} aria-hidden="true" />
              建议
            </p>
            <p className="mt-1 text-[11px] leading-relaxed text-mist-300">
              {finding.recommended_action}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 border-t border-white/[0.06] pt-3">
          <span className="inline-flex items-center gap-1 text-[10px] text-mist-500">
            <ShieldQuestion size={11} aria-hidden="true" />
            置信度 {finding.confidence}
          </span>
          <button
            type="button"
            className="btn-ghost ml-auto px-2.5 py-1.5 text-[10px]"
            onClick={() => onAsk(finding)}
          >
            <Bot size={12} aria-hidden="true" />
            询问 AI 解释
          </button>
        </div>
      </div>
    </article>
  )
}
