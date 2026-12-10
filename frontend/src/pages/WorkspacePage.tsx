import { useEffect, useMemo, useState } from 'react'
import { AlertTriangle, ArrowLeft, Loader2, PanelLeft, PanelRight } from 'lucide-react'
import { Link, useParams, useSearchParams } from 'react-router-dom'

import { ApiError } from '../api/client'
import { AssistantPanel } from '../components/AssistantPanel'
import { ReviewPanel } from '../components/ReviewPanel'
import type { ReviewTab } from '../components/ReviewPanel'
import { useAskChat, useChat } from '../hooks/useChat'
import { useSystemInfo } from '../hooks/useHealth'
import { useProject } from '../hooks/useProjects'
import { useScanEvents } from '../hooks/useScanEvents'
import {
  useCreateScan,
  useFindings,
  useProjectScans,
  useScan,
} from '../hooks/useScans'
import { useReport } from '../hooks/useReports'
import type { Finding } from '../types/scan'

const VALID_TABS: ReviewTab[] = [
  'overview',
  'findings',
  'remediation',
  'architecture',
  'dependencies',
  'report',
]

export default function WorkspacePage() {
  const { projectId } = useParams<{ projectId: string }>()
  const [params, setParams] = useSearchParams()
  const [draft, setDraft] = useState('')
  const [mobilePanel, setMobilePanel] = useState<'assistant' | 'review'>('review')
  const [chatError, setChatError] = useState<string | null>(null)

  const projectQuery = useProject(projectId)
  const scansQuery = useProjectScans(projectId, 50)
  const scans = scansQuery.data?.items ?? []
  const selectedScanId = params.get('scan') ?? scans[0]?.id ?? undefined
  const scanQuery = useScan(selectedScanId)
  const reportQuery = useReport(selectedScanId)
  const scan = scanQuery.data
  const report = reportQuery.data
  const selectedFindingId = params.get('finding')
  const tabParam = params.get('tab') as ReviewTab | null
  const tab: ReviewTab =
    tabParam && VALID_TABS.includes(tabParam) ? tabParam : 'overview'

  const allFindings = useFindings(
    selectedScanId,
    { severity: 'all', category: 'all', status: 'all' },
    100,
    0,
    scan?.status === 'queued' || scan?.status === 'running',
    scan?.status,
  )
  const selectedFinding =
    allFindings.data?.items.find((item) => item.id === selectedFindingId) ??
    report?.findings.find((item) => item.id === selectedFindingId) ??
    null

  const systemInfo = useSystemInfo()
  const chatQuery = useChat(projectId, selectedScanId)
  const ask = useAskChat(projectId, selectedScanId)
  const createScan = useCreateScan(projectId ?? '')
  const active = scan?.status === 'queued' || scan?.status === 'running'

  useScanEvents(selectedScanId, Boolean(active), () => {
    void scanQuery.refetch()
    void reportQuery.refetch()
    void allFindings.refetch()
    void scansQuery.refetch()
  })

  useEffect(() => {
    if (!selectedScanId && scans[0]?.id) {
      const next = new URLSearchParams(params)
      next.set('scan', scans[0].id)
      setParams(next, { replace: true })
    }
  }, [params, scans, selectedScanId, setParams])

  useEffect(() => {
    if (chatQuery.error instanceof ApiError) {
      setChatError(
        chatQuery.error.code === 'ai_unavailable'
          ? 'AI 对话尚未启用：管理员配置 LLM Provider 后可用。'
          : chatQuery.error.message,
      )
    }
  }, [chatQuery.error])

  const project = projectQuery.data
  const projectError =
    projectQuery.error instanceof ApiError ? projectQuery.error : null
  const selectedMessage = useMemo(() => {
    if (!selectedFinding) return null
    return selectedFinding
  }, [selectedFinding])

  const updateParams = (updates: Record<string, string | null>) => {
    const next = new URLSearchParams(params)
    for (const [key, value] of Object.entries(updates)) {
      if (value) next.set(key, value)
      else next.delete(key)
    }
    setParams(next, { replace: true })
  }

  const selectFinding = (finding: Finding) => {
    updateParams({ finding: finding.id, tab: 'findings', scan: finding.scan_id })
    setMobilePanel('review')
  }

  const askFinding = (finding: Finding) => {
    updateParams({ finding: finding.id, tab: 'findings' })
    setDraft(`请解释这条 Finding 的证据、影响和修复建议：${finding.title}`)
    setMobilePanel('assistant')
  }

  const send = () => {
    const message = draft.trim()
    if (!message || !projectId || ask.isPending) return
    setChatError(null)
    ask.mutate(
      {
        message,
        scan_id: selectedScanId ?? null,
        finding_id: selectedFindingId ?? null,
      },
      {
        onSuccess: () => setDraft(''),
        onError: (error) => {
          setChatError(
            error instanceof ApiError
              ? error.code === 'ai_unavailable'
                ? 'AI 对话尚未启用：管理员配置 LLM Provider 后可用。'
                : error.message
              : 'AI 请求失败，请稍后重试。',
          )
        },
      },
    )
  }

  const rescan = () => {
    if (!projectId) return
    createScan.mutate(undefined, {
      onSuccess: (detail) => {
        updateParams({ scan: detail.id, finding: null, tab: 'overview' })
      },
    })
  }

  if (projectQuery.isLoading) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center gap-2 text-sm text-mist-400">
        <Loader2 size={16} className="animate-spin text-signal-300" />
        正在打开项目…
      </div>
    )
  }

  if (projectQuery.isError || !project) {
    return (
      <div className="mx-auto max-w-xl rounded-xl border border-rose-400/25 bg-rose-500/[0.04] p-6">
        <div className="flex items-start gap-3">
          <AlertTriangle size={18} className="mt-0.5 text-rose-300" />
          <div>
            <p className="text-sm font-semibold text-mist-100">
              {projectError?.status === 404 ? '项目不存在或无权访问' : '项目加载失败'}
            </p>
            <p className="mt-1 text-xs leading-relaxed text-mist-400">
              {projectError?.message ?? '请检查登录状态和后端服务。'}
            </p>
            <Link to="/projects" className="btn-ghost mt-3 text-xs">
              <ArrowLeft size={13} />
              返回 Projects
            </Link>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/projects"
          className="inline-flex items-center gap-1.5 text-[11px] text-mist-500 transition hover:text-mist-200"
        >
          <ArrowLeft size={13} aria-hidden="true" />
          Projects
          <span className="text-mist-500/60">/</span>
          <span className="text-mist-300">{project.name}</span>
        </Link>
        <div className="flex gap-1 lg:hidden">
          <button
            type="button"
            className="btn-ghost px-2.5 py-1.5 text-[10px]"
            onClick={() => setMobilePanel('assistant')}
          >
            <PanelLeft size={12} />
            助手
          </button>
          <button
            type="button"
            className="btn-ghost px-2.5 py-1.5 text-[10px]"
            onClick={() => setMobilePanel('review')}
          >
            <PanelRight size={12} />
            审查
          </button>
        </div>
      </div>

      <div className="grid items-start gap-4 lg:grid-cols-[minmax(320px,38%)_minmax(0,62%)]">
        <div className={mobilePanel === 'assistant' ? 'block' : 'hidden lg:block'}>
          <AssistantPanel
            projectName={project.name}
            language={project.profile.primary_language}
            scanStatus={scan?.status ?? null}
            aiEnabled={systemInfo.data?.ai_analysis_enabled ?? null}
            messages={chatQuery.data?.messages ?? []}
            draft={draft}
            onDraftChange={setDraft}
            onSend={send}
            sending={ask.isPending}
            loading={chatQuery.isLoading}
            error={chatError}
            focusedFinding={selectedMessage}
            onClearFinding={() => updateParams({ finding: null })}
            onPrefill={setDraft}
          />
        </div>
        <div className={mobilePanel === 'review' ? 'block' : 'hidden lg:block'}>
          <ReviewPanel
            project={project}
            scans={scans}
            scan={scan}
            report={report}
            reportError={
              reportQuery.error instanceof ApiError ? reportQuery.error.message : null
            }
            tab={tab}
            onTabChange={(nextTab) => updateParams({ tab: nextTab })}
            selectedFindingId={selectedFindingId}
            onSelectFinding={selectFinding}
            onAskFinding={askFinding}
            onRescan={rescan}
            rescanPending={createScan.isPending}
            onSelectScan={(scanId) =>
              updateParams({ scan: scanId, finding: null, tab: 'overview' })
            }
          />
        </div>
      </div>
    </div>
  )
}
