import {
  AlertTriangle,
  ArrowLeft,
  Boxes,
  CheckCircle2,
  FileText,
  HardDrive,
  Languages,
  Loader2,
  PlayCircle,
  RefreshCw,
  ScanLine,
  ShieldOff,
} from 'lucide-react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { ApiError } from '../api/client'
import { InfoPanel } from '../components/InfoPanel'
import { ScanStatusBadge } from '../components/ScanStatusBadge'
import { StatusBadge } from '../components/StatusBadge'
import { TechnologyGroup } from '../components/TechnologyGroup'
import { useProject } from '../hooks/useProjects'
import { useCreateScan, useProjectScans } from '../hooks/useScans'
import { formatBytes, formatDate, formatNumber } from '../utils/format'

const ANALYZER_LABELS: Record<string, string> = {
  file_inventory: '文件清单与体积统计',
  stack_detection: '技术栈识别与证据采集',
}

export default function ProjectDetailPage() {
  const { projectId } = useParams<{ projectId: string }>()
  const navigate = useNavigate()
  const { data: project, isLoading, isError, error, refetch, isFetching } =
    useProject(projectId)
  const scans = useProjectScans(projectId, 5)
  const createScan = useCreateScan(projectId ?? '')

  const apiError = error instanceof ApiError ? error : null
  const notFound = apiError?.status === 404

  const startScan = () => {
    if (!project) return
    if (
      project.latest_scan &&
      ['queued', 'running', 'waiting_for_approval'].includes(
        project.latest_scan.status,
      )
    ) {
      navigate(`/scans/${project.latest_scan.id}`)
      return
    }
    createScan.mutate(undefined, {
      onSuccess: (scan) => navigate(`/scans/${scan.id}`),
    })
  }

  if (isLoading) {
    return (
      <div className="space-y-6">
        <div className="h-4 w-24 animate-pulse rounded bg-white/[0.05]" />
        <div className="h-9 w-72 animate-pulse rounded bg-white/[0.06]" />
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {Array.from({ length: 4 }).map((_, index) => (
            <div key={index} className="panel h-24 animate-pulse" />
          ))}
        </div>
        <div className="panel h-64 animate-pulse" />
      </div>
    )
  }

  if (isError || !project) {
    return (
      <div className="mx-auto max-w-xl">
        <Link
          to="/projects"
          className="inline-flex items-center gap-1.5 text-xs text-mist-300 transition hover:text-mist-100"
        >
          <ArrowLeft size={14} aria-hidden="true" />
          返回项目库
        </Link>
        <div className="panel mt-4 border-rose-400/25 p-6">
          <div className="flex items-start gap-3">
            <AlertTriangle size={18} className="mt-0.5 text-rose-300" aria-hidden="true" />
            <div>
              <h1 className="text-base font-semibold text-mist-100">
                {notFound ? '项目不存在' : '项目加载失败'}
              </h1>
              <p className="mt-1 text-xs leading-relaxed text-mist-300">
                {notFound
                  ? '该 ID 没有对应的项目，可能已被删除或链接不正确。'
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
                  onClick={() => void refetch()}
                  disabled={isFetching}
                >
                  {isFetching ? (
                    <Loader2 size={14} className="animate-spin" aria-hidden="true" />
                  ) : (
                    <RefreshCw size={14} aria-hidden="true" />
                  )}
                  重试
                </button>
              ) : null}
            </div>
          </div>
        </div>
      </div>
    )
  }

  const profile = project.profile
  const technologyCount = [
    profile.languages,
    profile.frameworks,
    profile.package_managers,
    profile.databases,
    profile.caches,
    profile.deployment,
  ].reduce((total, group) => total + group.length, 0)

  const latestScan = project.latest_scan
  const criticalHigh = latestScan
    ? (latestScan.severity_counts.critical ?? 0) +
      (latestScan.severity_counts.high ?? 0)
    : 0
  const activeScan =
    latestScan?.status === 'queued' ||
    latestScan?.status === 'running' ||
    latestScan?.status === 'waiting_for_approval'

  const groups = [
    {
      key: 'languages',
      title: '语言',
      hint: '源文件扩展名、清单与配置证据',
      items: profile.languages,
      empty: '未发现可识别的语言证据。',
    },
    {
      key: 'frameworks',
      title: '框架与运行时',
      hint: '依赖声明优先，源码特征仅作低置信度补充',
      items: profile.frameworks,
      empty: '未发现框架依赖或入口证据。',
    },
    {
      key: 'managers',
      title: '依赖管理',
      hint: '锁文件与清单文件',
      items: profile.package_managers,
      empty: '未发现依赖清单或锁文件。',
    },
    {
      key: 'databases',
      title: '数据库',
      hint: '驱动依赖与 Compose 镜像线索',
      items: profile.databases,
      empty: '未发现数据库驱动或服务配置。',
    },
    {
      key: 'caches',
      title: '缓存',
      hint: '客户端依赖与 Compose 服务',
      items: profile.caches,
      empty: '未发现缓存依赖或服务配置。',
    },
    {
      key: 'deployment',
      title: '部署',
      hint: '仅表示配置存在，不代表已正确部署',
      items: profile.deployment,
      empty: '未发现容器、反向代理或部署配置。',
    },
  ]

  const statCards = [
    { label: '文件数', value: formatNumber(project.file_count), icon: FileText },
    { label: '解压体积', value: formatBytes(project.total_bytes), icon: HardDrive },
    { label: '主语言', value: profile.primary_language ?? '未识别', icon: Languages },
    { label: '技术栈项', value: `${technologyCount} 项`, icon: Boxes },
  ]

  return (
    <div className="space-y-6">
      <div className="animate-fade-up">
        <Link
          to="/projects"
          className="inline-flex items-center gap-1.5 text-xs text-mist-300 transition hover:text-mist-100"
        >
          <ArrowLeft size={14} aria-hidden="true" />
          返回项目库
        </Link>

        <div className="mt-4 flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div>
            <p className="eyebrow">Project detail / 项目详情</p>
            <div className="mt-2 flex flex-wrap items-center gap-3">
              <h1 className="text-3xl font-semibold tracking-tight text-mist-100">
                {project.name}
              </h1>
              <StatusBadge status="ok" label="已导入" />
            </div>
            <p className="mt-2 max-w-2xl text-sm leading-relaxed text-mist-300">
              {project.description ?? '没有项目描述'}
            </p>
            <p className="mt-2 font-mono text-[11px] text-mist-500">
              导入于 {formatDate(project.created_at)} · 来源 {project.source_type}
            </p>
          </div>
          {latestScan ? (
            <Link
              to={`/scans/${latestScan.id}`}
              className="flex flex-wrap items-center gap-2 rounded-lg border border-white/10 bg-white/[0.03] px-3 py-2 text-[11px] text-mist-300 transition hover:border-signal-400/30"
            >
              <ScanStatusBadge status={latestScan.status} />
              <span>
                {latestScan.total_findings} 条发现 · 严重/高危{' '}
                <span className={criticalHigh > 0 ? 'text-rose-300' : ''}>
                  {criticalHigh}
                </span>
              </span>
            </Link>
          ) : (
            <div className="flex items-center gap-2 rounded-lg border border-amber-400/20 bg-amber-400/[0.05] px-3 py-2 text-[11px] text-amber-200">
              <ShieldOff size={14} aria-hidden="true" />
              尚未扫描 · 无风险结论
            </div>
          )}
        </div>
      </div>

      <section className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        {statCards.map((stat) => (
          <div key={stat.label} className="panel p-4">
            <div className="flex items-center justify-between">
              <p className="eyebrow">{stat.label}</p>
              <stat.icon size={14} className="text-mist-500" aria-hidden="true" />
            </div>
            <p className="value-mono mt-2 text-lg">{stat.value}</p>
          </div>
        ))}
      </section>

      <div className="grid gap-6 lg:grid-cols-12">
        <div className="space-y-4 lg:col-span-8">
          {groups.map((group) => (
            <TechnologyGroup
              key={group.key}
              title={group.title}
              hint={group.hint}
              technologies={group.items}
              emptyHint={group.empty}
            />
          ))}

          <section className="rounded-xl border border-amber-400/20 bg-amber-400/[0.05] p-5">
            <div className="flex items-center gap-2 text-amber-200">
              <AlertTriangle size={15} aria-hidden="true" />
              <h2 className="text-sm font-semibold">能力边界与限制</h2>
            </div>
            <ul className="mt-3 space-y-2">
              {profile.capability_limitations.map((limitation) => (
                <li key={limitation} className="flex gap-2 text-xs leading-relaxed text-mist-300">
                  <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-amber-400/70" />
                  {limitation}
                </li>
              ))}
            </ul>
          </section>
        </div>

        <aside className="space-y-4 lg:col-span-4">
          <InfoPanel
            title="项目信息"
            items={[
              { label: '项目 ID', value: project.id, mono: true },
              { label: '来源类型', value: project.source_type, mono: true },
              { label: '导入状态', value: '已导入' },
              { label: '创建时间', value: formatDate(project.created_at) },
              { label: '更新时间', value: formatDate(project.updated_at) },
              {
                label: '深度分析',
                value: profile.deep_analysis_supported ? '已支持（Python）' : '暂不支持',
                hint: profile.deep_analysis_supported
                  ? '使用 Bandit/Ruff 静态规则，见扫描记录'
                  : '当前语言仅做技术栈识别',
              },
            ]}
            footer="原始项目以只读方式保存在隔离目录，不提供下载或执行入口。"
          />

          <section className="panel p-5">
            <h2 className="text-sm font-semibold text-mist-100">导入阶段的分析</h2>
            <ul className="mt-3 space-y-2">
              {profile.supported_analyzers.map((analyzer) => (
                <li key={analyzer} className="flex items-center gap-2 text-xs text-mist-300">
                  <CheckCircle2 size={13} className="text-emerald-400" aria-hidden="true" />
                  {ANALYZER_LABELS[analyzer] ?? analyzer}
                </li>
              ))}
            </ul>
            <p className="mt-3 border-t border-white/[0.06] pt-3 text-[11px] leading-relaxed text-mist-500">
              Bandit 与 Ruff 已接入，但仅覆盖 Python 静态规则；依赖漏洞、JavaScript/TypeScript
              深度检查与运行时问题仍未覆盖，Semgrep/OSV 适配器尚未接入。
            </p>
          </section>

          <section className="panel p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <ScanLine size={15} className="text-signal-300" aria-hidden="true" />
                <h2 className="text-sm font-semibold text-mist-100">扫描记录</h2>
              </div>
              {activeScan && latestScan ? (
                <Link
                  to={`/scans/${latestScan.id}`}
                  className="btn-ghost px-2.5 py-1.5 text-xs"
                >
                  {latestScan.status === 'waiting_for_approval' ? (
                    <ShieldOff size={13} aria-hidden="true" />
                  ) : (
                    <Loader2 size={13} className="animate-spin" aria-hidden="true" />
                  )}
                  查看扫描
                </Link>
              ) : (
                <button
                  type="button"
                  className="btn-primary px-2.5 py-1.5 text-xs"
                  onClick={startScan}
                  disabled={createScan.isPending}
                >
                  {createScan.isPending ? (
                    <Loader2 size={13} className="animate-spin" aria-hidden="true" />
                  ) : (
                    <PlayCircle size={13} aria-hidden="true" />
                  )}
                  {latestScan ? '重新扫描' : '开始扫描'}
                </button>
              )}
            </div>

            <p className="mt-2 text-[11px] leading-relaxed text-mist-500">
              Bandit 与 Ruff 在后台 worker 中执行，不阻塞请求，也不会运行项目代码。
            </p>

            {createScan.isError ? (
              <p className="mt-2 rounded-md border border-rose-400/20 bg-rose-500/[0.06] px-3 py-2 text-[11px] text-rose-200">
                无法创建扫描：
                {createScan.error instanceof ApiError
                  ? createScan.error.message
                  : '请稍后重试'}
              </p>
            ) : null}

            {scans.isLoading ? (
              <div className="mt-3 space-y-2">
                {Array.from({ length: 2 }).map((_, index) => (
                  <div key={index} className="h-10 animate-pulse rounded bg-white/[0.04]" />
                ))}
              </div>
            ) : scans.isError ? (
              <p className="mt-3 text-[11px] text-rose-300">无法加载扫描记录。</p>
            ) : (scans.data?.items.length ?? 0) === 0 ? (
              <div className="mt-3 rounded-lg border border-dashed border-white/10 bg-white/[0.015] px-4 py-5 text-center">
                <p className="text-sm font-medium text-mist-100">尚未扫描</p>
                <p className="mt-1 text-[11px] leading-relaxed text-mist-500">
                  点击“开始扫描”运行 Bandit 与 Ruff。结果只覆盖工具规则，不代表项目整体安全。
                </p>
              </div>
            ) : (
              <ul className="mt-3 divide-y divide-white/[0.05]">
                {(scans.data?.items ?? []).map((item) => {
                  const criticalHigh =
                    (item.severity_counts.critical ?? 0) +
                    (item.severity_counts.high ?? 0)
                  return (
                    <li key={item.id}>
                      <Link
                        to={`/scans/${item.id}`}
                        className="row-hover flex items-center justify-between gap-3 rounded-md px-2 py-2.5"
                      >
                        <div className="flex items-center gap-2">
                          <ScanStatusBadge status={item.status} />
                          <span className="text-[11px] text-mist-500">
                            {formatDate(item.created_at)}
                          </span>
                        </div>
                        <span className="font-mono text-[10px] text-mist-500">
                          {item.total_findings} 条 · 严重/高危{' '}
                          <span className={criticalHigh > 0 ? 'text-rose-300' : ''}>
                            {criticalHigh}
                          </span>
                        </span>
                      </Link>
                    </li>
                  )
                })}
              </ul>
            )}
          </section>
        </aside>
      </div>
    </div>
  )
}
