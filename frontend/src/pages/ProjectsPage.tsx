import { useMemo } from 'react'
import {
  AlertTriangle,
  ArrowRight,
  FolderOpen,
  Loader2,
  RefreshCw,
  ShieldCheck,
} from 'lucide-react'
import { useNavigate } from 'react-router-dom'

import { ApiError } from '../api/client'
import { ProjectCard } from '../components/ProjectCard'
import { ProjectUploadForm } from '../components/ProjectUploadForm'
import { useProjects } from '../hooks/useProjects'

export default function ProjectsPage() {
  const navigate = useNavigate()
  const query = useProjects(50, 0)
  const projects = useMemo(
    () => [...(query.data?.items ?? [])].sort((a, b) => b.updated_at.localeCompare(a.updated_at)),
    [query.data?.items],
  )
  const recent = projects.slice(0, 8)
  const apiError = query.error instanceof ApiError ? query.error : null

  return (
    <div className="space-y-8">
      <section className="animate-fade-up">
        <p className="eyebrow">Projects</p>
        <div className="mt-2 flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
          <div>
            <h1 className="text-[28px] font-semibold tracking-tight text-mist-100">
              从一个项目开始
            </h1>
            <p className="mt-2 max-w-2xl text-sm leading-relaxed text-mist-400">
              导入源码，让 ShipShape 先建立证据，再决定是否批准修复。
              打开项目后会直接进入对话与审查工作台。
            </p>
          </div>
          <div className="flex items-center gap-2 text-[11px] text-mist-500">
            <ShieldCheck size={14} className="text-signal-300" aria-hidden="true" />
            所有审查结果来自真实扫描与服务端记录
          </div>
        </div>
      </section>

      <div className="grid items-start gap-6 xl:grid-cols-[minmax(320px,38%)_1fr]">
        <ProjectUploadForm
          onUploaded={(project) => navigate(`/projects/${project.id}`)}
        />

        <section className="min-w-0">
          <header className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <FolderOpen size={15} className="text-signal-300" aria-hidden="true" />
              <h2 className="text-sm font-semibold text-mist-100">最近项目</h2>
              <span className="font-mono text-[10px] text-mist-500">
                {query.isLoading ? '—' : `${query.data?.total ?? 0}`}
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
              刷新
            </button>
          </header>

          {query.isLoading ? (
            <div className="mt-3 space-y-2">
              {Array.from({ length: 3 }).map((_, index) => (
                <div key={index} className="h-[88px] animate-pulse rounded-xl bg-white/[0.035]" />
              ))}
            </div>
          ) : null}

          {query.isError ? (
            <div className="mt-3 rounded-xl border border-rose-400/25 bg-rose-500/[0.04] p-5">
              <div className="flex items-start gap-3">
                <AlertTriangle size={17} className="mt-0.5 text-rose-300" aria-hidden="true" />
                <div className="min-w-0">
                  <p className="text-sm font-medium text-mist-100">项目列表加载失败</p>
                  <p className="mt-1 text-xs leading-relaxed text-mist-400">
                    {apiError?.message ?? '无法连接到后端服务'}
                  </p>
                  <button
                    type="button"
                    className="btn-ghost mt-3 px-3 py-1.5 text-xs"
                    onClick={() => void query.refetch()}
                  >
                    <RefreshCw size={13} aria-hidden="true" />
                    重试
                  </button>
                </div>
              </div>
            </div>
          ) : null}

          {!query.isLoading && !query.isError && recent.length === 0 ? (
            <div className="mt-3 flex min-h-64 flex-col items-center justify-center rounded-xl border border-dashed border-white/10 bg-ink-850/30 px-6 py-12 text-center">
              <span className="flex h-11 w-11 items-center justify-center rounded-lg border border-white/10 bg-white/[0.03] text-signal-300">
                <FolderOpen size={20} aria-hidden="true" />
              </span>
              <p className="mt-3 text-sm font-medium text-mist-100">还没有项目</p>
              <p className="mt-1 max-w-sm text-xs leading-relaxed text-mist-500">
                在左侧上传一个 ZIP 源码包。系统会安全解压、识别技术栈，并建立第一条审查记录。
              </p>
            </div>
          ) : null}

          {recent.length > 0 ? (
            <div className="mt-3 space-y-2">
              {recent.map((project) => (
                <ProjectCard key={project.id} project={project} />
              ))}
            </div>
          ) : null}

          <div className="mt-4 flex items-center justify-between gap-3 text-[11px] text-mist-500">
            <span>仅展示最近 8 个项目的本地记录。</span>
            <button
              type="button"
              className="inline-flex items-center gap-1 text-signal-300 hover:text-signal-200"
              onClick={() => {
                const first = recent[0]
                if (first) navigate(`/projects/${first.id}`)
              }}
              disabled={!recent[0]}
            >
              继续最近项目
              <ArrowRight size={12} aria-hidden="true" />
            </button>
          </div>
        </section>
      </div>

      <p className="border-t border-white/[0.05] pt-4 text-[11px] leading-relaxed text-mist-500">
        当前仅支持 ZIP 导入，不支持任意本地文件夹浏览。项目文件保存在服务端隔离目录，
        不提供任意下载或执行入口；扫描不会执行项目代码。
      </p>
    </div>
  )
}
