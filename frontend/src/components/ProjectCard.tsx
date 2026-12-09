import { ArrowUpRight, Clock3, FolderGit2 } from 'lucide-react'
import { Link } from 'react-router-dom'

import type { ProjectSummary } from '../types/project'
import { formatDate, formatNumber } from '../utils/format'
import { ScanStatusBadge } from './ScanStatusBadge'

function riskCount(project: ProjectSummary): number {
  const counts = project.latest_scan?.severity_counts ?? {}
  return (counts.critical ?? 0) + (counts.high ?? 0)
}

export function ProjectCard({ project }: { project: ProjectSummary }) {
  const scan = project.latest_scan
  const risk = riskCount(project)
  return (
    <Link
      to={`/projects/${project.id}${scan ? `?scan=${scan.id}` : ''}`}
      className="group flex items-start gap-4 rounded-xl border border-white/[0.06] bg-ink-850/60 px-4 py-4 transition hover:border-signal-400/30 hover:bg-ink-800/80"
    >
      <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-white/[0.08] bg-white/[0.03] text-signal-300">
        <FolderGit2 size={17} aria-hidden="true" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="flex flex-wrap items-center justify-between gap-2">
          <span className="truncate text-sm font-semibold text-mist-100">
            {project.name}
          </span>
          {scan ? (
            <ScanStatusBadge status={scan.status} />
          ) : (
            <span className="rounded-full border border-white/10 px-2 py-0.5 text-[10px] text-mist-500">
              尚未审查
            </span>
          )}
        </span>
        <span className="mt-1 block truncate text-xs text-mist-500">
          {project.description || '暂无项目描述'}
        </span>
        <span className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-[11px] text-mist-400">
          <span className="font-mono text-mist-500">
            {project.primary_language || '未识别语言'}
          </span>
          {[
            ...new Map(
              project.top_technologies.map((item) => [item.toLowerCase(), item]),
            ).values(),
          ]
            .slice(0, 3)
            .map((item) => (
            <span key={item} className="rounded border border-white/[0.06] px-1.5 py-0.5">
              {item}
            </span>
          ))}
          <span className="inline-flex items-center gap-1 text-mist-500">
            <Clock3 size={11} aria-hidden="true" />
            {scan ? formatDate(scan.created_at) : formatDate(project.updated_at)}
          </span>
          {scan ? (
            <span className={risk > 0 ? 'text-rose-300' : 'text-mist-500'}>
              严重/高危 {formatNumber(risk)}
            </span>
          ) : null}
        </span>
      </span>
      <ArrowUpRight
        size={15}
        className="mt-1 shrink-0 text-mist-500 transition group-hover:text-signal-300"
        aria-hidden="true"
      />
    </Link>
  )
}
