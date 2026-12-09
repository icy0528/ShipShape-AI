import { Activity, Clock3 } from 'lucide-react'

import type { ScanSummary, Severity } from '../types/scan'
import { formatDate, formatNumber } from '../utils/format'
import { ScanStatusBadge } from './ScanStatusBadge'
import { SeverityBadge } from './SeverityBadge'

const STAGE_LABELS: Record<string, string> = {
  queued: '等待执行',
  preparing: '准备扫描',
  running_bandit: '运行 Bandit',
  running_ruff: '运行 Ruff',
  finished_bandit: 'Bandit 完成',
  finished_ruff: 'Ruff 完成',
  intake_project: '加载项目上下文',
  inspect_project: '检查项目结构',
  deterministic_results_loaded: '加载确定性结果',
  parallel_agent_audit: '多 Agent 并行审查',
  agent_security: '安全 Agent',
  agent_architecture: '架构 Agent',
  agent_reliability: '可靠性 Agent',
  agent_deployment: '部署 Agent',
  consolidate_findings: '归并风险',
  plan_remediation: '生成修复计划',
  ai_workflow: 'AI 工作流',
  policy_gate: '策略门',
  waiting_for_approval: '等待审批',
  apply_patch: '应用补丁',
  verification_completed: '验证完成',
  verification_failed: '验证失败',
  policy_no_action: '无需执行',
  policy_blocked: '策略阻止',
  approval_rejected: '审批拒绝',
  completed: '扫描完成',
  failed: '扫描失败',
}

const SEVERITIES: Severity[] = ['critical', 'high', 'medium', 'low', 'info']

export function stageLabel(stage: string): string {
  return STAGE_LABELS[stage] ?? stage
}

const STATUS_COPY: Record<ScanSummary['status'], string> = {
  queued: '已进入持久化队列，等待后台 worker 领取。',
  running: '扫描在后台执行中，页面通过 SSE 或轮询更新状态。',
  waiting_for_approval: '策略门已暂停工作流，等待人工审批后才能执行补丁。',
  blocked: '审批被拒绝或策略阻止；没有执行任何补丁。',
  completed: '扫描完成；结果仅覆盖已执行工具与规则，不代表项目整体安全。',
  failed: '扫描失败；请查看错误与分析器状态，未产生结果不会被标记为通过。',
}

const AI_STATUS_META: Record<
  ScanSummary['ai_status'],
  { label: string; className: string }
> = {
  disabled: {
    label: 'AI 未启用',
    className: 'border-white/10 bg-white/[0.03] text-mist-300',
  },
  completed: {
    label: 'AI 审查完成',
    className: 'border-emerald-400/25 bg-emerald-400/10 text-emerald-300',
  },
  partial: {
    label: 'AI 部分完成',
    className: 'border-amber-400/25 bg-amber-400/10 text-amber-300',
  },
  failed: {
    label: 'AI 审查失败',
    className: 'border-rose-400/30 bg-rose-400/10 text-rose-300',
  },
}

interface ScanProgressPanelProps {
  scan: ScanSummary
  analyzerCount?: number
  liveConnected?: boolean
}

export function ScanProgressPanel({
  scan,
  analyzerCount,
  liveConnected = false,
}: ScanProgressPanelProps) {
  const criticalHigh = (scan.severity_counts.critical ?? 0) + (scan.severity_counts.high ?? 0)
  const progress = Math.max(0, Math.min(100, scan.progress))
  const barClass =
    scan.status === 'failed'
      ? 'from-rose-500 to-rose-400'
      : scan.status === 'completed'
        ? 'from-emerald-500 to-emerald-400'
        : 'from-signal-500 via-signal-400 to-signal-300'

  return (
    <section className="panel overflow-hidden">
      <header className="flex flex-col gap-4 border-b border-white/[0.06] px-5 py-4 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex items-start gap-3">
          <span className="flex h-9 w-9 items-center justify-center rounded-lg border border-white/10 bg-white/[0.04] text-signal-300">
            <Activity size={17} strokeWidth={1.8} aria-hidden="true" />
          </span>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <p className="text-sm font-semibold text-mist-100">{stageLabel(scan.current_stage)}</p>
              <ScanStatusBadge status={scan.status} />
              <span
                className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] ${AI_STATUS_META[scan.ai_status].className}`}
              >
                {AI_STATUS_META[scan.ai_status].label}
              </span>
              {scan.status === 'queued' || scan.status === 'running' ? (
                <span className="font-mono text-[10px] text-mist-500">
                  {liveConnected ? 'SSE 实时连接' : '轮询回退'}
                </span>
              ) : null}
            </div>
            <p className="mt-1 max-w-2xl text-xs leading-relaxed text-mist-300">
              {STATUS_COPY[scan.status]}
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-4 text-[11px] text-mist-500">
          <span className="inline-flex items-center gap-1.5">
            <Clock3 size={12} aria-hidden="true" />
            创建 {formatDate(scan.created_at)}
          </span>
          {scan.finished_at ? <span>完成 {formatDate(scan.finished_at)}</span> : null}
          {analyzerCount !== undefined ? (
            <span className="font-mono">{analyzerCount} 个分析器</span>
          ) : null}
        </div>
      </header>

      <div className="space-y-4 px-5 py-4">
        <div>
          <div className="flex items-center justify-between font-mono text-[11px] text-mist-500">
            <span>PROGRESS</span>
            <span className="tabular-nums text-mist-100">{progress}%</span>
          </div>
          <div
            className="mt-2 h-1.5 overflow-hidden rounded-full bg-ink-700"
            role="progressbar"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={progress}
            aria-label="扫描进度"
          >
            <div
              className={`h-full rounded-full bg-gradient-to-r ${barClass} transition-[width] duration-500`}
              style={{ width: `${progress}%` }}
            />
          </div>
        </div>

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          {SEVERITIES.map((severity) => (
            <div
              key={severity}
              className="rounded-lg border border-white/[0.06] bg-ink-900/40 p-3"
            >
              <SeverityBadge severity={severity} />
              <p className="value-mono mt-2 text-lg">
                {formatNumber(scan.severity_counts[severity] ?? 0)}
              </p>
            </div>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-x-6 gap-y-2 border-t border-white/[0.06] pt-3 text-[11px]">
          <span className="text-mist-500">
            发现总数 <span className="font-mono text-mist-100">{scan.total_findings}</span>
          </span>
          <span className="text-mist-500">
            严重/高危{' '}
            <span className={`font-mono ${criticalHigh > 0 ? 'text-rose-300' : 'text-mist-100'}`}>
              {criticalHigh}
            </span>
          </span>
          <span className="text-mist-500">
            结果仅来自确定性工具；0 条结果不等于“安全”。
          </span>
        </div>
      </div>
    </section>
  )
}
