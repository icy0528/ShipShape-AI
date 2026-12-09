import { ChevronDown, FileCode2, Wrench } from 'lucide-react'

import type { Finding } from '../types/scan'
import { ConfidenceBadge } from './ConfidenceBadge'
import { SeverityBadge } from './SeverityBadge'

const CATEGORY_LABELS: Record<string, string> = {
  security: '安全',
  architecture: '架构',
  reliability: '可靠性',
  deployment: '部署',
  dependency: '依赖',
  maintainability: '可维护性',
}

const STATUS_LABELS: Record<string, string> = {
  open: '待处理',
  fixed: '已修复',
  accepted: '已接受',
  false_positive: '误报',
  wont_fix: '不修复',
}

const TOOL_LABELS: Record<string, string> = {
  bandit: 'Bandit',
  ruff: 'Ruff',
}

interface FindingRowProps {
  finding: Finding
}

export function FindingRow({ finding }: FindingRowProps) {
  const location = finding.file_path
    ? `${finding.file_path}${finding.line_start ? `:${finding.line_start}` : ''}`
    : '项目级（无文件定位）'

  const inferred = finding.evidence_kind === 'inferred'
  return (
    <article
      className={`panel overflow-hidden ${inferred ? 'border-amber-400/20' : ''}`}
    >
      <div className="flex flex-col gap-3 px-5 py-4">
        <div className="flex flex-wrap items-center gap-2">
          <SeverityBadge severity={finding.severity} />
          <span className="rounded border border-white/10 bg-white/[0.03] px-1.5 py-0.5 text-[10px] text-mist-300">
            {CATEGORY_LABELS[finding.category] ?? finding.category}
          </span>
          <ConfidenceBadge confidence={finding.confidence} />
          <span
            className={`rounded border px-1.5 py-0.5 text-[10px] ${
              inferred
                ? 'border-amber-400/30 bg-amber-400/[0.06] text-amber-200'
                : 'border-signal-400/20 bg-signal-400/[0.04] text-signal-200'
            }`}
          >
            {inferred ? '模型推断' : '确定性证据'}
          </span>
          <span className="font-mono text-[10px] text-mist-500">
            {inferred
              ? `AI · ${finding.source_agent ?? 'agent'}`
              : (TOOL_LABELS[finding.source_tool] ?? finding.source_tool)}{' '}
            · {finding.rule_id}
          </span>
          <span className="ml-auto font-mono text-[10px] text-mist-500">
            {STATUS_LABELS[finding.status] ?? finding.status}
          </span>
        </div>

        <div>
          <h3 className="text-sm font-semibold leading-snug text-mist-100">{finding.title}</h3>
          <p className="mt-1 inline-flex items-center gap-1.5 font-mono text-[11px] text-mist-500">
            <FileCode2 size={12} aria-hidden="true" />
            {location}
          </p>
        </div>

        <details className="group">
          <summary className="flex w-fit cursor-pointer list-none items-center gap-1 text-[11px] font-medium text-signal-300 transition hover:text-signal-200 [&::-webkit-details-marker]:hidden">
            查看证据与修复建议
            <ChevronDown size={12} className="transition group-open:rotate-180" aria-hidden="true" />
          </summary>

          <div className="mt-3 space-y-3 border-t border-white/[0.06] pt-3">
            <p className="text-xs leading-relaxed text-mist-300">{finding.description}</p>

            {finding.evidence ? (
              <div>
                <p className="eyebrow">证据</p>
                <pre className="mt-1 max-h-56 overflow-auto whitespace-pre-wrap break-words rounded-md border border-white/[0.07] bg-ink-950/70 px-3 py-2 font-mono text-[11px] leading-relaxed text-mist-300">
                  {finding.evidence}
                </pre>
              </div>
            ) : null}

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <p className="eyebrow">影响</p>
                <p className="mt-1 text-xs leading-relaxed text-mist-300">{finding.impact}</p>
              </div>
              <div>
                <p className="eyebrow">建议操作</p>
                <p className="mt-1 text-xs leading-relaxed text-mist-300">
                  {finding.recommended_action}
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2 rounded-md border border-white/[0.06] bg-white/[0.015] px-3 py-2 text-[11px] text-mist-500">
              <Wrench size={12} aria-hidden="true" />
              {finding.auto_fix_allowed
                ? '存在结构化补丁；必须审批后写入隔离副本，并经过测试与复扫。'
                : '没有安全的结构化补丁；需要人工处理并重新扫描。'}
            </div>
          </div>
        </details>
      </div>
    </article>
  )
}
