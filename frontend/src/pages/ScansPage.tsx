import { useState } from 'react'
import { AlertTriangle, Loader2, RefreshCw, ScanLine } from 'lucide-react'
import { Link } from 'react-router-dom'

import { ApiError } from '../api/client'
import { stageLabel } from '../components/ScanProgressPanel'
import { ScanStatusBadge } from '../components/ScanStatusBadge'
import { useScans } from '../hooks/useScans'
import type { ScanSummary } from '../types/scan'
import { formatDate, formatNumber } from '../utils/format'

const PAGE_SIZE = 20

function CriticalHigh({ scan }: { scan: ScanSummary }) {
  const value = (scan.severity_counts.critical ?? 0) + (scan.severity_counts.high ?? 0)
  return (
    <span className={`font-mono text-xs tabular-nums ${value > 0 ? 'text-rose-300' : 'text-mist-300'}`}>
      {value}
    </span>
  )
}

function Progress({ scan }: { scan: ScanSummary }) {
  const value = Math.max(0, Math.min(100, scan.progress))
  return (
    <div className="w-28">
      <div className="flex items-center justify-between gap-2 font-mono text-[10px] text-mist-500">
        <span className="truncate">{stageLabel(scan.current_stage)}</span>
        <span>{value}%</span>
      </div>
      <div className="mt-1 h-1 overflow-hidden rounded-full bg-ink-700">
        <div
          className={`h-full rounded-full ${
            scan.status === 'failed'
              ? 'bg-rose-400'
              : scan.status === 'completed'
                ? 'bg-emerald-400'
                : 'bg-signal-300'
          }`}
          style={{ width: `${value}%` }}
        />
      </div>
    </div>
  )
}

export default function ScansPage() {
  const [page, setPage] = useState(0)
  const { data, isLoading, isError, error, refetch, isFetching } = useScans(
    PAGE_SIZE,
    page * PAGE_SIZE,
  )
  const total = data?.total ?? 0
  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE))
  const apiError = error instanceof ApiError ? error : null

  return (
    <div className="space-y-8">
      <section className="animate-fade-up">
        <div className="flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
          <div>
            <p className="eyebrow">Scans / 扫描任务</p>
            <h1 className="mt-2 text-3xl font-semibold tracking-tight text-mist-100">扫描任务</h1>
            <p className="mt-2 max-w-2xl text-sm leading-relaxed text-mist-300">
              后台 worker 先执行 Bandit/Ruff 确定性扫描，再运行 LangGraph 多 Agent 审查（需配置模型）。
              所有确定性结果都记录规则、文件与行号；AI 推断会单独标记并要求人工复核。
            </p>
          </div>
          <div className="flex items-center gap-3">
            <div className="text-right">
              <p className="eyebrow">扫描总数</p>
              <p className="value-mono mt-1 text-sm">{isLoading ? '—' : `${total} 次`}</p>
            </div>
            <button
              type="button"
              className="btn-ghost"
              onClick={() => void refetch()}
              disabled={isFetching}
            >
              {isFetching ? (
                <Loader2 size={14} className="animate-spin" aria-hidden="true" />
              ) : (
                <RefreshCw size={14} aria-hidden="true" />
              )}
              刷新
            </button>
          </div>
        </div>
      </section>

      {isError ? (
        <div className="panel border-rose-400/25 p-6">
          <div className="flex items-start gap-3">
            <AlertTriangle size={18} className="mt-0.5 text-rose-300" aria-hidden="true" />
            <div>
              <p className="text-sm font-medium text-mist-100">扫描列表加载失败</p>
              <p className="mt-1 text-xs text-mist-300">{apiError?.message ?? '无法连接到后端服务'}</p>
              {apiError?.requestId ? (
                <p className="mt-1 font-mono text-[10px] text-mist-500">
                  request_id: {apiError.requestId}
                </p>
              ) : null}
              <button type="button" className="btn-ghost mt-3" onClick={() => void refetch()}>
                <RefreshCw size={14} aria-hidden="true" />
                重试
              </button>
            </div>
          </div>
        </div>
      ) : null}

      {isLoading ? (
        <div className="panel divide-y divide-white/[0.05] overflow-hidden">
          {Array.from({ length: 5 }).map((_, index) => (
            <div key={index} className="flex items-center justify-between px-5 py-4">
              <div className="h-4 w-48 animate-pulse rounded bg-white/[0.06]" />
              <div className="h-4 w-24 animate-pulse rounded bg-white/[0.04]" />
            </div>
          ))}
        </div>
      ) : null}

      {!isLoading && !isError && total === 0 ? (
        <div className="panel flex flex-col items-center gap-3 px-6 py-14 text-center">
          <span className="flex h-12 w-12 items-center justify-center rounded-xl border border-white/10 bg-white/[0.04] text-signal-300">
            <ScanLine size={22} aria-hidden="true" />
          </span>
          <div>
            <p className="text-sm font-semibold text-mist-100">还没有扫描任务</p>
            <p className="mt-1 max-w-md text-xs leading-relaxed text-mist-500">
              先导入项目，然后在项目详情中点击“开始扫描”。扫描会在后台执行，可随时回到此页查看。
            </p>
          </div>
          <Link to="/projects" className="btn-primary mt-1">
            前往项目库
          </Link>
        </div>
      ) : null}

      {!isLoading && !isError && total > 0 && data ? (
        <>
          <div className="panel hidden overflow-hidden md:block">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[900px] border-collapse text-left">
                <thead>
                  <tr className="border-b border-white/[0.07] bg-white/[0.02] text-[11px] uppercase tracking-[0.12em] text-mist-500">
                    <th scope="col" className="w-[25%] px-5 py-3 font-medium">项目</th>
                    <th scope="col" className="w-[13%] px-5 py-3 font-medium">状态</th>
                    <th scope="col" className="w-[19%] px-5 py-3 font-medium">进度</th>
                    <th scope="col" className="w-[16%] px-5 py-3 font-medium">创建时间</th>
                    <th scope="col" className="w-[10%] px-5 py-3 font-medium">发现</th>
                    <th scope="col" className="w-[10%] px-5 py-3 font-medium">严重/高危</th>
                    <th scope="col" className="w-[7%] px-5 py-3 text-right font-medium">操作</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/[0.05]">
                  {data.items.map((scan) => (
                    <tr key={scan.id} className="row-hover">
                      <td className="px-5 py-4">
                        <Link
                          to={`/projects/${scan.project_id}`}
                          className="text-sm font-medium text-mist-100 transition hover:text-signal-200"
                        >
                          {scan.project_name}
                        </Link>
                        <p className="mt-0.5 font-mono text-[10px] text-mist-500">
                          {scan.id.slice(0, 8)}
                        </p>
                      </td>
                      <td className="px-5 py-4">
                        <ScanStatusBadge status={scan.status} />
                      </td>
                      <td className="px-5 py-4">
                        <Progress scan={scan} />
                      </td>
                      <td className="px-5 py-4 text-xs text-mist-300">
                        {formatDate(scan.created_at)}
                      </td>
                      <td className="px-5 py-4 font-mono text-xs tabular-nums text-mist-100">
                        {formatNumber(scan.total_findings)}
                      </td>
                      <td className="px-5 py-4">
                        <CriticalHigh scan={scan} />
                      </td>
                      <td className="px-5 py-4 text-right">
                        <Link
                          to={`/scans/${scan.id}`}
                          className="whitespace-nowrap text-xs font-medium text-signal-300 transition hover:text-signal-200"
                        >
                          详情
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="space-y-3 md:hidden">
            {data.items.map((scan) => (
              <Link key={scan.id} to={`/scans/${scan.id}`} className="panel-interactive block p-4">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <p className="text-sm font-medium text-mist-100">{scan.project_name}</p>
                    <p className="mt-0.5 font-mono text-[10px] text-mist-500">
                      {formatDate(scan.created_at)}
                    </p>
                  </div>
                  <ScanStatusBadge status={scan.status} />
                </div>
                <div className="mt-3 flex items-center justify-between border-t border-white/[0.06] pt-2">
                  <span className="font-mono text-[10px] text-mist-500">
                    发现 {scan.total_findings} · 严重/高危{' '}
                    {(scan.severity_counts.critical ?? 0) + (scan.severity_counts.high ?? 0)}
                  </span>
                  <span className="font-mono text-[10px] text-mist-500">{scan.progress}%</span>
                </div>
              </Link>
            ))}
          </div>

          <div className="flex flex-col gap-3 rounded-xl border border-white/[0.07] bg-ink-850/50 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
            <p className="font-mono text-[11px] text-mist-500">
              第 {page + 1} / {pageCount} 页 · 共 {total} 次扫描
            </p>
            <div className="flex gap-2">
              <button
                type="button"
                className="btn-ghost px-3 py-1.5 text-xs"
                disabled={page === 0}
                onClick={() => setPage((current) => Math.max(0, current - 1))}
              >
                上一页
              </button>
              <button
                type="button"
                className="btn-ghost px-3 py-1.5 text-xs"
                disabled={page + 1 >= pageCount}
                onClick={() => setPage((current) => Math.min(pageCount - 1, current + 1))}
              >
                下一页
              </button>
            </div>
          </div>
        </>
      ) : null}

      <p className="border-t border-white/[0.06] pt-4 text-[11px] leading-relaxed text-mist-500">
        Bandit 与 Ruff 只在服务器上静态解析代码，不执行项目代码、不安装依赖。Agent 仅在配置模型后调用；
        补丁必须审批后写入隔离副本，原始项目保持不变。自动补丁目前仅覆盖 Ruff F401。
      </p>
    </div>
  )
}
