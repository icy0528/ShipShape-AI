import { Bot, Info } from 'lucide-react'

import type { AgentRun } from '../types/scan'
import { AnalyzerStatusBadge } from './ScanStatusBadge'

const AGENT_LABELS: Record<string, string> = {
  security: '安全审查',
  architecture: '架构审查',
  reliability: '可靠性审查',
  deployment: '部署审查',
}

const MODE_LABELS: Record<string, string> = {
  ai: '模型推理',
  deterministic: '确定性',
  skipped: 'AI 未启用',
}

interface AgentRunsPanelProps {
  runs: AgentRun[]
}

export function AgentRunsPanel({ runs }: AgentRunsPanelProps) {
  return (
    <section className="panel overflow-hidden">
      <header className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.06] px-5 py-4">
        <div className="flex items-center gap-2">
          <Bot size={15} className="text-signal-300" aria-hidden="true" />
          <h2 className="text-sm font-semibold text-mist-100">多 Agent 审查</h2>
        </div>
        <span className="font-mono text-[10px] uppercase tracking-[0.16em] text-mist-500">
          LangGraph audit
        </span>
      </header>

      {runs.length === 0 ? (
        <p className="px-5 py-6 text-xs leading-relaxed text-mist-500">
          工作流尚未执行 Agent。配置模型后重新扫描可生成模型推断；未配置时不会伪造结果。
        </p>
      ) : (
        <ul className="divide-y divide-white/[0.05]">
          {runs.map((run) => (
            <li key={run.agent_name} className="px-5 py-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm font-medium text-mist-100">
                    {AGENT_LABELS[run.agent_name] ?? run.agent_name}
                  </span>
                  <AnalyzerStatusBadge status={run.status} />
                  <span className="rounded border border-white/10 bg-white/[0.03] px-1.5 py-0.5 font-mono text-[10px] text-mist-500">
                    {MODE_LABELS[run.mode] ?? run.mode}
                  </span>
                </div>
                <div className="flex items-center gap-4 font-mono text-[11px] text-mist-500">
                  <span>{run.finding_count} 条入库</span>
                  <span>{run.duration_ms !== null ? `${run.duration_ms} ms` : '—'}</span>
                </div>
              </div>

              {run.provider ? (
                <p className="mt-1 font-mono text-[10px] text-mist-500">
                  {run.provider} / {run.model ?? 'unknown model'}
                </p>
              ) : null}

              {run.summary ? (
                <p className="mt-2 text-xs leading-relaxed text-mist-300">{run.summary}</p>
              ) : null}

              {run.error_summary ? (
                <p className="mt-2 rounded-md border border-rose-400/20 bg-rose-500/[0.05] px-3 py-2 text-[11px] leading-relaxed text-rose-200">
                  {run.error_summary}
                </p>
              ) : null}

              {run.limitations.length > 0 ? (
                <details className="mt-2">
                  <summary className="flex w-fit cursor-pointer list-none items-center gap-1 text-[11px] text-mist-500 transition hover:text-mist-300 [&::-webkit-details-marker]:hidden">
                    <Info size={12} aria-hidden="true" />
                    Agent 限制（{run.limitations.length}）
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

      <p className="border-t border-white/[0.06] px-5 py-3 text-[10px] leading-relaxed text-mist-500">
        Agent 只读取有限的项目上下文；模型推断不等同于真实漏洞，严重度最高按中危入库，需人工复核。
      </p>
    </section>
  )
}
