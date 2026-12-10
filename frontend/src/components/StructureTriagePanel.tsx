import { AlertTriangle, Info, Sparkles } from 'lucide-react'

import type { Finding, StructureTriage, StructureTriageItem } from '../types/scan'

const STATUS_LABELS: Record<string, string> = {
  not_run: '尚未运行',
  completed: '已完成',
  skipped: '未启用',
  failed: '执行失败',
}

const CONFIDENCE_LABELS: Record<string, string> = {
  high: '高置信度',
  medium: '中置信度',
  low: '低置信度',
}

interface StructureTriagePanelProps {
  triage: StructureTriage | null | undefined
  findings: Finding[]
  onSelectFinding: (finding: Finding) => void
}

function matchFinding(
  item: StructureTriageItem,
  findings: Finding[],
): Finding | undefined {
  return findings.find(
    (finding) =>
      finding.rule_id === item.rule_id &&
      finding.file_path === item.file_path &&
      finding.line_start === item.line_start,
  )
}

export function StructureTriagePanel({
  triage,
  findings,
  onSelectFinding,
}: StructureTriagePanelProps) {
  if (!triage || triage.status === 'not_run') {
    return (
      <div className="rounded-lg border border-dashed border-white/10 px-4 py-5 text-[11px] leading-relaxed text-mist-500">
        AI 解读尚未运行。完成扫描后，这里会基于确定性结构发现给出可行动性判断、
        证据引用与建议；AI 不会修改、删除或降级原始发现。
      </div>
    )
  }

  const incomplete = triage.status === 'failed'
  return (
    <div className="space-y-3 rounded-xl border border-white/[0.07] bg-ink-900/30 p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="flex items-center gap-1.5 text-xs font-semibold text-mist-100">
            <Sparkles size={13} className="text-signal-300" aria-hidden="true" />
            AI 解读
          </h2>
          <p className="mt-1 text-[10px] leading-relaxed text-mist-500">
            只消费确定性结构发现；证据引用已由程序校验，结论需人工复核。
          </p>
        </div>
        <span
          className={[
            'rounded border px-1.5 py-0.5 text-[9px]',
            incomplete
              ? 'border-rose-400/25 bg-rose-400/[0.05] text-rose-200'
              : triage.status === 'completed'
                ? 'border-emerald-400/20 bg-emerald-400/[0.04] text-emerald-200'
                : 'border-amber-400/25 bg-amber-400/[0.05] text-amber-200',
          ].join(' ')}
        >
          {STATUS_LABELS[triage.status] ?? triage.status}
        </span>
      </div>

      {triage.provider ? (
        <p className="font-mono text-[9px] text-mist-500">
          {triage.provider} / {triage.model ?? 'unknown model'}
          {triage.duration_ms !== null ? ` · ${triage.duration_ms} ms` : ''}
        </p>
      ) : null}

      {triage.summary ? (
        <p className="text-[11px] leading-relaxed text-mist-300">{triage.summary}</p>
      ) : null}

      {triage.error_summary ? (
        <p className="rounded-md border border-rose-400/20 bg-rose-500/[0.05] px-2.5 py-2 text-[10px] leading-relaxed text-rose-200">
          {triage.error_summary}
        </p>
      ) : null}

      {triage.items.length > 0 ? (
        <div className="space-y-1.5">
          {triage.items.map((item) => {
            const finding = matchFinding(item, findings)
            const content = (
              <>
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="font-mono text-[9px] text-mist-500">
                    {item.severity || 'info'}
                  </span>
                  <span className="line-clamp-1 text-[10px] font-medium text-mist-200">
                    {item.title || item.rule_id || item.finding_ref}
                  </span>
                  <span
                    className={[
                      'ml-auto shrink-0 rounded border px-1 py-0.5 text-[9px]',
                      item.is_actionable
                        ? 'border-emerald-400/25 bg-emerald-400/[0.05] text-emerald-200'
                        : 'border-amber-400/25 bg-amber-400/[0.05] text-amber-200',
                    ].join(' ')}
                  >
                    {item.is_actionable ? '可行动' : '需人工复核'}
                  </span>
                  <span className="shrink-0 rounded border border-white/10 bg-white/[0.03] px-1 py-0.5 text-[9px] text-mist-500">
                    {CONFIDENCE_LABELS[item.confidence] ?? item.confidence}
                  </span>
                </div>
                <p className="mt-1 text-[10px] leading-relaxed text-mist-300">
                  {item.suggestion}
                </p>
                {item.reason && item.reason !== item.suggestion ? (
                  <p className="mt-0.5 text-[9px] leading-relaxed text-mist-500">
                    依据：{item.reason}
                  </p>
                ) : null}
                <p className="mt-0.5 flex flex-wrap items-center gap-2 font-mono text-[9px] text-mist-500">
                  <span>
                    {item.file_path ?? '项目级'}
                    {item.line_start ? `:${item.line_start}` : ''}
                  </span>
                  <span>证据 {item.evidence_refs.length} 条</span>
                  {item.manual_review_required ? <span>人工复核</span> : null}
                </p>
              </>
            )
            return finding ? (
              <button
                key={`${item.finding_ref}-${item.rule_id}`}
                type="button"
                onClick={() => onSelectFinding(finding)}
                className="w-full rounded border border-white/[0.05] px-2 py-1.5 text-left hover:border-white/15"
              >
                {content}
              </button>
            ) : (
              <div
                key={`${item.finding_ref}-${item.rule_id}`}
                className="rounded border border-white/[0.05] px-2 py-1.5"
              >
                {content}
              </div>
            )
          })}
        </div>
      ) : (
        <p className="text-[10px] text-mist-500">
          {triage.status === 'skipped'
            ? '本次没有生成 AI 解读；确定性结构结果仍然有效。'
            : '模型没有返回可用的解读条目。'}
        </p>
      )}

      {triage.limitations.length > 0 ? (
        <details>
          <summary className="flex w-fit cursor-pointer list-none items-center gap-1 text-[10px] text-mist-500 transition hover:text-mist-300 [&::-webkit-details-marker]:hidden">
            <Info size={11} aria-hidden="true" />
            解读限制（{triage.limitations.length}）
          </summary>
          <ul className="mt-1 space-y-1 text-[10px] leading-relaxed text-mist-500">
            {triage.limitations.slice(0, 6).map((item) => (
              <li key={item}>· {item}</li>
            ))}
          </ul>
        </details>
      ) : null}

      {triage.stats.dropped_items || triage.stats.invalid_evidence_refs ? (
        <div className="flex items-start gap-2 rounded-md border border-amber-400/20 bg-amber-400/[0.04] px-2.5 py-2 text-[10px] leading-relaxed text-amber-200">
          <AlertTriangle size={12} className="mt-0.5 shrink-0" aria-hidden="true" />
          已丢弃 {triage.stats.dropped_items ?? 0} 条引用不存在发现的解读，
          移除 {triage.stats.invalid_evidence_refs ?? 0} 个无效证据引用。
        </div>
      ) : null}
    </div>
  )
}
