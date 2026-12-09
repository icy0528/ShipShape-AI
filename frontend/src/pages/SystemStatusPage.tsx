import { useMemo, useState } from 'react'
import {
  Activity,
  BrainCircuit,
  Database,
  RefreshCw,
  ShieldCheck,
  TriangleAlert,
} from 'lucide-react'

import { CapabilityList } from '../components/CapabilityList'
import { HealthCard } from '../components/HealthCard'
import { InfoPanel } from '../components/InfoPanel'
import { RoadmapPanel } from '../components/RoadmapPanel'
import { StatusBadge, type BadgeStatus } from '../components/StatusBadge'
import { useLiveHealth, useReadyHealth, useSystemInfo } from '../hooks/useHealth'
import type { CheckStatus, OverallStatus } from '../types/health'

const CHECK_LABELS: Record<string, string> = {
  database: 'PostgreSQL 连接',
  schema: 'Alembic Schema',
}

const CHECK_DESCRIPTIONS: Record<string, string> = {
  database: '只读 SELECT 1 探测，2 秒超时。',
  schema: '读取 alembic_version，确认迁移已应用。',
}

function overallToBadge(status?: OverallStatus | CheckStatus): BadgeStatus {
  if (status === 'ready' || status === 'ok') return 'ok'
  if (status === 'degraded') return 'degraded'
  if (status === 'unavailable') return 'unavailable'
  return 'unknown'
}

function formatClock(value?: number | string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleTimeString('zh-CN', { hour12: false })
}

function SkeletonRow() {
  return (
    <div className="flex items-center justify-between gap-4 px-5 py-4">
      <div className="space-y-2">
        <div className="h-3.5 w-40 animate-pulse rounded bg-white/[0.06]" />
        <div className="h-3 w-64 animate-pulse rounded bg-white/[0.04]" />
      </div>
      <div className="h-5 w-16 animate-pulse rounded-full bg-white/[0.06]" />
    </div>
  )
}

export default function SystemStatusPage() {
  const [autoRefresh, setAutoRefresh] = useState(true)
  const live = useLiveHealth(autoRefresh)
  const ready = useReadyHealth(autoRefresh)
  const info = useSystemInfo()

  const liveResult = live.data
  const readyResult = ready.data
  const readyBody = readyResult?.data ?? null
  const infoData = info.data ?? null

  const apiOnline = liveResult?.ok === true
  const checks = readyBody?.checks ?? []
  const databaseCheck = checks.find((check) => check.name === 'database')
  const schemaCheck = checks.find((check) => check.name === 'schema')
  const aiEnabled = Boolean(readyBody?.ai_analysis_enabled ?? infoData?.ai_analysis_enabled)

  const isLoading = live.isLoading || ready.isLoading
  const isRefreshing = live.isFetching || ready.isFetching || info.isFetching
  const lastUpdated = Math.max(live.dataUpdatedAt ?? 0, ready.dataUpdatedAt ?? 0)

  const overallStatus = useMemo<BadgeStatus>(() => {
    if (isLoading) return 'unknown'
    if (!apiOnline) return 'unavailable'
    return overallToBadge(readyBody?.status)
  }, [apiOnline, isLoading, readyBody?.status])

  const overallCopy = useMemo(() => {
    if (isLoading) return { title: '正在探测依赖', detail: '正在请求存活与就绪探针…' }
    if (!apiOnline) {
      return {
        title: 'API 不可达',
        detail: liveResult?.error ?? '无法连接后端服务，请确认 FastAPI 进程已启动。',
      }
    }
    if (readyBody?.status === 'ready') {
      return { title: '全部依赖正常', detail: 'API 进程、PostgreSQL 与数据库迁移均已通过探测。' }
    }
    if (readyBody?.status === 'degraded') {
      return {
        title: '部分依赖降级',
        detail: '服务可响应，但存在需要处理的依赖或迁移问题。',
      }
    }
    return {
      title: '依赖不可用',
      detail: readyResult?.error ?? '就绪检查未通过，服务不应接收业务流量。',
    }
  }, [apiOnline, isLoading, liveResult?.error, readyBody?.status, readyResult?.error])

  const handleRefresh = async () => {
    try {
      await Promise.all([live.refetch(), ready.refetch(), info.refetch()])
    } catch (error) {
      console.error('刷新系统状态失败', error)
    }
  }

  const availableCapabilities =
    infoData?.capabilities.filter((capability) => capability.status === 'available').length ?? 0

  return (
    <div className="space-y-8">
      <section className="animate-fade-up">
        <div className="flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
          <div>
            <p className="eyebrow">System status / 运行状态</p>
            <h1 className="mt-2 text-3xl font-semibold tracking-tight text-mist-100">
              ShipShape AI 控制台
            </h1>
            <p className="mt-2 max-w-2xl text-sm leading-relaxed text-mist-300">
              所有指标均来自后端实时探测。当前版本已支持项目导入、确定性扫描、多 Agent 审查、审批、隔离验证
              与可导出的审查报告；Phase 7 补充安全响应头、生产配置校验、工作区清理与端到端验收。
              页面不会展示伪造的检查结果。
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <div className="text-right">
              <p className="eyebrow">最后更新</p>
              <p className="value-mono mt-1 text-sm">{formatClock(lastUpdated)}</p>
            </div>

            <button
              type="button"
              role="switch"
              aria-checked={autoRefresh}
              aria-label="自动刷新"
              onClick={() => setAutoRefresh((value) => !value)}
              className="flex items-center gap-2 rounded-lg border border-white/10 bg-white/[0.03] px-3 py-2 text-xs text-mist-300 transition hover:border-white/20 hover:text-mist-100"
            >
              <span
                className={`relative h-4 w-7 rounded-full transition ${
                  autoRefresh ? 'bg-signal-400/80' : 'bg-ink-600'
                }`}
                aria-hidden="true"
              >
                <span
                  className={`absolute top-0.5 h-3 w-3 rounded-full bg-ink-950 transition-all ${
                    autoRefresh ? 'left-3.5' : 'left-0.5'
                  }`}
                />
              </span>
              自动刷新 10s
            </button>

            <button
              type="button"
              className="btn-primary"
              onClick={handleRefresh}
              disabled={isRefreshing}
            >
              <RefreshCw
                size={15}
                className={isRefreshing ? 'animate-spin' : undefined}
                aria-hidden="true"
              />
              {isRefreshing ? '探测中' : '重新探测'}
            </button>
          </div>
        </div>
      </section>

      <section
        className={`panel relative overflow-hidden p-5 animate-fade-up ${
          overallStatus === 'unavailable'
            ? 'border-rose-400/30'
            : overallStatus === 'degraded'
              ? 'border-amber-400/30'
              : 'border-emerald-400/20'
        }`}
      >
        <span
          className={`absolute inset-y-0 left-0 w-0.5 ${
            overallStatus === 'unavailable'
              ? 'bg-rose-400'
              : overallStatus === 'degraded'
                ? 'bg-amber-400'
                : overallStatus === 'ok'
                  ? 'bg-emerald-400'
                  : 'bg-mist-500'
          }`}
          aria-hidden="true"
        />
        <div className="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex items-start gap-4">
            <span className="mt-0.5 flex h-10 w-10 items-center justify-center rounded-lg border border-white/10 bg-white/[0.04] text-signal-300">
              <ShieldCheck size={20} strokeWidth={1.8} aria-hidden="true" />
            </span>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-lg font-semibold text-mist-100">
                  {isLoading ? '探测中' : overallCopy.title}
                </h2>
                <StatusBadge
                  status={overallStatus}
                  label={
                    overallStatus === 'ok'
                      ? 'HEALTHY'
                      : overallStatus === 'degraded'
                        ? 'DEGRADED'
                        : overallStatus === 'unavailable'
                          ? 'UNAVAILABLE'
                          : 'UNKNOWN'
                  }
                />
              </div>
              <p className="mt-1 max-w-2xl text-sm leading-relaxed text-mist-300">
                {overallCopy.detail}
              </p>
            </div>
          </div>

          <dl className="grid grid-cols-3 gap-4 border-t border-white/[0.06] pt-4 lg:border-l lg:border-t-0 lg:pl-6 lg:pt-0">
            {[
              { label: '就绪耗时', value: readyBody ? `${readyBody.duration_ms.toFixed(1)} ms` : '—' },
              { label: '依赖检查', value: `${checks.length} 项` },
              {
                label: 'Schema',
                value: readyBody?.schema_revision ?? '未检测',
              },
            ].map((stat) => (
              <div key={stat.label}>
                <dt className="eyebrow">{stat.label}</dt>
                <dd className="value-mono mt-1 text-sm">{stat.value}</dd>
              </div>
            ))}
          </dl>
        </div>
      </section>

      <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        <HealthCard
          title="API 进程"
          description="/health/live"
          icon={Activity}
          status={apiOnline ? 'ok' : 'unavailable'}
          statusLabel={apiOnline ? 'ALIVE' : 'DOWN'}
          value={apiOnline ? '在线' : '离线'}
          detail={
            apiOnline && liveResult?.data
              ? `${liveResult.data.service} v${liveResult.data.version} · ${liveResult.data.environment}`
              : (liveResult?.error ?? '等待首次探测结果')
          }
          loading={live.isLoading}
          error={apiOnline ? null : liveResult?.error}
        />
        <HealthCard
          title="PostgreSQL"
          description="/health/ready · database"
          icon={Database}
          status={overallToBadge(databaseCheck?.status)}
          statusLabel={databaseCheck?.status?.toUpperCase()}
          value={databaseCheck?.status === 'ok' ? '已连接' : databaseCheck ? '异常' : '未知'}
          detail={databaseCheck?.summary ?? '尚未获取数据库探测结果'}
          latencyMs={databaseCheck?.latency_ms}
          loading={ready.isLoading}
          error={databaseCheck?.error}
        />
        <HealthCard
          title="AI 分析"
          description="LLM provider"
          icon={BrainCircuit}
          status={aiEnabled ? 'ok' : 'unknown'}
          statusLabel={aiEnabled ? 'ENABLED' : 'NOT CONFIGURED'}
          value={aiEnabled ? '已启用' : '未启用'}
          detail={
            aiEnabled
              ? `提供商 ${infoData?.llm_provider ?? '已配置'} · 模型 ${infoData?.llm_model ?? '已配置'}`
              : '未配置完整的 LLM_PROVIDER / LLM_MODEL / LLM_API_KEY，仅确定性能力可用。'
          }
          loading={ready.isLoading}
        />
      </section>

      <div className="grid gap-6 lg:grid-cols-12">
        <section className="space-y-4 lg:col-span-8">
          <header className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Activity size={15} className="text-signal-300" aria-hidden="true" />
              <h2 className="text-sm font-semibold text-mist-100">依赖检查</h2>
              <span className="eyebrow ml-1">Dependency checks</span>
            </div>
            {ready.isFetching ? (
              <span className="font-mono text-[10px] uppercase tracking-[0.16em] text-mist-500">
                probing…
              </span>
            ) : null}
          </header>

          <div className="panel overflow-hidden">
            {ready.isLoading ? (
              <div className="divide-y divide-white/[0.05]">
                <SkeletonRow />
                <SkeletonRow />
              </div>
            ) : checks.length === 0 ? (
              <div className="flex flex-col items-center gap-3 px-6 py-12 text-center">
                <TriangleAlert size={22} className="text-amber-300" aria-hidden="true" />
                <p className="text-sm font-medium text-mist-100">没有可用的检查结果</p>
                <p className="max-w-md text-xs leading-relaxed text-mist-500">
                  {readyResult?.error ??
                    '就绪探针未返回依赖条目，请确认后端版本与数据库连接状态。'}
                </p>
                <button type="button" className="btn-ghost mt-1" onClick={handleRefresh}>
                  <RefreshCw size={14} aria-hidden="true" />
                  重试探测
                </button>
              </div>
            ) : (
              <ul className="divide-y divide-white/[0.05]">
                {checks.map((check) => (
                  <li key={check.name} className="row-hover px-5 py-4">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div className="flex items-center gap-3">
                        <span className="flex h-8 w-8 items-center justify-center rounded-md border border-white/10 bg-white/[0.03] text-mist-300">
                          {check.name === 'database' ? (
                            <Database size={15} aria-hidden="true" />
                          ) : (
                            <ShieldCheck size={15} aria-hidden="true" />
                          )}
                        </span>
                        <div>
                          <p className="text-sm font-medium text-mist-100">
                            {CHECK_LABELS[check.name] ?? check.name}
                          </p>
                          <p className="text-[11px] text-mist-500">
                            {CHECK_DESCRIPTIONS[check.name] ?? '自定义依赖检查'}
                          </p>
                        </div>
                      </div>
                      <div className="flex items-center gap-3">
                        <span className="font-mono text-[11px] tabular-nums text-mist-500">
                          {check.latency_ms != null
                            ? `${check.latency_ms.toFixed(1)} ms`
                            : '—'}
                        </span>
                        <StatusBadge status={check.status} />
                      </div>
                    </div>
                    <p className="mt-2 text-xs leading-relaxed text-mist-300">
                      {check.summary}
                    </p>
                    {check.error ? (
                      <p className="mt-2 rounded-md border border-rose-400/20 bg-rose-500/[0.07] px-3 py-2 font-mono text-[11px] leading-relaxed text-rose-200">
                        {check.error}
                      </p>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
          </div>

          <p className="text-[11px] leading-relaxed text-mist-500">
            就绪检查会真实访问 PostgreSQL 并读取 Alembic 版本；数据库不可用时返回 HTTP
            503，而不是沿用缓存结果。数据库连接串与凭据不会出现在响应中。
          </p>
        </section>

        <div className="space-y-4 lg:col-span-4">
          {info.isLoading ? (
            <div className="panel space-y-3 p-5">
              <div className="h-4 w-28 animate-pulse rounded bg-white/[0.06]" />
              {Array.from({ length: 6 }).map((_, index) => (
                <div
                  key={index}
                  className="h-8 animate-pulse rounded bg-white/[0.04]"
                />
              ))}
            </div>
          ) : info.isError ? (
            <div className="panel space-y-3 p-5">
              <h2 className="text-sm font-semibold text-mist-100">运行信息不可用</h2>
              <p className="text-xs leading-relaxed text-mist-300">
                无法读取 /api/v1/system/info，页面其余部分仍基于健康探针工作。
              </p>
              <button type="button" className="btn-ghost" onClick={handleRefresh}>
                <RefreshCw size={14} aria-hidden="true" />
                重试
              </button>
            </div>
          ) : infoData ? (
            <InfoPanel
              title="运行信息"
              items={[
                { label: '服务版本', value: `v${infoData.version}`, mono: true },
                { label: '运行环境', value: infoData.environment, mono: true },
                { label: '当前阶段', value: infoData.phase },
                { label: 'API 前缀', value: infoData.api_prefix, mono: true },
                { label: '数据库驱动', value: infoData.database_driver, mono: true },
                {
                  label: 'Schema 版本',
                  value: readyBody?.schema_revision ?? schemaCheck?.summary ?? '未检测',
                  mono: true,
                },
                {
                  label: 'AI 提供商',
                  value: infoData.llm_provider ?? '未配置',
                  hint: infoData.llm_model ?? '未指定模型',
                },
                {
                  label: '能力覆盖',
                  value: `${availableCapabilities} / ${infoData.capabilities.length} 可用`,
                },
              ]}
              footer="敏感配置（API Key、数据库连接串）不会通过接口返回。"
            />
          ) : null}
        </div>
      </div>

      {infoData ? (
        <div className="animate-fade-up">
          <CapabilityList
            capabilities={infoData.capabilities}
            limitations={infoData.limitations}
          />
        </div>
      ) : null}

      {infoData ? (
        <div className="animate-fade-up">
          <RoadmapPanel phases={infoData.roadmap} />
        </div>
      ) : null}

      <p className="border-t border-white/[0.06] pt-4 text-[11px] leading-relaxed text-mist-500">
        数据来源：GET /health/live、GET /health/ready、GET /api/v1/system/info。页面不会伪造任何未执行的检查结果。
      </p>
    </div>
  )
}
