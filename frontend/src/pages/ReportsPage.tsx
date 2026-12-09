import { FileText, RefreshCw } from 'lucide-react'
import { Link } from 'react-router-dom'

import { ApiError } from '../api/client'
import { ScanStatusBadge } from '../components/ScanStatusBadge'
import { useScans } from '../hooks/useScans'
import { formatDate } from '../utils/format'

const AI_LABELS: Record<string, string> = {
  disabled: 'AI 未启用',
  completed: 'AI 完成',
  partial: 'AI 部分',
  failed: 'AI 失败',
}

export default function ReportsPage() {
  const scans = useScans(50, 0)
  const reportable = (scans.data?.items ?? []).filter(
    (scan) => scan.status !== 'queued' && scan.status !== 'running',
  )

  return (
    <div className="space-y-8">
      <section className="animate-fade-up">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
          <div>
            <p className="eyebrow">Reports / 审查报告</p>
            <h1 className="mt-2 text-3xl font-semibold tracking-tight text-mist-100">
              审查报告
            </h1>
            <p className="mt-2 max-w-2xl text-sm leading-relaxed text-mist-300">
              汇总扫描范围、发现、审批、补丁、验证、剩余风险与架构蓝图，并支持 JSON/Markdown
              导出。报告不是安全认证，也不代表可以上线。
            </p>
          </div>
          <button
            type="button"
            className="btn-ghost"
            onClick={() => void scans.refetch()}
            disabled={scans.isFetching}
          >
            <RefreshCw size={14} className={scans.isFetching ? 'animate-spin' : ''} />
            刷新
          </button>
        </div>
      </section>

      {scans.isError ? (
        <div className="panel border-rose-400/25 p-6">
          <p className="text-sm font-medium text-mist-100">报告列表加载失败</p>
          <p className="mt-1 text-xs text-mist-300">
            {scans.error instanceof ApiError ? scans.error.message : '无法连接后端服务'}
          </p>
        </div>
      ) : null}

      {scans.isLoading ? (
        <div className="space-y-3">
          {Array.from({ length: 4 }).map((_, index) => (
            <div key={index} className="panel h-20 animate-pulse" />
          ))}
        </div>
      ) : null}

      {!scans.isLoading && reportable.length === 0 ? (
        <div className="panel flex flex-col items-center gap-3 px-6 py-14 text-center">
          <span className="flex h-12 w-12 items-center justify-center rounded-xl border border-white/10 bg-white/[0.04] text-signal-300">
            <FileText size={22} aria-hidden="true" />
          </span>
          <div>
            <p className="text-sm font-semibold text-mist-100">还没有可生成报告的扫描</p>
            <p className="mt-1 max-w-md text-xs leading-relaxed text-mist-500">
              完成一次确定性扫描后，即可查看报告与条件性架构蓝图。
            </p>
          </div>
          <Link to="/scans" className="btn-primary mt-1">
            查看扫描任务
          </Link>
        </div>
      ) : null}

      {reportable.length > 0 ? (
        <section className="panel overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] border-collapse text-left">
              <thead>
                <tr className="border-b border-white/[0.06] text-[10px] uppercase tracking-[0.12em] text-mist-500">
                  <th className="px-5 py-3 font-medium">项目 / 扫描</th>
                  <th className="px-5 py-3 font-medium">状态</th>
                  <th className="px-5 py-3 font-medium">发现</th>
                  <th className="px-5 py-3 font-medium">AI</th>
                  <th className="px-5 py-3 font-medium">创建时间</th>
                  <th className="px-5 py-3 text-right font-medium">报告</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.05]">
                {reportable.map((scan) => {
                  const criticalHigh =
                    (scan.severity_counts.critical ?? 0) +
                    (scan.severity_counts.high ?? 0)
                  return (
                    <tr key={scan.id} className="row-hover">
                      <td className="px-5 py-4">
                        <p className="text-xs font-medium text-mist-100">
                          {scan.project_name}
                        </p>
                        <p className="mt-0.5 font-mono text-[10px] text-mist-500">
                          {scan.id.slice(0, 8)}
                        </p>
                      </td>
                      <td className="px-5 py-4">
                        <ScanStatusBadge status={scan.status} />
                      </td>
                      <td className="px-5 py-4 font-mono text-[11px] text-mist-300">
                        {scan.total_findings}
                        {criticalHigh > 0 ? (
                          <span className="ml-2 text-rose-300">
                            严重/高危 {criticalHigh}
                          </span>
                        ) : null}
                      </td>
                      <td className="px-5 py-4 text-[11px] text-mist-400">
                        {AI_LABELS[scan.ai_status] ?? scan.ai_status}
                      </td>
                      <td className="px-5 py-4 text-[11px] text-mist-500">
                        {formatDate(scan.created_at)}
                      </td>
                      <td className="px-5 py-4 text-right">
                        <Link
                          to={`/scans/${scan.id}/report`}
                          className="whitespace-nowrap text-xs font-medium text-signal-300 transition hover:text-signal-200"
                        >
                          查看报告
                        </Link>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}

      <p className="border-t border-white/[0.06] pt-4 text-[11px] leading-relaxed text-mist-500">
        报告由当前数据库记录实时生成；未执行的工具、未配置的模型与未验证项会明确列出。
      </p>
    </div>
  )
}
