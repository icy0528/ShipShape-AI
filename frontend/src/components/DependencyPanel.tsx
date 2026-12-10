import { formatNumber } from '../utils/format'
import type { DependencyProfile } from '../types/scan'

const STATUS_LABELS: Record<string, string> = {
  completed: '已完成',
  partial: '部分完成',
  skipped: '未执行',
  failed: '失败',
}

const SEVERITY_LABELS: Record<string, string> = {
  critical: '严重',
  high: '高',
  medium: '中',
  low: '低',
  info: '提示',
}

interface DependencyPanelProps {
  profile: DependencyProfile | null
  onDownloadSbom: () => void
  downloading: boolean
  error?: string | null
}

export function DependencyPanel({
  profile,
  onDownloadSbom,
  downloading,
  error,
}: DependencyPanelProps) {
  if (!profile) {
    return (
      <section className="rounded-lg border border-white/[0.06] p-4">
        <h2 className="text-sm font-semibold text-mist-100">依赖与供应链</h2>
        <p className="mt-2 text-xs text-mist-400">
          尚未生成依赖清单。确认项目包含 requirements.txt、pyproject.toml、
          package-lock.json 或 pom.xml 后重新扫描。
        </p>
      </section>
    )
  }

  const severityEntries = Object.entries(profile.severity_counts ?? {}).filter(
    ([, count]) => count > 0,
  )
  const ecosystems = Object.entries(profile.ecosystems ?? {})
  const licenses = Object.entries(profile.licenses ?? {}).slice(0, 8)

  return (
    <section className="rounded-lg border border-white/[0.06] p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-mist-100">依赖与供应链</h2>
          <p className="mt-1 text-xs text-mist-500">
            {STATUS_LABELS[profile.status] ?? profile.status} · 数据源{' '}
            {profile.advisory_source}
            {profile.advisory_generated_at
              ? ` · 快照 ${profile.advisory_generated_at.slice(0, 10)}`
              : ''}
          </p>
        </div>
        <button
          type="button"
          onClick={onDownloadSbom}
          disabled={downloading}
          className="rounded-md border border-white/[0.12] px-3 py-1.5 text-xs text-mist-200 transition hover:border-white/25 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {downloading ? '导出中…' : '下载 SBOM'}
        </button>
      </div>
      {error ? <p className="mt-2 text-[11px] text-rose-300">{error}</p> : null}

      <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Metric label="依赖包" value={profile.packages} />
        <Metric label="漏洞" value={profile.vulnerabilities} />
        <Metric label="未锁定" value={profile.unpinned} />
        <Metric label="清单" value={profile.manifests.length} />
      </div>

      {severityEntries.length > 0 ? (
        <div className="mt-4 flex flex-wrap gap-2">
          {severityEntries.map(([severity, count]) => (
            <span
              key={severity}
              className="rounded border border-amber-400/25 bg-amber-400/10 px-2 py-1 text-[11px] text-amber-200"
            >
              {SEVERITY_LABELS[severity] ?? severity} {formatNumber(count)}
            </span>
          ))}
        </div>
      ) : (
        <p className="mt-4 text-xs text-emerald-300">未发现已知依赖漏洞。</p>
      )}

      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        <div>
          <p className="text-[11px] uppercase tracking-wide text-mist-500">生态</p>
          <p className="mt-1 text-xs text-mist-300">
            {ecosystems.length > 0
              ? ecosystems.map(([name, count]) => `${name} ${count}`).join(' · ')
              : '未识别'}
          </p>
        </div>
        <div>
          <p className="text-[11px] uppercase tracking-wide text-mist-500">许可证</p>
          <p className="mt-1 text-xs text-mist-300">
            {licenses.length > 0
              ? licenses.map(([name, count]) => `${name} ×${count}`).join(' · ')
              : '清单未提供许可证元数据'}
          </p>
        </div>
      </div>

      <div className="mt-4">
        <p className="text-[11px] uppercase tracking-wide text-mist-500">清单</p>
        <p className="mt-1 break-all font-mono text-[11px] text-mist-400">
          {profile.manifests.slice(0, 6).join(', ')}
          {profile.manifests.length > 6
            ? ` 等 ${profile.manifests.length} 个`
            : ''}
        </p>
      </div>

      {profile.deny_licenses.length > 0 ? (
        <p className="mt-3 text-[11px] text-mist-400">
          禁止许可证策略：{profile.deny_licenses.join(', ')}
        </p>
      ) : null}

      {profile.limitations.length > 0 ? (
        <ul className="mt-4 space-y-1 border-t border-white/[0.06] pt-3 text-[11px] text-mist-500">
          {profile.limitations.map((item) => (
            <li key={item}>· {item}</li>
          ))}
        </ul>
      ) : null}
    </section>
  )
}

function Metric({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-md border border-white/[0.06] px-3 py-2">
      <p className="text-[10px] uppercase tracking-wide text-mist-500">{label}</p>
      <p className="mt-1 text-lg font-semibold text-mist-100">
        {formatNumber(value)}
      </p>
    </div>
  )
}
