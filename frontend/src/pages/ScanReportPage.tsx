import { useState } from 'react'
import {
  AlertTriangle,
  ArrowLeft,
  Download,
  FileJson,
  FileText,
  Loader2,
  Printer,
  RefreshCw,
  ShieldAlert,
} from 'lucide-react'
import { Link, useParams } from 'react-router-dom'

import { ApiError } from '../api/client'
import { downloadReport } from '../api/reports'
import { BlueprintPanel } from '../components/BlueprintPanel'
import { RiskDiffPanel } from '../components/RiskDiffPanel'
import { ScanStatusBadge } from '../components/ScanStatusBadge'
import { SeverityBadge } from '../components/SeverityBadge'
import { useGenerateBlueprint, useReport } from '../hooks/useReports'
import { formatDate } from '../utils/format'

const AI_LABELS: Record<string, string> = {
  disabled: 'AI 未启用',
  completed: 'AI 完成',
  partial: 'AI 部分完成',
  failed: 'AI 失败',
}

function Metric({
  label,
  value,
  hint,
  tone = 'text-mist-100',
}: {
  label: string
  value: string | number
  hint?: string
  tone?: string
}) {
  return (
    <div className="panel px-4 py-4">
      <p className="eyebrow">{label}</p>
      <p className={`mt-2 font-mono text-2xl font-semibold ${tone}`}>{value}</p>
      {hint ? <p className="mt-1 text-[10px] text-mist-500">{hint}</p> : null}
    </div>
  )
}

export default function ScanReportPage() {
  const { scanId } = useParams<{ scanId: string }>()
  const reportQuery = useReport(scanId)
  const regenerate = useGenerateBlueprint(scanId)
  const [exporting, setExporting] = useState<'md' | 'json' | null>(null)
  const [exportError, setExportError] = useState<string | null>(null)

  const report = reportQuery.data
  const apiError = reportQuery.error instanceof ApiError ? reportQuery.error : null

  const handleDownload = async (format: 'md' | 'json') => {
    if (!scanId) return
    setExportError(null)
    setExporting(format)
    try {
      await downloadReport(scanId, format)
    } catch (error) {
      setExportError(error instanceof Error ? error.message : '下载失败')
    } finally {
      setExporting(null)
    }
  }

  if (reportQuery.isLoading) {
    return (
      <div className="space-y-4">
        <div className="panel h-28 animate-pulse" />
        <div className="grid gap-4 md:grid-cols-4">
          {Array.from({ length: 4 }).map((_, index) => (
            <div key={index} className="panel h-28 animate-pulse" />
          ))}
        </div>
        <div className="panel h-64 animate-pulse" />
      </div>
    )
  }

  if (reportQuery.isError || !report) {
    return (
      <div className="panel border-rose-400/25 p-8">
        <div className="flex items-start gap-3">
          <AlertTriangle size={20} className="mt-0.5 text-rose-300" aria-hidden="true" />
          <div>
            <p className="text-sm font-semibold text-mist-100">报告加载失败</p>
            <p className="mt-1 text-xs text-mist-300">
              {apiError?.message ?? '无法连接后端服务或报告不存在。'}
            </p>
            <div className="mt-4 flex gap-2">
              <Link to="/reports" className="btn-ghost">
                <ArrowLeft size={14} />
                返回报告列表
              </Link>
              <button
                type="button"
                className="btn-primary"
                onClick={() => void reportQuery.refetch()}
              >
                重试
              </button>
            </div>
          </div>
        </div>
      </div>
    )
  }

  const criticalHigh =
    (report.severity_counts.critical ?? 0) + (report.severity_counts.high ?? 0)
  const verifiedPatches = report.patches.filter(
    (patch) => patch.verification_status === 'verified',
  ).length

  return (
    <div className="space-y-6">
      <section className="animate-fade-up">
        <div className="flex flex-col gap-4 xl:flex-row xl:items-start xl:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <Link
                to={`/scans/${report.scan.id}`}
                className="inline-flex items-center gap-1 text-[11px] text-mist-400 transition hover:text-mist-200"
              >
                <ArrowLeft size={13} />
                返回扫描
              </Link>
              <span className="text-mist-600">/</span>
              <span className="font-mono text-[10px] text-mist-500">
                {report.scan.id.slice(0, 8)}
              </span>
            </div>
            <h1 className="mt-2 text-3xl font-semibold tracking-tight text-mist-100">
              {report.project.name}
            </h1>
            <p className="mt-1 text-xs text-mist-400">
              审查报告 · {formatDate(report.generated_at)}
            </p>
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <ScanStatusBadge status={report.scan.status} />
              <span className="rounded-full border border-white/10 bg-white/[0.03] px-2 py-0.5 text-[10px] text-mist-300">
                {AI_LABELS[report.scan.ai_status] ?? report.scan.ai_status}
              </span>
              <span className="font-mono text-[10px] text-mist-500">
                {report.scope.tools.join(' · ')}
              </span>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 print:hidden">
            <button
              type="button"
              className="btn-ghost"
              onClick={() => void handleDownload('json')}
              disabled={exporting !== null}
            >
              {exporting === 'json' ? (
                <Loader2 size={14} className="animate-spin" />
              ) : (
                <FileJson size={14} />
              )}
              JSON
            </button>
            <button
              type="button"
              className="btn-ghost"
              onClick={() => void handleDownload('md')}
              disabled={exporting !== null}
            >
              {exporting === 'md' ? (
                <Loader2 size={14} className="animate-spin" />
              ) : (
                <Download size={14} />
              )}
              Markdown
            </button>
            <button
              type="button"
              className="btn-ghost"
              onClick={() => window.print()}
            >
              <Printer size={14} />
              打印
            </button>
            <button
              type="button"
              className="btn-primary"
              onClick={() => regenerate.mutate()}
              disabled={regenerate.isPending}
            >
              {regenerate.isPending ? (
                <Loader2 size={14} className="animate-spin" />
              ) : (
                <RefreshCw size={14} />
              )}
              重新生成蓝图
            </button>
          </div>
        </div>
      </section>

      {exportError ? (
        <div className="rounded-lg border border-rose-400/25 bg-rose-500/[0.06] px-4 py-3 text-xs text-rose-200">
          {exportError}
        </div>
      ) : null}

      <div className="rounded-lg border border-signal-400/20 bg-signal-400/[0.04] px-4 py-3 text-xs leading-relaxed text-mist-300">
        <span className="font-medium text-mist-100">结论边界：</span>
        {report.conclusion}
      </div>

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Metric
          label="发现总数"
          value={report.scan.total_findings}
          hint="包含已修复/开放；报告明细保留状态"
        />
        <Metric
          label="严重 / 高危"
          value={criticalHigh}
          tone={criticalHigh > 0 ? 'text-rose-300' : 'text-emerald-300'}
          hint="仍需人工确认"
        />
        <Metric
          label="验证通过的补丁"
          value={verifiedPatches}
          tone={verifiedPatches > 0 ? 'text-emerald-300' : 'text-mist-100'}
          hint={`共 ${report.patches.length} 个补丁记录`}
        />
        <Metric
          label="未验证项"
          value={report.unverified.length}
          tone={report.unverified.length > 0 ? 'text-amber-300' : 'text-emerald-300'}
          hint="报告中逐项列出"
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <section className="panel p-5">
          <div className="flex items-center gap-2">
            <ShieldAlert size={15} className="text-rose-300" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-mist-100">剩余风险</h2>
            <span className="font-mono text-[10px] text-mist-500">
              {report.remaining_risks.length}
            </span>
          </div>
          {report.remaining_risks.length === 0 ? (
            <p className="mt-2 text-xs text-mist-500">
              未记录开放风险；这不代表项目安全。
            </p>
          ) : (
            <ul className="mt-3 space-y-2">
              {report.remaining_risks.slice(0, 12).map((item) => (
                <li key={`${item.title}-${item.location ?? ''}`} className="text-[11px] leading-relaxed">
                  <div className="flex flex-wrap items-center gap-2">
                    <SeverityBadge severity={item.severity} />
                    <span className="text-mist-200">{item.title}</span>
                  </div>
                  <p className="mt-0.5 text-mist-500">
                    {item.location ? `${item.location} · ` : ''}
                    {item.reason}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="panel p-5">
          <div className="flex items-center gap-2">
            <AlertTriangle size={15} className="text-amber-300" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-mist-100">未验证项</h2>
            <span className="font-mono text-[10px] text-mist-500">
              {report.unverified.length}
            </span>
          </div>
          {report.unverified.length === 0 ? (
            <p className="mt-2 text-xs text-mist-500">未记录额外未验证项。</p>
          ) : (
            <ul className="mt-3 space-y-2">
              {report.unverified.map((item) => (
                <li key={`${item.area}-${item.detail}`} className="text-[11px] leading-relaxed">
                  <p className="text-mist-200">{item.area}</p>
                  <p className="mt-0.5 text-mist-500">{item.detail}</p>
                  <p className="mt-0.5 text-amber-200/70">影响：{item.impact}</p>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      {report.diff ? <RiskDiffPanel diff={report.diff} /> : null}

      <section className="panel overflow-hidden">
        <header className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.06] px-5 py-4">
          <div className="flex items-center gap-2">
            <FileText size={15} className="text-signal-300" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-mist-100">发现明细</h2>
          </div>
          <span className="font-mono text-[10px] text-mist-500">
            {report.findings.length} / {report.scan.total_findings}
          </span>
        </header>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] border-collapse text-left">
            <thead>
              <tr className="border-b border-white/[0.06] text-[10px] uppercase tracking-[0.12em] text-mist-500">
                <th className="px-5 py-3 font-medium">严重度</th>
                <th className="px-5 py-3 font-medium">发现</th>
                <th className="px-5 py-3 font-medium">位置</th>
                <th className="px-5 py-3 font-medium">来源</th>
                <th className="px-5 py-3 font-medium">状态</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.05]">
              {report.findings.map((finding) => (
                <tr key={finding.id}>
                  <td className="px-5 py-3">
                    <SeverityBadge severity={finding.severity} />
                  </td>
                  <td className="px-5 py-3">
                    <p className="text-[11px] text-mist-200">{finding.title}</p>
                    <p className="mt-0.5 max-w-xl text-[10px] leading-relaxed text-mist-500">
                      {finding.description}
                    </p>
                  </td>
                  <td className="max-w-[180px] px-5 py-3 font-mono text-[10px] text-mist-400">
                    {finding.file_path ?? '项目级'}
                    {finding.line_start ? `:${finding.line_start}` : ''}
                  </td>
                  <td className="px-5 py-3 font-mono text-[10px] text-mist-500">
                    {finding.evidence_kind === 'inferred'
                      ? `AI · ${finding.source_agent ?? 'agent'}`
                      : `${finding.source_tool} · ${finding.rule_id}`}
                  </td>
                  <td className="px-5 py-3 text-[10px] text-mist-400">
                    {finding.status}
                  </td>
                </tr>
              ))}
              {report.findings.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-5 py-8 text-center text-xs text-mist-500">
                    未发现匹配规则；这不代表项目安全。
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
      </section>

      {report.blueprint ? (
        <BlueprintPanel blueprint={report.blueprint} />
      ) : (
        <section className="panel p-5 text-xs text-mist-500">
          尚无架构蓝图，可点击“重新生成蓝图”。
        </section>
      )}

      <section className="grid gap-4 lg:grid-cols-2">
        <div className="panel p-5">
          <h2 className="text-sm font-semibold text-mist-100">审批与补丁</h2>
          {report.approvals.length === 0 && report.patches.length === 0 ? (
            <p className="mt-2 text-xs text-mist-500">无审批或补丁记录。</p>
          ) : (
            <div className="mt-3 space-y-3">
              {report.approvals.map((approval) => (
                <div key={approval.id} className="rounded-md border border-white/[0.06] px-3 py-2">
                  <p className="text-[11px] text-mist-200">{approval.action_title}</p>
                  <p className="mt-0.5 font-mono text-[10px] text-mist-500">
                    {approval.status} · plan v{approval.plan_version}
                  </p>
                </div>
              ))}
              {report.patches.map((patch) => (
                <div key={patch.id} className="rounded-md border border-white/[0.06] px-3 py-2">
                  <p className="text-[11px] text-mist-200">{patch.patch_summary}</p>
                  <p className="mt-0.5 font-mono text-[10px] text-mist-500">
                    {patch.execution_status} · {patch.verification_status} ·{' '}
                    {patch.changed_files.join(', ') || '—'}
                  </p>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="panel p-5">
          <h2 className="text-sm font-semibold text-mist-100">验证记录</h2>
          {report.verification.length === 0 ? (
            <p className="mt-2 text-xs text-mist-500">
              未执行验证；补丁不能视为已验证修复。
            </p>
          ) : (
            <ul className="mt-3 space-y-2">
              {report.verification.map((item) => (
                <li key={item.id} className="flex items-center justify-between gap-3 text-[11px]">
                  <span className="text-mist-300">{item.command_name}</span>
                  <span
                    className={
                      item.status === 'passed' ? 'text-emerald-300' : 'text-rose-300'
                    }
                  >
                    {item.status} · exit {item.exit_code ?? '—'}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>

      <section className="panel p-5">
        <h2 className="text-sm font-semibold text-mist-100">能力限制</h2>
        <ul className="mt-3 space-y-2 text-[11px] leading-relaxed text-mist-400">
          {report.limitations.map((item) => (
            <li key={item}>· {item}</li>
          ))}
        </ul>
      </section>

      <p className="pb-4 text-center text-[10px] text-mist-500">
        由 ShipShape AI 生成 · 工具状态与验证结果以实际记录为准
      </p>
    </div>
  )
}
