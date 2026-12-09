import { useState } from 'react'
import { AlertTriangle, CheckCircle2, RefreshCw, ShieldCheck } from 'lucide-react'
import { Link } from 'react-router-dom'

import { ApiError } from '../api/client'
import { ApprovalCard } from '../components/ApprovalCard'
import { useApprovals, useDecideApproval } from '../hooks/useScans'
import type { ApprovalDecision, ApprovalStatus } from '../types/scan'

const TABS: Array<{ label: string; value: ApprovalStatus | 'all' }> = [
  { label: '待审批', value: 'pending' },
  { label: '已批准', value: 'approved' },
  { label: '已拒绝', value: 'rejected' },
  { label: '全部', value: 'all' },
]

export default function ApprovalsPage() {
  const [status, setStatus] = useState<ApprovalStatus | 'all'>('pending')
  const query = useApprovals(status === 'all' ? undefined : status)
  const decide = useDecideApproval()

  const handleDecision = (approvalId: string, decision: ApprovalDecision) => {
    decide.mutate({ approvalId, decision })
  }

  return (
    <div className="space-y-8">
      <section className="animate-fade-up">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
          <div>
            <p className="eyebrow">Approvals / 审批中心</p>
            <h1 className="mt-2 text-3xl font-semibold tracking-tight text-mist-100">审批中心</h1>
            <p className="mt-2 max-w-2xl text-sm leading-relaxed text-mist-300">
              L2 补丁必须在隔离副本中经人工批准后才能执行。审批绑定计划版本与动作摘要；
              计划变化、动作篡改或审批过期都会使旧批准失效。
            </p>
          </div>
          <button
            type="button"
            className="btn-ghost"
            onClick={() => void query.refetch()}
            disabled={query.isFetching}
          >
            <RefreshCw size={14} className={query.isFetching ? 'animate-spin' : ''} />
            刷新
          </button>
        </div>
      </section>

      <div className="flex flex-wrap gap-1.5">
        {TABS.map((tab) => (
          <button
            key={tab.value}
            type="button"
            onClick={() => setStatus(tab.value)}
            className={`rounded-full border px-3 py-1.5 text-xs transition ${
              status === tab.value
                ? 'border-signal-400/50 bg-signal-400/10 text-signal-200'
                : 'border-white/10 bg-white/[0.02] text-mist-300 hover:border-white/20'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {query.isError ? (
        <div className="panel border-rose-400/25 p-6">
          <div className="flex items-start gap-3">
            <AlertTriangle size={18} className="mt-0.5 text-rose-300" aria-hidden="true" />
            <div>
              <p className="text-sm font-medium text-mist-100">审批列表加载失败</p>
              <p className="mt-1 text-xs text-mist-300">
                {query.error instanceof ApiError
                  ? query.error.message
                  : '无法连接后端服务'}
              </p>
              <button type="button" className="btn-ghost mt-3" onClick={() => void query.refetch()}>
                重试
              </button>
            </div>
          </div>
        </div>
      ) : null}

      {decide.isError ? (
        <div className="rounded-lg border border-rose-400/25 bg-rose-500/[0.06] px-4 py-3 text-xs text-rose-200">
          无法提交审批：
          {decide.error instanceof ApiError ? decide.error.message : '请稍后重试'}
        </div>
      ) : null}

      {query.isLoading ? (
        <div className="space-y-3">
          {Array.from({ length: 3 }).map((_, index) => (
            <div key={index} className="panel h-36 animate-pulse" />
          ))}
        </div>
      ) : null}

      {!query.isLoading && !query.isError && (query.data?.length ?? 0) === 0 ? (
        <div className="panel flex flex-col items-center gap-3 px-6 py-14 text-center">
          <span className="flex h-12 w-12 items-center justify-center rounded-xl border border-white/10 bg-white/[0.04] text-emerald-300">
            <CheckCircle2 size={22} aria-hidden="true" />
          </span>
          <div>
            <p className="text-sm font-semibold text-mist-100">
              {status === 'pending' ? '没有待审批动作' : '没有匹配的审批记录'}
            </p>
            <p className="mt-1 max-w-md text-xs leading-relaxed text-mist-500">
              扫描发现可安全结构化修复的问题并生成补丁后，审批请求会出现在这里。
            </p>
          </div>
          <Link to="/scans" className="btn-primary mt-1">
            <ShieldCheck size={14} aria-hidden="true" />
            查看扫描任务
          </Link>
        </div>
      ) : null}

      {!query.isLoading && !query.isError && (query.data?.length ?? 0) > 0 ? (
        <div className="space-y-3">
          {query.data?.map((approval) => (
            <ApprovalCard
              key={approval.id}
              approval={approval}
              busy={decide.isPending}
              onDecision={handleDecision}
              showScanLink
            />
          ))}
        </div>
      ) : null}

      <p className="border-t border-white/[0.06] pt-4 text-[11px] leading-relaxed text-mist-500">
        批准只代表允许执行该摘要对应的补丁；执行前后端会重新校验审批状态、过期时间、计划版本与动作哈希。
        拒绝不会执行任何操作。
      </p>
    </div>
  )
}
