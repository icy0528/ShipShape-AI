import { ArrowRight, GitCompareArrows } from 'lucide-react'

import type { DiffFinding, RiskDiff } from '../types/report'
import { SeverityBadge } from './SeverityBadge'

function DiffList({
  title,
  items,
  tone,
}: {
  title: string
  items: DiffFinding[]
  tone: string
}) {
  return (
    <div className="rounded-lg border border-white/[0.07] bg-ink-900/25 p-3">
      <div className="flex items-center justify-between gap-2">
        <p className={`text-[11px] font-medium ${tone}`}>{title}</p>
        <span className="font-mono text-[10px] text-mist-500">{items.length}</span>
      </div>
      {items.length === 0 ? (
        <p className="mt-2 text-[10px] text-mist-500">无</p>
      ) : (
        <ul className="mt-2 space-y-2">
          {items.slice(0, 12).map((item) => (
            <li key={`${item.rule_id}-${item.title}`} className="text-[10px] leading-relaxed">
              <div className="flex flex-wrap items-center gap-1.5">
                <SeverityBadge severity={item.severity} />
                <span className="text-mist-300">{item.title}</span>
              </div>
              <p className="mt-0.5 font-mono text-[9px] text-mist-500">
                {item.file_path ?? '项目级'}
                {item.line_start ? `:${item.line_start}` : ''} · {item.rule_id}
              </p>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

export function RiskDiffPanel({ diff }: { diff: RiskDiff }) {
  if (!diff.previous_scan_id) {
    return (
      <section className="panel p-5">
        <div className="flex items-center gap-2">
          <GitCompareArrows size={15} className="text-signal-300" aria-hidden="true" />
          <h2 className="text-sm font-semibold text-mist-100">修复前后差异</h2>
        </div>
        <p className="mt-2 text-xs leading-relaxed text-mist-400">{diff.note}</p>
      </section>
    )
  }

  return (
    <section className="panel overflow-hidden">
      <header className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.06] px-5 py-4">
        <div className="flex items-center gap-2">
          <GitCompareArrows size={15} className="text-signal-300" aria-hidden="true" />
          <h2 className="text-sm font-semibold text-mist-100">修复前后差异</h2>
        </div>
        <span className="font-mono text-[10px] text-mist-500">
          previous {diff.previous_scan_id.slice(0, 8)}
        </span>
      </header>
      <div className="space-y-3 px-5 py-4">
        <p className="text-[11px] leading-relaxed text-mist-500">{diff.note}</p>
        <div className="flex flex-wrap items-center gap-2 text-[10px] text-mist-400">
          {Object.entries(diff.severity_delta).map(([severity, delta]) => (
            <span
              key={severity}
              className={`rounded border px-2 py-0.5 font-mono ${
                delta > 0
                  ? 'border-rose-400/20 text-rose-300'
                  : delta < 0
                    ? 'border-emerald-400/20 text-emerald-300'
                    : 'border-white/10 text-mist-500'
              }`}
            >
              {severity} {delta > 0 ? '+' : ''}
              {delta}
            </span>
          ))}
        </div>
        <div className="grid gap-2 md:grid-cols-2 xl:grid-cols-4">
          <DiffList title="新增发现" items={diff.new_findings} tone="text-amber-300" />
          <DiffList title="已验证修复" items={diff.fixed_findings} tone="text-emerald-300" />
          <DiffList
            title="不再出现"
            items={diff.no_longer_detected}
            tone="text-signal-300"
          />
          <DiffList title="仍然开放" items={diff.still_open} tone="text-rose-300" />
        </div>
        <p className="flex items-center gap-1 text-[10px] text-mist-500">
          <ArrowRight size={11} aria-hidden="true" />
          “不再出现”不等于已验证修复，可能来自规则变化或文件未覆盖。
        </p>
      </div>
    </section>
  )
}
