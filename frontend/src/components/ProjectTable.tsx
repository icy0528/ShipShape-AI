import { ArrowUpRight } from 'lucide-react'
import { Link } from 'react-router-dom'

import type { ProjectSummary } from '../types/project'
import { formatBytes, formatDate, formatNumber } from '../utils/format'
import { ScanStatusBadge } from './ScanStatusBadge'

interface ProjectTableProps {
  projects: ProjectSummary[]
}

function StackTags({ technologies }: { technologies: string[] }) {
  if (technologies.length === 0) {
    return <span className="text-xs text-mist-500">未识别</span>
  }
  const visible = technologies.slice(0, 4)
  const extra = technologies.length - visible.length
  return (
    <div className="flex flex-wrap gap-1">
      {visible.map((name) => (
        <span
          key={name}
          className="rounded border border-white/10 bg-white/[0.03] px-1.5 py-0.5 text-[11px] text-mist-300"
        >
          {name}
        </span>
      ))}
      {extra > 0 ? (
        <span className="rounded border border-white/10 px-1.5 py-0.5 font-mono text-[10px] text-mist-500">
          +{extra}
        </span>
      ) : null}
    </div>
  )
}

function RiskCell({ project }: { project: ProjectSummary }) {
  if (!project.latest_scan) {
    return <span className="font-mono text-xs text-mist-500">—</span>
  }
  const criticalHigh =
    (project.latest_scan.severity_counts.critical ?? 0) +
    (project.latest_scan.severity_counts.high ?? 0)
  return (
    <span
      className={`font-mono text-xs tabular-nums ${
        criticalHigh > 0 ? 'text-rose-300' : 'text-mist-300'
      }`}
    >
      {criticalHigh}
    </span>
  )
}

export function ProjectTable({ projects }: ProjectTableProps) {
  return (
    <>
      <div className="panel hidden overflow-hidden md:block">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[900px] border-collapse text-left">
            <thead>
              <tr className="border-b border-white/[0.07] bg-white/[0.02] text-[11px] uppercase tracking-[0.12em] text-mist-500">
                <th scope="col" className="w-[26%] px-5 py-3 font-medium">
                  项目
                </th>
                <th scope="col" className="w-[22%] px-5 py-3 font-medium">
                  技术栈
                </th>
                <th scope="col" className="w-[8%] px-5 py-3 font-medium">
                  文件
                </th>
                <th scope="col" className="w-[13%] px-5 py-3 font-medium">
                  导入时间
                </th>
                <th scope="col" className="w-[13%] px-5 py-3 font-medium">
                  扫描状态
                </th>
                <th scope="col" className="w-[8%] px-5 py-3 font-medium">
                  严重/高危
                </th>
                <th scope="col" className="w-[10%] px-5 py-3 text-right font-medium">
                  操作
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.05]">
              {projects.map((project) => (
                <tr key={project.id} className="row-hover">
                  <td className="px-5 py-4">
                    <Link
                      to={`/projects/${project.id}`}
                      className="text-sm font-medium text-mist-100 transition hover:text-signal-200"
                    >
                      {project.name}
                    </Link>
                    <p className="mt-0.5 max-w-[20rem] truncate text-xs text-mist-500">
                      {project.description ?? '没有项目描述'}
                    </p>
                  </td>
                  <td className="px-5 py-4">
                    <StackTags technologies={project.top_technologies} />
                  </td>
                  <td className="px-5 py-4">
                    <p className="font-mono text-xs tabular-nums text-mist-100">
                      {formatNumber(project.file_count)}
                    </p>
                    <p className="font-mono text-[10px] text-mist-500">
                      {formatBytes(project.total_bytes)}
                    </p>
                  </td>
                  <td className="px-5 py-4 text-xs text-mist-300">
                    {formatDate(project.created_at)}
                  </td>
                  <td className="px-5 py-4">
                    {project.latest_scan ? (
                      <Link
                        to={`/scans/${project.latest_scan.id}`}
                        className="inline-flex flex-col items-start gap-1"
                      >
                        <ScanStatusBadge status={project.latest_scan.status} />
                        <span className="font-mono text-[10px] text-mist-500">
                          {project.latest_scan.progress}%
                        </span>
                      </Link>
                    ) : (
                      <span className="text-xs text-mist-500">尚未扫描</span>
                    )}
                  </td>
                  <td className="px-5 py-4">
                    <RiskCell project={project} />
                  </td>
                  <td className="px-5 py-4 text-right">
                    <Link
                      to={`/projects/${project.id}`}
                      className="inline-flex items-center gap-1 text-xs font-medium text-signal-300 transition hover:text-signal-200"
                    >
                      详情
                      <ArrowUpRight size={13} aria-hidden="true" />
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="space-y-3 md:hidden">
        {projects.map((project) => (
          <Link
            key={project.id}
            to={`/projects/${project.id}`}
            className="panel-interactive block p-4"
          >
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="truncate text-sm font-medium text-mist-100">{project.name}</p>
                <p className="mt-0.5 truncate text-xs text-mist-500">
                  {project.description ?? '没有项目描述'}
                </p>
              </div>
              {project.latest_scan ? (
                <ScanStatusBadge status={project.latest_scan.status} />
              ) : (
                <span className="text-[11px] text-mist-500">尚未扫描</span>
              )}
            </div>
            <div className="mt-3">
              <StackTags technologies={project.top_technologies} />
            </div>
            <div className="mt-3 flex items-center justify-between border-t border-white/[0.06] pt-2 font-mono text-[10px] text-mist-500">
              <span>
                {formatNumber(project.file_count)} 文件 · {formatBytes(project.total_bytes)}
              </span>
              <span>严重/高危 {project.latest_scan ? <RiskCell project={project} /> : '—'}</span>
            </div>
          </Link>
        ))}
      </div>
    </>
  )
}
