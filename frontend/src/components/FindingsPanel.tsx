import { useState } from 'react'
import { AlertTriangle, Loader2, RefreshCw, Search } from 'lucide-react'

import { ApiError } from '../api/client'
import { useFindings } from '../hooks/useScans'
import type {
  FindingCategory,
  FindingStatus,
  ScanDetail,
  Severity,
} from '../types/scan'
import { formatNumber } from '../utils/format'
import { FindingRow } from './FindingRow'
import { SeverityBadge } from './SeverityBadge'

const PAGE_SIZE = 20
const SEVERITIES: Array<Severity | 'all'> = ['all', 'critical', 'high', 'medium', 'low', 'info']
const CATEGORIES: Array<FindingCategory | 'all'> = [
  'all',
  'security',
  'reliability',
  'maintainability',
  'dependency',
  'deployment',
  'architecture',
]
const STATUSES: Array<FindingStatus | 'all'> = [
  'open',
  'fixed',
  'accepted',
  'false_positive',
  'wont_fix',
  'all',
]

const CATEGORY_LABELS: Record<string, string> = {
  all: '全部类别',
  security: '安全',
  reliability: '可靠性',
  maintainability: '可维护性',
  dependency: '依赖',
  deployment: '部署',
  architecture: '架构',
}

const STATUS_LABELS: Record<string, string> = {
  open: '待处理',
  fixed: '已修复',
  accepted: '已接受',
  false_positive: '误报',
  wont_fix: '不修复',
  all: '全部状态',
}

interface FindingsPanelProps {
  scan: ScanDetail
  active: boolean
}

export function FindingsPanel({ scan, active }: FindingsPanelProps) {
  const [severity, setSeverity] = useState<Severity | 'all'>('all')
  const [category, setCategory] = useState<FindingCategory | 'all'>('all')
  const [status, setStatus] = useState<FindingStatus | 'all'>('open')
  const [page, setPage] = useState(0)

  const query = useFindings(
    scan.id,
    { severity, category, status },
    PAGE_SIZE,
    page * PAGE_SIZE,
    active,
    scan.status,
  )
  const data = query.data
  const total = data?.total ?? 0
  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE))
  const apiError = query.error instanceof ApiError ? query.error : null

  const resetPage = () => setPage(0)

  return (
    <section className="space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Search size={15} className="text-signal-300" aria-hidden="true" />
          <h2 className="text-sm font-semibold text-mist-100">风险列表</h2>
          <span className="font-mono text-[11px] text-mist-500">
            {formatNumber(scan.total_findings)} 条
          </span>
        </div>
        <button
          type="button"
          className="btn-ghost px-2.5 py-1.5 text-xs"
          onClick={() => void query.refetch()}
          disabled={query.isFetching}
        >
          {query.isFetching ? (
            <Loader2 size={13} className="animate-spin" aria-hidden="true" />
          ) : (
            <RefreshCw size={13} aria-hidden="true" />
          )}
          刷新结果
        </button>
      </header>

      <div className="panel space-y-3 p-4">
        <div className="flex flex-wrap items-center gap-1.5">
          {SEVERITIES.map((value) => {
            const selected = severity === value
            const count =
              value === 'all'
                ? scan.total_findings
                : (scan.severity_counts[value] ?? 0)
            return (
              <button
                key={value}
                type="button"
                onClick={() => {
                  setSeverity(value)
                  resetPage()
                }}
                className={`rounded-full border px-2.5 py-1 text-[11px] transition ${
                  selected
                    ? 'border-signal-400/50 bg-signal-400/10 text-signal-200'
                    : 'border-white/10 bg-white/[0.02] text-mist-300 hover:border-white/20'
                }`}
              >
                {value === 'all' ? '全部' : <SeverityBadge severity={value} />}
                <span className="ml-1.5 font-mono text-[10px] text-mist-500">{count}</span>
              </button>
            )
          })}
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label className="field-label" htmlFor="finding-category">
              类别
            </label>
            <select
              id="finding-category"
              className="field-input mt-1.5"
              value={category}
              onChange={(event) => {
                setCategory(event.target.value as FindingCategory | 'all')
                resetPage()
              }}
            >
              {CATEGORIES.map((value) => (
                <option key={value} value={value}>
                  {CATEGORY_LABELS[value]}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="field-label" htmlFor="finding-status">
              状态
            </label>
            <select
              id="finding-status"
              className="field-input mt-1.5"
              value={status}
              onChange={(event) => {
                setStatus(event.target.value as FindingStatus | 'all')
                resetPage()
              }}
            >
              {STATUSES.map((value) => (
                <option key={value} value={value}>
                  {STATUS_LABELS[value]}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {active ? (
        <p className="rounded-lg border border-signal-400/20 bg-signal-400/[0.05] px-4 py-2 text-[11px] text-signal-200">
          扫描进行中，部分分析器结果可能尚未写入；完成后页面会自动刷新。
        </p>
      ) : null}

      {query.isError ? (
        <div className="panel border-rose-400/25 p-5">
          <div className="flex items-start gap-3">
            <AlertTriangle size={17} className="mt-0.5 text-rose-300" aria-hidden="true" />
            <div>
              <p className="text-sm font-medium text-mist-100">风险列表加载失败</p>
              <p className="mt-1 text-xs text-mist-300">
                {apiError?.message ?? '无法连接到后端服务'}
              </p>
              <button type="button" className="btn-ghost mt-3" onClick={() => void query.refetch()}>
                重试
              </button>
            </div>
          </div>
        </div>
      ) : null}

      {query.isLoading ? (
        <div className="space-y-3">
          {Array.from({ length: 3 }).map((_, index) => (
            <div key={index} className="panel h-28 animate-pulse" />
          ))}
        </div>
      ) : null}

      {!query.isLoading && !query.isError && total === 0 ? (
        <div className="panel px-5 py-10 text-center">
          <p className="text-sm font-medium text-mist-100">
            {scan.status === 'failed'
              ? '扫描失败，没有可靠结果'
              : scan.status === 'completed'
                ? '未发现已执行规则覆盖范围内的问题'
                : '尚无风险结果'}
          </p>
          <p className="mx-auto mt-2 max-w-lg text-xs leading-relaxed text-mist-500">
            {scan.status === 'failed'
              ? (scan.error_summary ?? '请查看分析器状态与错误摘要。')
              : scan.status === 'completed'
                ? '这不代表项目安全：Bandit/Ruff 仅覆盖部分 Python 规则，未检查依赖漏洞、JS/TS、运行时与部署配置。'
                : '扫描完成后结果会显示在这里。'}
          </p>
        </div>
      ) : null}

      {!query.isLoading && !query.isError && total > 0 ? (
        <div className="space-y-3">
          {(data?.items ?? []).map((finding) => (
            <FindingRow key={finding.id} finding={finding} />
          ))}
        </div>
      ) : null}

      {total > PAGE_SIZE ? (
        <div className="flex items-center justify-between rounded-lg border border-white/[0.07] px-4 py-2.5">
          <p className="font-mono text-[11px] text-mist-500">
            第 {page + 1} / {pageCount} 页 · 共 {total} 条
          </p>
          <div className="flex gap-2">
            <button
              type="button"
              className="btn-ghost px-3 py-1 text-xs"
              disabled={page === 0}
              onClick={() => setPage((current) => Math.max(0, current - 1))}
            >
              上一页
            </button>
            <button
              type="button"
              className="btn-ghost px-3 py-1 text-xs"
              disabled={page + 1 >= pageCount}
              onClick={() => setPage((current) => Math.min(pageCount - 1, current + 1))}
            >
              下一页
            </button>
          </div>
        </div>
      ) : null}
    </section>
  )
}
