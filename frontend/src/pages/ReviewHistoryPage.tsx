import { useEffect, useMemo, useState } from 'react'
import {
  AlertTriangle,
  ArrowUpRight,
  Clock3,
  FileText,
  Loader2,
  PlayCircle,
  RefreshCw,
  Search,
} from 'lucide-react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'

import { ApiError } from '../api/client'
import { downloadReport } from '../api/reports'
import { RiskDiffPanel } from '../components/RiskDiffPanel'
import { ScanStatusBadge } from '../components/ScanStatusBadge'
import { SeverityBadge } from '../components/SeverityBadge'
import { useProjects } from '../hooks/useProjects'
import { useCreateScan, useScanDiff, useScans } from '../hooks/useScans'
import { useReport } from '../hooks/useReports'
import { formatDate, formatNumber } from '../utils/format'

const STATUS_OPTIONS = [
  ['', '全部状态'],
  ['completed', '已完成'],
  ['waiting_for_approval', '待审批'],
  ['blocked', '已阻止'],
  ['failed', '失败'],
  ['running', '扫描中'],
  ['queued', '排队中'],
] as const

export default function ReviewHistoryPage() {
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const [search, setSearch] = useState('')
  const [since, setSince] = useState('')
  const [until, setUntil] = useState('')
  const [highRiskOnly, setHighRiskOnly] = useState(false)
  const [comparisonId, setComparisonId] = useState('')
  const [exporting, setExporting] = useState(false)
  const [exportError, setExportError] = useState<string | null>(null)

  const rawProject = params.get('project') ?? ''
  const rawStatus = params.get('status') ?? ''
  const projectFilter = /^[0-9a-f-]{36}$/i.test(rawProject) ? rawProject : ''
  const statusFilter = STATUS_OPTIONS.some(([value]) => value === rawStatus)
    ? rawStatus
    : ''
  const selectedScanId = params.get('scan') ?? undefined
  const projectsQuery = useProjects(50, 0)
  const scansQuery = useScans(100, 0, {
    projectId: projectFilter || undefined,
    status: statusFilter || undefined,
  })
  const selectedReport = useReport(selectedScanId)
  const selectedScan = useMemo(
    () => scansQuery.data?.items.find((item) => item.id === selectedScanId),
    [scansQuery.data?.items, selectedScanId],
  )
  const diffQuery = useScanDiff(
    selectedScanId,
    comparisonId || undefined,
  )
  const createScan = useCreateScan(selectedScan?.project_id ?? '')
  const projects = projectsQuery.data?.items ?? []
  const scans = scansQuery.data?.items ?? []
  useEffect(() => {
    if (!selectedScanId && scans[0]?.id) {
      const next = new URLSearchParams(params)
      next.set('scan', scans[0].id)
      setParams(next, { replace: true })
    }
  }, [selectedScanId, scans, params, setParams])
  const filtered = useMemo(() => {
    const term = search.trim().toLowerCase()
    return scans.filter((scan) => {
      const matchesSearch =
        !term ||
        scan.project_name.toLowerCase().includes(term) ||
        scan.current_stage.toLowerCase().includes(term)
      const matchesSince = !since || new Date(scan.created_at) >= new Date(since)
      const matchesUntil =
        !until || new Date(scan.created_at) <= new Date(`${until}T23:59:59`)
      const risk = (scan.severity_counts.critical ?? 0) + (scan.severity_counts.high ?? 0)
      return (
        matchesSearch &&
        matchesSince &&
        matchesUntil &&
        (!highRiskOnly || risk > 0)
      )
    })
  }, [scans, search, since, until, highRiskOnly])

  const updateParams = (updates: Record<string, string | null>) => {
    const next = new URLSearchParams(params)
    for (const [key, value] of Object.entries(updates)) {
      if (value) next.set(key, value)
      else next.delete(key)
    }
    setParams(next, { replace: true })
  }

  const selectScan = (scanId: string) => {
    updateParams({ scan: scanId })
    setComparisonId('')
  }

  const projectScans = selectedScan
    ? scans.filter((item) => item.project_id === selectedScan.project_id && item.id !== selectedScan.id)
    : []

  const handleDownload = async () => {
    if (!selectedScanId) return
    setExportError(null)
    setExporting(true)
    try {
      await downloadReport(selectedScanId, 'md')
    } catch (error) {
      setExportError(error instanceof Error ? error.message : '下载失败')
    } finally {
      setExporting(false)
    }
  }

  const startScan = () => {
    if (!selectedScan) return
    createScan.mutate(undefined, {
      onSuccess: (detail) =>
        navigate(`/projects/${selectedScan.project_id}?scan=${detail.id}`),
    })
  }

  return (
    <div className="space-y-4">
      <section className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <p className="eyebrow">Review History</p>
          <h1 className="mt-1 text-[26px] font-semibold tracking-tight text-mist-100">
            历史审查
          </h1>
          <p className="mt-1 text-xs leading-relaxed text-mist-400">
            每次扫描都来自真实持久化记录；报告按当前数据实时生成，不是冻结快照。
          </p>
        </div>
        <div className="flex items-center gap-2 text-[10px] text-mist-500">
          <Clock3 size={12} aria-hidden="true" />
          共 {scansQuery.data?.total ?? '—'} 次扫描
        </div>
      </section>

      <section className="panel flex flex-wrap items-center gap-2 p-3">
        <label className="flex min-w-48 flex-1 items-center gap-2 rounded-md border border-white/[0.07] bg-ink-900/60 px-2.5 py-1.5">
          <Search size={13} className="text-mist-500" aria-hidden="true" />
          <input
            className="w-full border-0 bg-transparent text-[11px] text-mist-200 outline-none placeholder:text-mist-500"
            placeholder="搜索项目或阶段…"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </label>
        <select
          className="rounded-md border border-white/[0.07] bg-ink-900 px-2 py-1.5 text-[11px] text-mist-300"
          value={projectFilter}
          onChange={(event) => updateParams({ project: event.target.value || null, scan: null })}
          aria-label="按项目筛选"
        >
          <option value="">全部项目</option>
          {projects.map((project) => (
            <option key={project.id} value={project.id}>
              {project.name}
            </option>
          ))}
        </select>
        <select
          className="rounded-md border border-white/[0.07] bg-ink-900 px-2 py-1.5 text-[11px] text-mist-300"
          value={statusFilter}
          onChange={(event) => updateParams({ status: event.target.value || null, scan: null })}
          aria-label="按扫描状态筛选"
        >
          {STATUS_OPTIONS.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
        <label className="flex items-center gap-1.5 text-[10px] text-mist-500">
          从
          <input
            type="date"
            value={since}
            onChange={(event) => setSince(event.target.value)}
            className="rounded border border-white/[0.07] bg-ink-900 px-1.5 py-1 text-[10px] text-mist-300"
          />
          到
          <input
            type="date"
            value={until}
            onChange={(event) => setUntil(event.target.value)}
            className="rounded border border-white/[0.07] bg-ink-900 px-1.5 py-1 text-[10px] text-mist-300"
          />
        </label>
        <label className="flex items-center gap-1.5 text-[10px] text-mist-500">
          <input
            type="checkbox"
            checked={highRiskOnly}
            onChange={(event) => setHighRiskOnly(event.target.checked)}
            className="accent-signal-300"
          />
          仅高风险
        </label>
        <button
          type="button"
          className="btn-ghost px-2 py-1.5 text-[10px]"
          onClick={() => void scansQuery.refetch()}
          disabled={scansQuery.isFetching}
        >
          {scansQuery.isFetching ? (
            <Loader2 size={12} className="animate-spin" />
          ) : (
            <RefreshCw size={12} />
          )}
          刷新
        </button>
      </section>

      <div className="grid min-h-[520px] gap-4 xl:grid-cols-[minmax(360px,45%)_1fr]">
        <section className="min-w-0 overflow-hidden rounded-xl border border-white/[0.07] bg-ink-850/45">
          <header className="flex items-center justify-between border-b border-white/[0.06] px-4 py-3">
            <h2 className="text-xs font-semibold text-mist-100">扫描记录</h2>
            <span className="font-mono text-[10px] text-mist-500">
              {filtered.length} / {scans.length}
            </span>
          </header>
          <div className="max-h-[620px] overflow-y-auto">
            {scansQuery.isLoading ? (
              <div className="p-4 text-xs text-mist-500">加载历史记录…</div>
            ) : null}
            {scansQuery.isError ? (
              <div className="m-4 flex items-start gap-2 rounded border border-rose-400/20 bg-rose-500/[0.04] p-3 text-[11px] text-rose-200">
                <AlertTriangle size={13} className="mt-0.5 shrink-0" />
                {scansQuery.error instanceof ApiError
                  ? scansQuery.error.message
                  : '无法加载扫描记录'}
              </div>
            ) : null}
            {!scansQuery.isLoading && !scansQuery.isError && filtered.length === 0 ? (
              <div className="px-4 py-12 text-center text-xs text-mist-500">
                当前筛选下没有扫描记录。
              </div>
            ) : null}
            {filtered.map((scan) => {
              const selected = scan.id === selectedScanId
              const critical = scan.severity_counts.critical ?? 0
              const high = scan.severity_counts.high ?? 0
              return (
                <button
                  key={scan.id}
                  type="button"
                  onClick={() => selectScan(scan.id)}
                  className={[
                    'flex w-full items-start gap-3 border-b border-white/[0.04] px-4 py-3 text-left transition last:border-0',
                    selected ? 'bg-signal-400/[0.06]' : 'hover:bg-white/[0.025]',
                  ].join(' ')}
                >
                  <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded border border-white/[0.07] text-mist-500">
                    <FileText size={13} aria-hidden="true" />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="flex flex-wrap items-center gap-1.5">
                      <span className="truncate text-[11px] font-medium text-mist-100">
                        {scan.project_name}
                      </span>
                      <ScanStatusBadge status={scan.status} />
                    </span>
                    <span className="mt-1 flex flex-wrap items-center gap-2 text-[9px] text-mist-500">
                      <span>{formatDate(scan.created_at)}</span>
                      <span>·</span>
                      <span>{formatNumber(scan.total_findings)} findings</span>
                      {critical + high > 0 ? (
                        <span className="text-rose-300">
                          {critical} critical / {high} high
                        </span>
                      ) : null}
                    </span>
                  </span>
                  <ArrowUpRight size={12} className="mt-1 shrink-0 text-mist-500" />
                </button>
              )
            })}
          </div>
        </section>

        <section className="min-w-0 overflow-hidden rounded-xl border border-white/[0.07] bg-ink-850/45">
          {!selectedScan ? (
            <div className="flex min-h-[420px] flex-col items-center justify-center px-6 text-center">
              <FileText size={24} className="text-mist-500" aria-hidden="true" />
              <p className="mt-3 text-sm text-mist-200">选择一次扫描</p>
              <p className="mt-1 text-[11px] text-mist-500">
                查看当时报告、验证结果和修复前后差异。
              </p>
            </div>
          ) : (
            <div className="max-h-[620px] overflow-y-auto p-4">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <h2 className="text-sm font-semibold text-mist-100">
                      {selectedScan.project_name}
                    </h2>
                    <ScanStatusBadge status={selectedScan.status} />
                  </div>
                  <p className="mt-1 font-mono text-[10px] text-mist-500">
                    {formatDate(selectedScan.created_at)} · {selectedScan.current_stage} · AI{' '}
                    {selectedScan.ai_status}
                  </p>
                </div>
                <div className="flex gap-1.5">
                  <button
                    type="button"
                    className="btn-ghost px-2 py-1.5 text-[10px]"
                    onClick={() => void handleDownload()}
                    disabled={exporting}
                  >
                    {exporting ? (
                      <Loader2 size={12} className="animate-spin" />
                    ) : (
                      <FileText size={12} />
                    )}
                    Markdown
                  </button>
                  <Link
                    to={`/projects/${selectedScan.project_id}?scan=${selectedScan.id}`}
                    className="btn-ghost px-2 py-1.5 text-[10px]"
                  >
                    <ArrowUpRight size={12} />
                    打开 Workspace
                  </Link>
                </div>
              </div>
              {exportError ? (
                <p className="mt-2 text-[10px] text-rose-300">{exportError}</p>
              ) : null}

              <div className="mt-4 grid grid-cols-3 gap-2">
                <HistoryMetric label="Findings" value={selectedScan.total_findings} />
                <HistoryMetric
                  label="严重/高危"
                  value={
                    (selectedScan.severity_counts.critical ?? 0) +
                    (selectedScan.severity_counts.high ?? 0)
                  }
                  tone="text-rose-300"
                />
                <HistoryMetric
                  label="状态"
                  value={selectedScan.status}
                />
              </div>

              <div className="mt-4 rounded-lg border border-white/[0.06] p-3">
                <h3 className="text-[11px] font-semibold text-mist-100">报告摘要</h3>
                {selectedReport.isLoading ? (
                  <p className="mt-2 text-[10px] text-mist-500">正在生成报告…</p>
                ) : selectedReport.data ? (
                  <div className="mt-2 space-y-2 text-[10px] leading-relaxed text-mist-400">
                    <p>{selectedReport.data.conclusion}</p>
                    <p>
                      剩余风险 {selectedReport.data.remaining_risks.length} · 未验证{' '}
                      {selectedReport.data.unverified.length} · 蓝图 v
                      {selectedReport.data.blueprint?.version ?? '—'}
                    </p>
                    <div className="max-h-40 overflow-y-auto">
                      {selectedReport.data.remaining_risks.slice(0, 6).map((risk) => (
                        <div key={`${risk.title}-${risk.location ?? ''}`} className="flex gap-2">
                          <SeverityBadge severity={risk.severity} />
                          <span className="line-clamp-1">{risk.title}</span>
                        </div>
                      ))}
                    </div>
                    {selectedReport.data.verification.length > 0 ? (
                      <div className="border-t border-white/[0.06] pt-2">
                        <p className="text-[9px] uppercase tracking-[0.1em] text-mist-500">
                          验证记录
                        </p>
                        {selectedReport.data.verification.slice(0, 4).map((item) => (
                          <p key={item.id} className="mt-1 flex justify-between gap-2">
                            <span className="truncate">{item.command_name}</span>
                            <span
                              className={
                                item.status === 'passed' ? 'text-emerald-300' : 'text-rose-300'
                              }
                            >
                              {item.status}
                            </span>
                          </p>
                        ))}
                      </div>
                    ) : null}
                  </div>
                ) : (
                  <p className="mt-2 text-[10px] text-mist-500">
                    报告不可用；可能仍在扫描或已被移除。
                  </p>
                )}
              </div>

              <div className="mt-4 rounded-lg border border-white/[0.06] p-3">
                <h3 className="text-[11px] font-semibold text-mist-100">版本对比</h3>
                <div className="mt-2 flex flex-wrap items-center gap-2">
                  <select
                    className="min-w-40 rounded border border-white/[0.07] bg-ink-900 px-2 py-1 text-[10px] text-mist-300"
                    value={comparisonId}
                    onChange={(event) => setComparisonId(event.target.value)}
                  >
                    <option value="">选择对比扫描</option>
                    {projectScans.map((scan) => (
                      <option key={scan.id} value={scan.id}>
                        {formatDate(scan.created_at)} · {scan.status}
                      </option>
                    ))}
                  </select>
                  {projectScans.length === 0 ? (
                    <span className="text-[10px] text-mist-500">暂无同项目其他扫描</span>
                  ) : null}
                </div>
                {diffQuery.isError ? (
                  <p className="mt-2 text-[10px] text-rose-300">
                    {diffQuery.error instanceof ApiError
                      ? diffQuery.error.message
                      : '版本对比失败'}
                  </p>
                ) : null}
                {diffQuery.data ? (
                  <div className="mt-3">
                    <RiskDiffPanel diff={diffQuery.data} />
                  </div>
                ) : null}
              </div>

              <div className="mt-4 flex flex-wrap gap-2">
                <button
                  type="button"
                  className="btn-primary px-2.5 py-1.5 text-[10px]"
                  onClick={startScan}
                  disabled={createScan.isPending}
                >
                  {createScan.isPending ? (
                    <Loader2 size={12} className="animate-spin" />
                  ) : (
                    <PlayCircle size={12} />
                  )}
                  发起新审查
                </button>
                <Link
                  to={`/projects/${selectedScan.project_id}?scan=${selectedScan.id}`}
                  className="btn-ghost px-2.5 py-1.5 text-[10px]"
                >
                  在 Workspace 查看
                </Link>
              </div>
            </div>
          )}
        </section>
      </div>
    </div>
  )
}

function HistoryMetric({
  label,
  value,
  tone = 'text-mist-100',
}: {
  label: string
  value: number | string
  tone?: string
}) {
  return (
    <div className="rounded border border-white/[0.05] px-2 py-2">
      <p className="text-[9px] text-mist-500">{label}</p>
      <p className={`mt-1 truncate font-mono text-xs ${tone}`}>{value}</p>
    </div>
  )
}
