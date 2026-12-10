import { Loader2, RefreshCw, Wrench } from 'lucide-react'

import type { RemediationPlan } from '../types/scan'
import { SeverityBadge } from './SeverityBadge'

interface RemediationPlanPanelProps {
  plan: RemediationPlan | null
  loading?: boolean
  regenerating: boolean
  onRegenerate: () => void
  error?: string | null
}

export function RemediationPlanPanel({
  plan,
  loading = false,
  regenerating,
  onRegenerate,
  error,
}: RemediationPlanPanelProps) {
  return (
    <section className="panel overflow-hidden">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-white/[0.06] px-5 py-4">
        <div className="flex items-center gap-2">
          <Wrench size={15} className="text-signal-300" aria-hidden="true" />
          <h2 className="text-sm font-semibold text-mist-100">修复计划</h2>
          {plan ? (
            <span className="font-mono text-[10px] text-mist-500">v{plan.version}</span>
          ) : null}
        </div>
        <button
          type="button"
          className="btn-ghost px-2.5 py-1.5 text-xs"
          onClick={onRegenerate}
          disabled={regenerating}
        >
          {regenerating ? (
            <Loader2 size={13} className="animate-spin" aria-hidden="true" />
          ) : (
            <RefreshCw size={13} aria-hidden="true" />
          )}
          重新生成计划
        </button>
      </header>

      {loading ? (
        <div className="space-y-2 p-5">
          <div className="h-4 w-2/3 animate-pulse rounded bg-white/[0.05]" />
          <div className="h-16 animate-pulse rounded bg-white/[0.03]" />
        </div>
      ) : error ? (
        <p className="px-5 py-4 text-xs text-rose-300">{error}</p>
      ) : !plan ? (
        <p className="px-5 py-6 text-xs leading-relaxed text-mist-500">
          尚无修复计划。扫描完成或重新生成后，系统会基于当前发现生成建议。
        </p>
      ) : (
        <div className="space-y-3 px-5 py-4">
          <p className="text-xs leading-relaxed text-mist-300">{plan.summary}</p>
          <div className="flex flex-wrap items-center gap-2 text-[10px] text-mist-500">
            <span className="rounded border border-white/10 px-1.5 py-0.5 font-mono">
              {plan.generator}
            </span>
            <span className="rounded border border-white/10 px-1.5 py-0.5 font-mono">
              risk: {plan.risk_level}
            </span>
            <span className="rounded border border-amber-400/20 bg-amber-400/[0.05] px-1.5 py-0.5 text-amber-200">
              {plan.actions.some((action) => action.patch)
                ? '获批补丁仅在隔离副本执行'
                : '人工方案 · 确认后不修改代码'}
            </span>
          </div>

          {plan.actions.length === 0 ? (
            <p className="text-xs text-mist-500">没有需要修复的开放风险。</p>
          ) : (
            <ul className="divide-y divide-white/[0.05]">
              {plan.actions.map((action, index) => (
                <li key={`${action.finding_id ?? action.title}-${index}`} className="py-3">
                  <details className="group">
                    <summary className="flex cursor-pointer list-none items-start justify-between gap-3 [&::-webkit-details-marker]:hidden">
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <SeverityBadge severity={action.severity} />
                          <span className="text-xs font-medium text-mist-100">
                            {action.title}
                          </span>
                          {action.approval_required ? (
                            <span className="rounded border border-amber-400/25 bg-amber-400/[0.05] px-1.5 py-0.5 text-[9px] text-amber-200">
                              人工方案 · 需审批确认
                            </span>
                          ) : null}
                        </div>
                        <p className="mt-1 truncate font-mono text-[10px] text-mist-500">
                          {action.target_files.length > 0
                            ? action.target_files.join(', ')
                            : '项目级'}
                        </p>
                      </div>
                      <span className="shrink-0 rounded border border-white/10 px-1.5 py-0.5 font-mono text-[10px] text-mist-300">
                        {action.required_permission}
                      </span>
                    </summary>

                    <div className="mt-3 space-y-2 border-t border-white/[0.06] pt-3 text-[11px] leading-relaxed text-mist-300">
                      <p>{action.strategy}</p>
                      {action.patch ? (
                        <div className="rounded border border-signal-400/20 bg-signal-400/[0.04] px-3 py-2">
                          <p className="font-mono text-[10px] text-signal-200">
                            结构化补丁：{action.patch.file_path}:
                            {action.patch.line_start}-{action.patch.line_end}
                          </p>
                          <p className="mt-1 text-mist-400">
                            {action.patch.summary || '仅在审批后应用于隔离副本'}
                          </p>
                        </div>
                      ) : action.approval_required ? (
                        <p className="rounded border border-amber-400/20 bg-amber-400/[0.04] px-3 py-2 text-amber-200/80">
                          该架构类修复为人工方案。审批只确认方案，不会修改代码；
                          请按步骤人工实施后重新扫描验证。
                        </p>
                      ) : (
                        <p className="text-mist-500">没有安全的结构化补丁，需要人工处理。</p>
                      )}
                      <div>
                        <p className="eyebrow">测试方案</p>
                        <ul className="mt-1 space-y-1 text-mist-500">
                          {action.test_plan.map((step) => (
                            <li key={step}>· {step}</li>
                          ))}
                        </ul>
                      </div>
                      <div>
                        <p className="eyebrow">回滚</p>
                        <p className="mt-1 text-mist-500">{action.rollback_plan}</p>
                      </div>
                      <div>
                        <p className="eyebrow">副作用</p>
                        <ul className="mt-1 space-y-1 text-mist-500">
                          {action.side_effects.map((effect) => (
                            <li key={effect}>· {effect}</li>
                          ))}
                        </ul>
                      </div>
                      <p className="text-amber-200/80">
                        自动修复：{action.auto_fix_allowed ? '允许（仍需审批）' : '不允许'}
                      </p>
                    </div>
                  </details>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      <p className="border-t border-white/[0.06] px-5 py-3 text-[10px] leading-relaxed text-mist-500">
        计划本身不会修改文件。只有获批的结构化补丁才会写入隔离副本，并经过测试与复扫验证；
        人工方案获批后仅记录确认，不会自动修改代码。
      </p>
    </section>
  )
}
