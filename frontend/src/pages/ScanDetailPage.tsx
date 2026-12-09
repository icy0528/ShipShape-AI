import {
  AlertTriangle,
  ArrowLeft,
  Bot,
  FileText,
  Loader2,
  PlayCircle,
  RefreshCw,
  ShieldOff,
} from 'lucide-react'
import { useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { ApiError } from '../api/client'
import { AgentRunsPanel } from '../components/AgentRunsPanel'
import { AnalyzerRunsPanel } from '../components/AnalyzerRunsPanel'
import { ApprovalCard } from '../components/ApprovalCard'
import { FindingsPanel } from '../components/FindingsPanel'
import { PatchVerificationPanel } from '../components/PatchVerificationPanel'
import { RemediationPlanPanel } from '../components/RemediationPlanPanel'
import { ScanProgressPanel } from '../components/ScanProgressPanel'
import { ScanStatusBadge } from '../components/ScanStatusBadge'
import { ScannerToolsPanel } from '../components/ScannerToolsPanel'
import { useScanEvents } from '../hooks/useScanEvents'
import {
  useCreateScan,
  useDecideApproval,
  useGeneratePlan,
  useRemediationPlan,
  useResumeScan,
  useScan,
  useScannerTools,
} from '../hooks/useScans'
import { formatDate } from '../utils/format'

const FIXED_LIMITATIONS = [
  '确定性扫描仅运行 Bandit 与 Ruff 的 Python 规则；JavaScript/TypeScript 深度扫描未覆盖。',
  '未接入依赖漏洞数据库，不检查第三方依赖版本、许可证或供应链风险。',
  '静态分析与 AI 都不执行项目代码，也不验证运行时行为、环境配置或实际可利用性。',
  'AI 推断高于 medium 的严重度/置信度会被降级，必须人工复核；模型未配置时 Agent 记为 skipped。',
  '自动补丁仅支持单行未使用导入（Ruff F401）；其他问题只生成人工建议。',
  '执行器使用隔离文件副本、固定命令和资源限制，但不是完整容器沙箱；出站网络未强制禁用。',
]

export default function ScanDetailPage() {
  const { scanId } = useParams<{ scanId: string }>()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const scanQuery = useScan(scanId)
  const scan = scanQuery.data
  const tools = useScannerTools()
  const rescan = useCreateScan(scan?.project_id ?? '')
  const planQuery = useRemediationPlan(scanId)
  const generatePlan = useGeneratePlan(scanId)
  const decide = useDecideApproval(scanId)
  const resume = useResumeScan(scanId)

  const active = scan?.status === 'queued' || scan?.status === 'running'
  const waiting = scan?.status === 'waiting_for_approval'
  const pendingApprovals =
    scan?.approvals.filter((item) => item.status === 'pending') ?? []
  const apiError = scanQuery.error instanceof ApiError ? scanQuery.error : null
  const notFound = apiError?.status === 404
  const plan = planQuery.data ?? scan?.remediation_plan ?? null

  const { connected } = useScanEvents(scanId, Boolean(active), () => {
    void queryClient.invalidateQueries({ queryKey: ['scan', scanId] })
    void queryClient.invalidateQueries({ queryKey: ['findings', scanId] })
    void queryClient.invalidateQueries({ queryKey: ['project-scans', scan?.project_id] })
  })

  const handleRescan = () => {
    if (!scan) return
    rescan.mutate(undefined, {
      onSuccess: (next) => navigate(`/scans/${next.id}`),
    })
  }

  if (scanQuery.isLoading) {
    return (
      <div className="space-y-6">
        <div className="h-4 w-24 animate-pulse rounded bg-white/[0.05]" />
        <div className="h-9 w-72 animate-pulse rounded bg-white/[0.06]" />
        <div className="panel h-64 animate-pulse" />
        <div className="panel h-40 animate-pulse" />
      </div>
    )
  }

  if (scanQuery.isError || !scan) {
    return (
      <div className="mx-auto max-w-xl">
        <Link
          to="/scans"
          className="inline-flex items-center gap-1.5 text-xs text-mist-300 transition hover:text-mist-100"
        >
          <ArrowLeft size={14} aria-hidden="true" />
          返回扫描任务
        </Link>
        <div className="panel mt-4 border-rose-400/25 p-6">
          <div className="flex items-start gap-3">
            <AlertTriangle size={18} className="mt-0.5 text-rose-300" aria-hidden="true" />
            <div>
              <h1 className="text-base font-semibold text-mist-100">
                {notFound ? '扫描不存在' : '扫描加载失败'}
              </h1>
              <p className="mt-1 text-xs leading-relaxed text-mist-300">
                {notFound
                  ? '该扫描 ID 没有对应记录，可能已被删除或链接不正确。'
                  : (apiError?.message ?? '无法连接到后端服务')}
              </p>
              {apiError?.requestId ? (
                <p className="mt-1 font-mono text-[10px] text-mist-500">
                  request_id: {apiError.requestId}
                </p>
              ) : null}
              {!notFound ? (
                <button
                  type="button"
                  className="btn-ghost mt-4"
                  onClick={() => void scanQuery.refetch()}
                >
                  <RefreshCw size={14} aria-hidden="true" />
                  重试
                </button>
              ) : null}
            </div>
          </div>
        </div>
      </div>
    )
  }

  const limitations = Array.from(
    new Set([
      ...FIXED_LIMITATIONS,
      ...scan.analyzer_runs.flatMap((run) => run.limitations),
    ]),
  )

  return (
    <div className="space-y-6">
      <div className="animate-fade-up">
        <Link
          to="/scans"
          className="inline-flex items-center gap-1.5 text-xs text-mist-300 transition hover:text-mist-100"
        >
          <ArrowLeft size={14} aria-hidden="true" />
          返回扫描任务
        </Link>

        <div className="mt-4 flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div>
            <p className="eyebrow">Scan detail / 扫描详情</p>
            <div className="mt-2 flex flex-wrap items-center gap-3">
              <h1 className="text-3xl font-semibold tracking-tight text-mist-100">
                {scan.project_name}
              </h1>
              <ScanStatusBadge status={scan.status} />
            </div>
            <p className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-mist-300">
              <Link
                to={`/projects/${scan.project_id}`}
                className="text-signal-300 transition hover:text-signal-200"
              >
                查看项目
              </Link>
              <span className="font-mono text-[11px] text-mist-500">
                scan {scan.id.slice(0, 8)}
              </span>
              <span className="text-mist-500">创建于 {formatDate(scan.created_at)}</span>
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Link
              to={`/scans/${scan.id}/report`}
              className="btn-ghost px-3 py-2 text-xs"
            >
              <FileText size={14} aria-hidden="true" />
              审查报告
            </Link>
            {waiting ? (
              <span className="inline-flex items-center gap-2 rounded-lg border border-amber-400/30 bg-amber-400/[0.07] px-3 py-2 text-xs text-amber-200">
                <ShieldOff size={14} aria-hidden="true" />
                等待人工审批
              </span>
            ) : active ? (
              <span className="inline-flex items-center gap-2 rounded-lg border border-signal-400/25 bg-signal-400/[0.06] px-3 py-2 text-xs text-signal-200">
                <Loader2 size={14} className="animate-spin" aria-hidden="true" />
                后台扫描中
              </span>
            ) : (
              <button
                type="button"
                className="btn-primary"
                onClick={handleRescan}
                disabled={rescan.isPending}
              >
                {rescan.isPending ? (
                  <Loader2 size={15} className="animate-spin" aria-hidden="true" />
                ) : (
                  <PlayCircle size={15} aria-hidden="true" />
                )}
                重新扫描
              </button>
            )}
          </div>
        </div>
      </div>

      {rescan.isError ? (
        <div className="rounded-lg border border-rose-400/25 bg-rose-500/[0.06] px-4 py-3 text-xs text-rose-200">
          无法创建扫描：
          {rescan.error instanceof ApiError
            ? rescan.error.message
            : '请稍后重试'}
        </div>
      ) : null}

      <ScanProgressPanel
        scan={scan}
        analyzerCount={scan.analyzer_runs.length}
        liveConnected={connected}
      />

      {scan.ai_status === 'disabled' ? (
        <div className="flex items-start gap-3 rounded-lg border border-white/10 bg-white/[0.02] px-4 py-3 text-xs leading-relaxed text-mist-300">
          <Bot size={16} className="mt-0.5 shrink-0 text-mist-500" aria-hidden="true" />
          <div>
            <p className="font-medium text-mist-100">AI 分析未启用</p>
            <p className="mt-1">
              未配置可用的 LLM provider/model/API Key，四个 Agent 均记录为 skipped。
              确定性扫描结果仍然有效；配置模型后重新扫描才会产生模型推断。
            </p>
          </div>
        </div>
      ) : null}

      {scan.ai_status === 'failed' ? (
        <div className="flex items-start gap-3 rounded-lg border border-rose-400/25 bg-rose-500/[0.06] px-4 py-3 text-xs leading-relaxed text-rose-200">
          <AlertTriangle size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
          <div>
            <p className="font-medium">AI 审查失败</p>
            <p className="mt-1">{scan.ai_error ?? '模型调用或输出校验失败；确定性结果仍然保留。'}</p>
          </div>
        </div>
      ) : null}

      {scan.ai_status === 'partial' ? (
        <div className="flex items-start gap-3 rounded-lg border border-amber-400/25 bg-amber-400/[0.05] px-4 py-3 text-xs leading-relaxed text-amber-200">
          <AlertTriangle size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
          <div>
            <p className="font-medium">AI 审查部分完成</p>
            <p className="mt-1">{scan.ai_error ?? '部分 Agent 失败；其余结果可用，请查看 Agent 覆盖。'}</p>
          </div>
        </div>
      ) : null}

      {scan.error_summary ? (
        <div
          className={`rounded-lg border px-4 py-3 text-xs leading-relaxed ${
            scan.status === 'failed'
              ? 'border-rose-400/25 bg-rose-500/[0.06] text-rose-200'
              : 'border-amber-400/25 bg-amber-400/[0.05] text-amber-200'
          }`}
        >
          <div className="flex items-start gap-2">
            <AlertTriangle size={14} className="mt-0.5 shrink-0" aria-hidden="true" />
            <span>{scan.error_summary}</span>
          </div>
        </div>
      ) : null}

      {scan.approvals.length > 0 ? (
        <section className="space-y-3">
          <header className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <ShieldOff size={15} className="text-amber-300" aria-hidden="true" />
              <h2 className="text-sm font-semibold text-mist-100">审批动作</h2>
              <span className="font-mono text-[11px] text-mist-500">
                {pendingApprovals.length} 项待处理
              </span>
            </div>
            <Link to="/approvals" className="text-[11px] text-signal-300 hover:text-signal-200">
              打开审批中心
            </Link>
          </header>

          {scan.approvals.map((approval) => (
            <ApprovalCard
              key={approval.id}
              approval={approval}
              busy={decide.isPending}
              onDecision={(approvalId, decision) =>
                decide.mutate({ approvalId, decision })
              }
            />
          ))}

          {decide.isError ? (
            <p className="rounded-lg border border-rose-400/25 bg-rose-500/[0.06] px-4 py-3 text-xs text-rose-200">
              审批提交失败：
              {decide.error instanceof ApiError ? decide.error.message : '请稍后重试'}
            </p>
          ) : null}

          {waiting ? (
            <div className="panel flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between">
              <p className="text-xs leading-relaxed text-mist-300">
                {pendingApprovals.length > 0
                  ? '仍有待审批动作。全部批准或拒绝后，必须手动恢复工作流；系统不会自动执行。'
                  : '所有审批已处理。恢复后，只有已批准的补丁会写入隔离副本并运行验证。'}
              </p>
              <button
                type="button"
                className="btn-primary shrink-0"
                onClick={() => resume.mutate()}
                disabled={pendingApprovals.length > 0 || resume.isPending}
              >
                {resume.isPending ? (
                  <Loader2 size={15} className="animate-spin" aria-hidden="true" />
                ) : (
                  <PlayCircle size={15} aria-hidden="true" />
                )}
                恢复工作流
              </button>
            </div>
          ) : null}

          {resume.isError ? (
            <p className="rounded-lg border border-rose-400/25 bg-rose-500/[0.06] px-4 py-3 text-xs text-rose-200">
              恢复失败：
              {resume.error instanceof ApiError ? resume.error.message : '请稍后重试'}
            </p>
          ) : null}
        </section>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-12">
        <div className="space-y-6 lg:col-span-8">
          <AgentRunsPanel runs={scan.agent_runs} />
          <AnalyzerRunsPanel runs={scan.analyzer_runs} />
          <RemediationPlanPanel
            plan={plan}
            loading={planQuery.isLoading && !plan}
            regenerating={generatePlan.isPending}
            onRegenerate={() => generatePlan.mutate()}
            error={
              generatePlan.isError
                ? generatePlan.error instanceof ApiError
                  ? generatePlan.error.message
                  : '无法生成修复计划'
                : null
            }
          />
          <PatchVerificationPanel
            patches={scan.patches}
            verification={scan.verification}
          />
          <FindingsPanel scan={scan} active={active} />
        </div>

        <aside className="space-y-4 lg:col-span-4">
          <ScannerToolsPanel
            tools={tools.data?.tools ?? []}
            loading={tools.isLoading}
          />

          <section className="rounded-xl border border-amber-400/20 bg-amber-400/[0.05] p-5">
            <div className="flex items-center gap-2 text-amber-200">
              <ShieldOff size={15} aria-hidden="true" />
              <h2 className="text-sm font-semibold">能力限制</h2>
            </div>
            <ul className="mt-3 space-y-2">
              {limitations.map((limitation) => (
                <li key={limitation} className="flex gap-2 text-[11px] leading-relaxed text-mist-300">
                  <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-amber-400/70" />
                  {limitation}
                </li>
              ))}
            </ul>
          </section>

          <p className="rounded-lg border border-white/[0.06] bg-white/[0.015] px-4 py-3 text-[10px] leading-relaxed text-mist-500">
            扫描在后台 worker 中执行，不阻塞 HTTP 请求。状态轮询仅在进行中启用，终态后停止。
          </p>
        </aside>
      </div>
    </div>
  )
}
