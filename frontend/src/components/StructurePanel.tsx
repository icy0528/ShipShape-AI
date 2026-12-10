import type { ReactNode } from 'react'
import {
  AlertTriangle,
  Boxes,
  Copy,
  Files,
  GitBranch,
  Layers,
  ScanLine,
} from 'lucide-react'

import type { Finding, StructureProfile } from '../types/scan'
import { formatNumber } from '../utils/format'

const LAYER_LABELS: Record<string, string> = {
  controller: '入口层',
  service: '服务层',
  repository: '数据访问层',
  domain: '领域层',
}

const STATUS_LABELS: Record<string, string> = {
  completed: '已完成',
  partial: '部分完成',
  skipped: '未执行',
  failed: '执行失败',
  not_run: '尚未运行',
}

interface StructurePanelProps {
  profile: StructureProfile | null | undefined
  findings: Finding[]
  onSelectFinding: (finding: Finding) => void
  onOpenFindings: () => void
}

function Metric({
  label,
  value,
  hint,
  icon,
}: {
  label: string
  value: number | string
  hint: string
  icon: ReactNode
}) {
  return (
    <div className="rounded-lg border border-white/[0.06] bg-ink-900/35 px-3 py-2.5">
      <p className="flex items-center gap-1 text-[9px] uppercase tracking-[0.12em] text-mist-500">
        {icon}
        {label}
      </p>
      <p className="mt-1 font-mono text-lg font-semibold text-mist-100">
        {typeof value === 'number' ? formatNumber(value) : value}
      </p>
      <p className="mt-0.5 text-[9px] leading-snug text-mist-500">{hint}</p>
    </div>
  )
}

export function StructurePanel({
  profile,
  findings,
  onSelectFinding,
  onOpenFindings,
}: StructurePanelProps) {
  if (!profile) {
    return (
      <div className="rounded-lg border border-dashed border-white/10 px-4 py-5 text-[11px] leading-relaxed text-mist-500">
        结构检查尚未运行或该扫描早于结构检查功能。重新扫描后，这里会展示模块依赖、
        推测分层、重复代码块与疑似未使用函数。
      </div>
    )
  }

  const status = profile.status
  const incomplete = status === 'partial' || status === 'failed' || profile.truncated
  const layers = Object.entries(profile.layers)

  return (
    <div className="space-y-3 rounded-xl border border-white/[0.07] bg-ink-900/30 p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="flex items-center gap-1.5 text-xs font-semibold text-mist-100">
            <ScanLine size={13} className="text-signal-300" aria-hidden="true" />
            结构检查
          </h2>
          <p className="mt-1 text-[10px] leading-relaxed text-mist-500">
            确定性结果，只读取源码；
            {profile.config_confirmed
              ? `按已确认的项目约定 v${profile.config_version ?? 0} 判定越层依赖。`
              : '当前使用内置默认或草稿约定，越层结果只作为建议。'}
          </p>
        </div>
        <span
          className={[
            'rounded border px-1.5 py-0.5 text-[9px]',
            incomplete
              ? 'border-amber-400/25 bg-amber-400/[0.05] text-amber-200'
              : 'border-emerald-400/20 bg-emerald-400/[0.04] text-emerald-200',
          ].join(' ')}
        >
          {STATUS_LABELS[status] ?? status}
        </span>
      </div>

      <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-3 xl:grid-cols-6">
        <Metric
          label="扫描文件"
          value={profile.files_scanned}
          hint={profile.languages.join(' / ') || '未识别语言'}
          icon={<Files size={10} />}
        />
        <Metric
          label="模块 / 类型"
          value={profile.modules}
          hint="参与依赖图的节点"
          icon={<Boxes size={10} />}
        />
        <Metric
          label="依赖边"
          value={profile.dependencies}
          hint="项目内静态依赖"
          icon={<GitBranch size={10} />}
        />
        <Metric
          label="推测分层"
          value={layers.length}
          hint="按包名/注解推断"
          icon={<Layers size={10} />}
        />
        <Metric
          label="重复簇"
          value={profile.duplicate_clusters}
          hint="归一化后完全重复"
          icon={<Copy size={10} />}
        />
        <Metric
          label="疑似死代码"
          value={profile.dead_code_candidates}
          hint="无静态引用，需确认"
          icon={<AlertTriangle size={10} />}
        />
      </div>

      {layers.length > 0 ? (
        <div className="flex flex-wrap gap-1">
          {layers.map(([layer, count]) => (
            <span
              key={layer}
              className="rounded border border-signal-400/20 bg-signal-400/[0.04] px-1.5 py-0.5 text-[9px] text-signal-200"
            >
              {LAYER_LABELS[layer] ?? layer} · {count}
            </span>
          ))}
        </div>
      ) : null}

      {incomplete ? (
        <div className="flex items-start gap-2 rounded-md border border-amber-400/20 bg-amber-400/[0.04] px-2.5 py-2 text-[10px] leading-relaxed text-amber-200">
          <AlertTriangle size={12} className="mt-0.5 shrink-0" aria-hidden="true" />
          结构检查未完整覆盖：{status === 'failed' ? '分析器执行失败' : '存在未解析文件或结果上限'}，
          报告中的“未验证项”会保留该限制。
        </div>
      ) : null}

      {findings.length > 0 ? (
        <div>
          <div className="flex items-center justify-between">
            <p className="eyebrow">结构类问题</p>
            <button
              type="button"
              className="text-[10px] text-signal-300 hover:text-signal-200"
              onClick={onOpenFindings}
            >
              查看全部 {findings.length} 条
            </button>
          </div>
          <div className="mt-1.5 space-y-1">
            {findings.slice(0, 4).map((finding) => (
              <button
                key={finding.id}
                type="button"
                onClick={() => onSelectFinding(finding)}
                className="flex w-full items-center gap-2 rounded border border-white/[0.05] px-2 py-1.5 text-left hover:border-white/15"
              >
                <span className="font-mono text-[9px] text-mist-500">
                  {finding.severity}
                </span>
                <span className="line-clamp-1 text-[10px] text-mist-300">
                  {finding.title}
                </span>
                <span className="ml-auto shrink-0 font-mono text-[9px] text-mist-500">
                  {finding.file_path ?? '项目级'}
                </span>
              </button>
            ))}
          </div>
        </div>
      ) : (
        <p className="text-[10px] text-mist-500">
          本次扫描没有结构类 Finding。0 条不代表结构健康，请同时查看覆盖限制。
        </p>
      )}

      {profile.limitations.length > 0 ? (
        <div>
          <p className="eyebrow">检查限制</p>
          <ul className="mt-1 space-y-1 text-[10px] leading-relaxed text-mist-500">
            {profile.limitations.slice(0, 4).map((item) => (
              <li key={item}>· {item}</li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  )
}
