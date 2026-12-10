import { useState } from 'react'
import {
  AlertTriangle,
  ArrowDownToLine,
  CheckCircle2,
  FileText,
  Loader2,
  PlayCircle,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Wrench,
} from 'lucide-react'

import { ApiError } from '../api/client'
import { downloadReport, type ReportDownloadFormat } from '../api/reports'
import type { ProjectDetail } from '../types/project'
import type { ReportData, RiskDiff } from '../types/report'
import type {
  ApprovalDecision,
  Finding,
  FindingCategory,
  FindingFilters,
  ScanDetail,
  ScanSummary,
  Severity,
} from '../types/scan'
import {
  useDecideApproval,
  useFindings,
  useGeneratePlan,
  useRemediationPlan,
  useResumeScan,
} from '../hooks/useScans'
import { formatDate, formatNumber } from '../utils/format'
import { ApprovalCard } from './ApprovalCard'
import { ArchitectureRulesPanel } from './ArchitectureRulesPanel'
import { BlueprintPanel } from './BlueprintPanel'
import { DependencyPanel } from './DependencyPanel'
import { FindingDetail } from './FindingDetail'
import { FindingList } from './FindingList'
import { PatchVerificationPanel } from './PatchVerificationPanel'
import { RemediationPlanPanel } from './RemediationPlanPanel'
import { RiskDiffPanel } from './RiskDiffPanel'
import { ScanStatusBadge } from './ScanStatusBadge'
import { StructurePanel } from './StructurePanel'
import { StructureTriagePanel } from './StructureTriagePanel'

export type ReviewTab =
  | 'overview'
  | 'findings'
  | 'remediation'
  | 'architecture'
  | 'dependencies'
  | 'report'

const TABS: Array<{ id: ReviewTab; label: string }> = [
  { id: 'overview', label: '概览' },
  { id: 'findings', label: '问题' },
  { id: 'remediation', label: '修复' },
  { id: 'architecture', label: '架构' },
  { id: 'dependencies', label: '依赖' },
  { id: 'report', label: '报告' },
]

const CATEGORY_LABELS: Record<string, string> = {
  security: '安全',
  reliability: '可靠性',
  maintainability: '可维护性',
  dependency: '依赖',
  deployment: '部署',
  architecture: '架构',
}

const SEVERITIES: Array<Severity | 'all'> = ['all', 'critical', 'high', 'medium', 'low', 'info']
const CATEGORIES: Array<FindingCategory | 'all'> = [
  'all',
  'security',
  'dependency',
  'reliability',
  'architecture',
  'deployment',
  'maintainability',
]

function metricTone(value: number, severity: 'critical' | 'high' = 'high'): string {
  return value > 0 && severity === 'critical' ? 'text-rose-300' : value > 0 ? 'text-amber-300' : 'text-mist-100'
}

function Metric({
  label,
  value,
  hint,
  tone = 'text-mist-100',
}: {
  label: string
  value: number | string
  hint: string
  tone?: string
}) {
  return (
    <div className="rounded-lg border border-white/[0.06] bg-ink-900/35 px-3 py-3">
      <p className="text-[10px] uppercase tracking-[0.12em] text-mist-500">{label}</p>
      <p className={`mt-1 font-mono text-xl font-semibold ${tone}`}>{value}</p>
      <p className="mt-0.5 text-[9px] leading-snug text-mist-500">{hint}</p>
    </div>
  )
}

interface ReviewPanelProps {
  project: ProjectDetail
  scans: ScanSummary[]
  scan: ScanDetail | undefined
  report: ReportData | undefined
  reportError?: string | null
  tab: ReviewTab
  onTabChange: (tab: ReviewTab) => void
  selectedFindingId: string | null
  onSelectFinding: (finding: Finding) => void
  onAskFinding: (finding: Finding) => void
  onRescan: () => void
  rescanPending: boolean
  onSelectScan: (scanId: string) => void
}

export function ReviewPanel({
  project,
  scans,
  scan,
  report,
  reportError,
  tab,
  onTabChange,
  selectedFindingId,
  onSelectFinding,
  onAskFinding,
  onRescan,
  rescanPending,
  onSelectScan,
}: ReviewPanelProps) {
  const [severity, setSeverity] = useState<Severity | 'all'>('all')
  const [category, setCategory] = useState<FindingCategory | 'all'>('all')
  const [downloading, setDownloading] = useState<ReportDownloadFormat | null>(null)
  const [downloadError, setDownloadError] = useState<string | null>(null)
  const filters: FindingFilters = { severity, category, status: 'all' }
  const findingsQuery = useFindings(
    scan?.id,
    filters,
    60,
    0,
    scan?.status === 'queued' || scan?.status === 'running',
    scan?.status,
  )
  const planQuery = useRemediationPlan(scan?.id)
  const generatePlan = useGeneratePlan(scan?.id)
  const decide = useDecideApproval(scan?.id)
  const resume = useResumeScan(scan?.id)

  const findings = findingsQuery.data?.items ?? []
  const structureFindings = findings.filter(
    (item) => item.source_tool === 'structure',
  )
  const selectedFinding =
    findings.find((item) => item.id === selectedFindingId) ??
    report?.findings.find((item) => item.id === selectedFindingId) ??
    null
  const plan = planQuery.data ?? scan?.remediation_plan ?? null
  const pending = scan?.approvals.filter((item) => item.status === 'pending') ?? []
  const severityCounts = scan?.severity_counts ?? report?.severity_counts ?? {}
  const criticalHigh = (severityCounts.critical ?? 0) + (severityCounts.high ?? 0)
  const active = scan?.status === 'queued' || scan?.status === 'running'
  const waiting = scan?.status === 'waiting_for_approval'
  const findingsError =
    findingsQuery.error instanceof ApiError ? findingsQuery.error.message : null

  const handleDownload = async (format: ReportDownloadFormat) => {
    if (!scan?.id) return
    setDownloadError(null)
    setDownloading(format)
    try {
      await downloadReport(scan.id, format)
    } catch (error) {
      setDownloadError(error instanceof Error ? error.message : '下载失败')
    } finally {
      setDownloading(null)
    }
  }

  return (
    <section className="min-w-0 overflow-hidden rounded-xl border border-white/[0.07] bg-ink-850/45">
      <header className="border-b border-white/[0.06] px-4 py-3 sm:px-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="truncate text-lg font-semibold tracking-tight text-mist-100">
                {project.name}
              </h1>
              {scan ? <ScanStatusBadge status={scan.status} /> : null}
            </div>
            <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-[10px] text-mist-500">
              <span>{project.profile.primary_language || 'unknown'}</span>
              <span>{project.top_technologies.slice(0, 3).join(' · ') || '未识别技术栈'}</span>
              {scan ? <span>审查 {formatDate(scan.created_at)}</span> : <span>尚未审查</span>}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <select
              className="max-w-52 rounded-md border border-white/10 bg-ink-900 px-2 py-1.5 text-[10px] text-mist-300 outline-none"
              value={scan?.id ?? ''}
              onChange={(event) => onSelectScan(event.target.value)}
              aria-label="选择扫描版本"
            >
              <option value="">选择扫描</option>
              {scans.map((item) => (
                <option key={item.id} value={item.id}>
                  {formatDate(item.created_at)} · {item.status}
                </option>
              ))}
            </select>
            <button
              type="button"
              className="btn-ghost px-2.5 py-1.5 text-[10px]"
              onClick={onRescan}
              disabled={rescanPending || active}
            >
              {rescanPending ? (
                <Loader2 size={12} className="animate-spin" aria-hidden="true" />
              ) : (
                <RefreshCw size={12} aria-hidden="true" />
              )}
              重新扫描
            </button>
          </div>
        </div>

        <nav className="mt-4 flex gap-1 overflow-x-auto" aria-label="Workspace 面板">
          {TABS.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => onTabChange(item.id)}
              className={[
                'shrink-0 rounded-md px-2.5 py-1.5 text-[11px] transition',
                tab === item.id
                  ? 'bg-white/[0.08] text-mist-100'
                  : 'text-mist-500 hover:bg-white/[0.04] hover:text-mist-300',
              ].join(' ')}
            >
              {item.label}
            </button>
          ))}
        </nav>
      </header>

      <div className="max-h-[calc(100vh-190px)] overflow-y-auto p-4 sm:p-5">
        {!scan ? (
          <div className="flex min-h-72 flex-col items-center justify-center rounded-lg border border-dashed border-white/10 px-6 py-12 text-center">
            <ShieldCheck size={24} className="text-signal-300" aria-hidden="true" />
            <p className="mt-3 text-sm font-medium text-mist-100">还没有审查记录</p>
            <p className="mt-1 max-w-md text-xs leading-relaxed text-mist-500">
              发起一次扫描后，右侧会展示真实风险、证据、修复计划和验证结果。
            </p>
            <button type="button" className="btn-primary mt-4" onClick={onRescan}>
              <PlayCircle size={14} aria-hidden="true" />
              开始审查
            </button>
          </div>
        ) : null}

        {scan && active ? (
          <div className="mb-4 flex items-center gap-2 rounded-lg border border-signal-400/20 bg-signal-400/[0.04] px-3 py-2 text-[11px] text-signal-200">
            <Loader2 size={13} className="animate-spin" aria-hidden="true" />
            扫描进行中：{scan.current_stage} · {scan.progress}%
          </div>
        ) : null}

        {scan && waiting ? (
          <div className="mb-4 flex items-start gap-2 rounded-lg border border-amber-400/25 bg-amber-400/[0.05] px-3 py-2 text-[11px] leading-relaxed text-amber-200">
            <ShieldAlert size={13} className="mt-0.5 shrink-0" aria-hidden="true" />
            工作流被审批阻断。处理待审批动作后才能恢复执行。
          </div>
        ) : null}

        {tab === 'overview' && scan ? (
          <OverviewTab
            scan={scan}
            report={report}
            criticalHigh={criticalHigh}
            findings={findings}
            onSelectFinding={(finding) => {
              onSelectFinding(finding)
              onTabChange('findings')
            }}
          />
        ) : null}

        {tab === 'findings' && scan ? (
          <div>
            <div className="mb-3 flex flex-wrap gap-1.5">
              {SEVERITIES.map((item) => (
                <button
                  key={item}
                  type="button"
                  onClick={() => setSeverity(item)}
                  className={[
                    'rounded border px-2 py-1 text-[10px]',
                    severity === item
                      ? 'border-signal-400/40 bg-signal-400/[0.08] text-signal-200'
                      : 'border-white/[0.07] text-mist-500 hover:text-mist-300',
                  ].join(' ')}
                >
                  {item === 'all' ? '全部严重度' : item}
                </button>
              ))}
              <select
                value={category}
                onChange={(event) => setCategory(event.target.value as FindingCategory | 'all')}
                className="rounded border border-white/[0.07] bg-ink-900 px-2 py-1 text-[10px] text-mist-400"
                aria-label="按类别筛选"
              >
                {CATEGORIES.map((item) => (
                  <option key={item} value={item}>
                    {item === 'all' ? '全部类别' : CATEGORY_LABELS[item] ?? item}
                  </option>
                ))}
              </select>
            </div>
            <div className="grid gap-4 xl:grid-cols-[minmax(240px,42%)_1fr]">
              <FindingList
                findings={findings}
                selectedId={selectedFindingId}
                onSelect={onSelectFinding}
                total={findingsQuery.data?.total ?? 0}
                loading={findingsQuery.isLoading}
                error={findingsError}
              />
              {selectedFinding ? (
                <FindingDetail finding={selectedFinding} onAsk={onAskFinding} />
              ) : (
                <div className="flex min-h-52 items-center justify-center rounded-xl border border-dashed border-white/10 px-4 text-center text-xs text-mist-500">
                  从左侧选择一条 Finding，查看证据、影响和修复建议。
                </div>
              )}
            </div>
          </div>
        ) : null}

        {tab === 'remediation' && scan ? (
          <div className="space-y-4">
            <RemediationPlanPanel
              plan={plan}
              loading={planQuery.isLoading}
              regenerating={generatePlan.isPending}
              onRegenerate={() => generatePlan.mutate()}
              error={
                generatePlan.error instanceof ApiError
                  ? generatePlan.error.message
                  : planQuery.error instanceof ApiError
                    ? planQuery.error.message
                    : null
              }
            />
            {scan.approvals.length > 0 ? (
              <div className="space-y-2">
                <div className="flex items-center gap-2">
                  <Wrench size={14} className="text-signal-300" aria-hidden="true" />
                  <h2 className="text-xs font-semibold text-mist-100">审批动作</h2>
                  <span className="font-mono text-[10px] text-mist-500">
                    {pending.length} 待处理
                  </span>
                </div>
                {scan.approvals.map((approval) => (
                  <ApprovalCard
                    key={approval.id}
                    approval={approval}
                    busy={decide.isPending}
                    onDecision={(approvalId: string, decision: ApprovalDecision) =>
                      decide.mutate({ approvalId, decision })
                    }
                  />
                ))}
              </div>
            ) : null}
            {waiting ? (
              <div className="flex flex-col gap-2 rounded-lg border border-amber-400/20 bg-amber-400/[0.04] p-3 sm:flex-row sm:items-center sm:justify-between">
                <p className="text-[11px] leading-relaxed text-mist-300">
                  {pending.length > 0
                    ? '仍有待审批动作，工作流不会自动执行。'
                    : '审批已完成，恢复工作流后才会在隔离副本中执行。'}
                </p>
                <button
                  type="button"
                  className="btn-primary shrink-0 px-3 py-1.5 text-[11px]"
                  onClick={() => resume.mutate()}
                  disabled={pending.length > 0 || resume.isPending}
                >
                  {resume.isPending ? (
                    <Loader2 size={13} className="animate-spin" aria-hidden="true" />
                  ) : (
                    <PlayCircle size={13} aria-hidden="true" />
                  )}
                  恢复工作流
                </button>
              </div>
            ) : null}
            {resume.error instanceof ApiError ? (
              <p className="text-[11px] text-rose-300">{resume.error.message}</p>
            ) : null}
            <PatchVerificationPanel patches={scan.patches} verification={scan.verification} />
          </div>
        ) : null}

        {tab === 'dependencies' && scan ? (
          <DependencyPanel
            profile={scan.dependency_profile ?? null}
            onDownloadSbom={() => {
              void handleDownload('sbom')
            }}
            downloading={downloading === 'sbom'}
            error={downloadError}
          />
        ) : null}

        {tab === 'architecture' && scan ? (
          <div className="space-y-4">
            <ArchitectureRulesPanel
              projectId={project.id}
              inferredLayers={Object.keys(scan.structure_profile?.layers ?? {})}
            />
            <StructurePanel
              profile={scan.structure_profile ?? null}
              findings={structureFindings}
              onSelectFinding={(finding) => {
                onSelectFinding(finding)
                onTabChange('findings')
              }}
              onOpenFindings={() => onTabChange('findings')}
            />
            <StructureTriagePanel
              triage={scan.structure_triage}
              findings={structureFindings}
              onSelectFinding={(finding) => {
                onSelectFinding(finding)
                onTabChange('findings')
              }}
            />
            {report?.blueprint ? (
              <BlueprintPanel blueprint={report.blueprint} />
            ) : (
              <EmptyText text="架构蓝图尚未生成；完成扫描后可从报告 API 获取。" />
            )}
            {report?.diff ? <RiskDiffPanel diff={report.diff} /> : null}
            <div className="rounded-lg border border-white/[0.06] p-4">
              <div className="flex items-center gap-2">
                <Sparkles size={14} className="text-signal-300" aria-hidden="true" />
                <h2 className="text-xs font-semibold text-mist-100">审查限制</h2>
              </div>
              <ul className="mt-2 space-y-1 text-[10px] leading-relaxed text-mist-500">
                {(report?.limitations ?? [
                  '当前报告尚未生成；请确认扫描已完成。',
                ]).map((item) => (
                  <li key={item}>· {item}</li>
                ))}
              </ul>
            </div>
          </div>
        ) : null}

        {tab === 'report' && scan ? (
          <ReportTab
            report={report}
            error={reportError}
            loading={!report && !reportError}
            downloading={downloading}
            downloadError={downloadError}
            onDownload={(format) => void handleDownload(format)}
          />
        ) : null}
      </div>
    </section>
  )
}

function OverviewTab({
  scan,
  report,
  criticalHigh,
  findings,
  onSelectFinding,
}: {
  scan: ScanDetail
  report: ReportData | undefined
  criticalHigh: number
  findings: Finding[]
  onSelectFinding: (finding: Finding) => void
}) {
  const counts = scan.severity_counts
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <Metric label="开放/总数" value={formatNumber(scan.total_findings)} hint="当前扫描 Finding" />
        <Metric
          label="严重 / 高危"
          value={criticalHigh}
          hint="仍需人工确认"
          tone={metricTone(criticalHigh)}
        />
        <Metric
          label="待审批"
          value={scan.approvals.filter((item) => item.status === 'pending').length}
          hint="不会自动执行"
          tone={scan.approvals.some((item) => item.status === 'pending') ? 'text-amber-300' : 'text-mist-100'}
        />
        <Metric
          label="已验证补丁"
          value={scan.patches.filter((item) => item.verification_status === 'verified').length}
          hint="compileall / pytest / 复扫"
          tone="text-emerald-300"
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-lg border border-white/[0.06] p-4">
          <h2 className="text-xs font-semibold text-mist-100">风险概览</h2>
          <div className="mt-3 grid grid-cols-5 gap-1.5 text-center">
            {(['critical', 'high', 'medium', 'low', 'info'] as const).map((item) => (
              <div key={item} className="rounded border border-white/[0.05] px-1 py-2">
                <p className="font-mono text-sm text-mist-100">{counts[item] ?? 0}</p>
                <p className="mt-0.5 text-[9px] text-mist-500">{item}</p>
              </div>
            ))}
          </div>
          <div className="mt-3 space-y-1 text-[10px] leading-relaxed text-mist-500">
            <p>AI：{scan.ai_status} · 分析器 {scan.analyzer_runs.length} 个</p>
            {scan.error_summary ? <p className="text-rose-300">{scan.error_summary}</p> : null}
          </div>
        </div>

        <div className="rounded-lg border border-white/[0.06] p-4">
          <div className="flex items-center gap-2">
            <ShieldAlert size={14} className="text-rose-300" aria-hidden="true" />
            <h2 className="text-xs font-semibold text-mist-100">优先 Finding</h2>
          </div>
          <div className="mt-2 space-y-1.5">
            {findings.slice(0, 4).map((finding) => (
              <button
                key={finding.id}
                type="button"
                onClick={() => onSelectFinding(finding)}
                className="flex w-full items-center gap-2 rounded border border-white/[0.05] px-2 py-1.5 text-left hover:border-white/15"
              >
                <span className="font-mono text-[9px] text-mist-500">{finding.severity}</span>
                <span className="line-clamp-1 text-[10px] text-mist-300">{finding.title}</span>
              </button>
            ))}
            {findings.length === 0 ? <EmptyText text="暂无 Finding。0 条不代表安全。" /> : null}
          </div>
        </div>
      </div>

      {report?.remaining_risks.length ? (
        <div className="rounded-lg border border-rose-400/15 bg-rose-500/[0.025] p-4">
          <h2 className="text-xs font-semibold text-rose-200">剩余风险</h2>
          <ul className="mt-2 space-y-1.5 text-[10px] leading-relaxed text-mist-400">
            {report.remaining_risks.slice(0, 5).map((item) => (
              <li key={`${item.title}-${item.location ?? ''}`}>
                · [{item.severity}] {item.title}
                {item.location ? ` · ${item.location}` : ''}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  )
}

function ReportTab({
  report,
  error,
  loading,
  downloading,
  downloadError,
  onDownload,
}: {
  report: ReportData | undefined
  error?: string | null
  loading: boolean
  downloading: ReportDownloadFormat | null
  downloadError: string | null
  onDownload: (format: ReportDownloadFormat) => void
}) {
  if (error) {
    return (
      <p className="rounded-lg border border-rose-400/20 bg-rose-500/[0.04] px-4 py-4 text-[11px] text-rose-200">
        报告加载失败：{error}
      </p>
    )
  }
  if (loading || !report) {
    return <EmptyText text="报告正在根据当前扫描数据生成…" />
  }
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-mist-100">审查报告</h2>
          <p className="mt-0.5 text-[10px] text-mist-500">
            按当前持久化扫描数据实时生成，不是冻结快照。
          </p>
        </div>
        <div className="flex flex-wrap gap-1.5">
          <button type="button" className="btn-ghost px-2.5 py-1.5 text-[10px]"
            onClick={() => onDownload('sarif')} disabled={Boolean(downloading)}>
            {downloading === 'sarif' ? <Loader2 size={12} className="animate-spin" /> : <FileText size={12} />}
            SARIF
          </button>
          <button type="button" className="btn-primary px-2.5 py-1.5 text-[10px]"
            onClick={() => onDownload('patch')}
            disabled={Boolean(downloading) || report.scan.status !== 'completed' ||
              report.patches.length === 0 || report.patches.some((p) =>
                p.execution_status !== 'applied' || p.verification_status !== 'verified')}
            title="审批、测试与复扫通过后，可下载补丁并用 git apply 应用">
            {downloading === 'patch' ? <Loader2 size={12} className="animate-spin" /> : <ArrowDownToLine size={12} />}
            下载修复补丁
          </button>
          <button
            type="button"
            className="btn-ghost px-2.5 py-1.5 text-[10px]"
            onClick={() => onDownload('md')}
            disabled={Boolean(downloading)}
          >
            {downloading === 'md' ? (
              <Loader2 size={12} className="animate-spin" />
            ) : (
              <ArrowDownToLine size={12} />
            )}
            Markdown
          </button>
          <button
            type="button"
            className="btn-ghost px-2.5 py-1.5 text-[10px]"
            onClick={() => onDownload('json')}
            disabled={Boolean(downloading)}
          >
            {downloading === 'json' ? (
              <Loader2 size={12} className="animate-spin" />
            ) : (
              <FileText size={12} />
            )}
            JSON
          </button>
        </div>
      </div>
      {downloadError ? (
        <p className="text-[11px] text-rose-300">{downloadError}</p>
      ) : null}
      <div className="rounded-lg border border-signal-400/15 bg-signal-400/[0.03] px-3 py-2 text-[10px] leading-relaxed text-mist-300">
        <span className="font-medium text-mist-100">结论边界：</span>
        {report.conclusion}
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="rounded-lg border border-white/[0.06] p-4">
          <h3 className="text-xs font-semibold text-mist-100">剩余风险</h3>
          <ul className="mt-2 space-y-1.5 text-[10px] leading-relaxed text-mist-400">
            {report.remaining_risks.length === 0 ? (
              <li>未记录开放风险；这不代表安全。</li>
            ) : (
              report.remaining_risks.map((item) => (
                <li key={`${item.title}-${item.location ?? ''}`}>
                  [{item.severity}] {item.title}
                </li>
              ))
            )}
          </ul>
        </div>
        <div className="rounded-lg border border-white/[0.06] p-4">
          <h3 className="text-xs font-semibold text-mist-100">未验证项</h3>
          <ul className="mt-2 space-y-1.5 text-[10px] leading-relaxed text-mist-400">
            {report.unverified.length === 0 ? (
              <li>没有记录未验证项；仍需检查覆盖范围。</li>
            ) : (
              report.unverified.map((item) => (
                <li key={`${item.area}-${item.detail.slice(0, 20)}`}>
                  {item.area}：{item.detail}
                </li>
              ))
            )}
          </ul>
        </div>
      </div>
      <div className="flex flex-wrap gap-3 text-[10px] text-mist-500">
        <span className="inline-flex items-center gap-1">
          <CheckCircle2 size={11} className="text-emerald-300" />
          {report.patches.filter((item) => item.verification_status === 'verified').length} 个已验证补丁
        </span>
        <span className="inline-flex items-center gap-1">
          <AlertTriangle size={11} className="text-amber-300" />
          {report.unverified.length} 个未验证项
        </span>
        <span>蓝图 v{report.blueprint?.version ?? '—'}</span>
      </div>
    </div>
  )
}

function EmptyText({ text }: { text: string }) {
  return (
    <p className="rounded-lg border border-dashed border-white/10 px-4 py-6 text-center text-[11px] text-mist-500">
      {text}
    </p>
  )
}
