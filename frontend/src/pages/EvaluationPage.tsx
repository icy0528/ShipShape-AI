import {
  AlertTriangle,
  CheckCircle2,
  FlaskConical,
  Gauge,
  Loader2,
  RefreshCw,
} from 'lucide-react'

import { useStructureEvaluation } from '../hooks/useEvaluation'
import type { RuleEvaluation, SampleEvaluation } from '../types/evaluation'
import { formatDate, formatNumber } from '../utils/format'

const CATEGORY_LABELS: Record<string, string> = {
  architecture: '架构',
  maintainability: '可维护性',
}

const ROLE_LABELS: Record<string, string> = {
  positive: '正样本',
  control: '对照样本',
}

function metricPercent(value: number | null): string {
  return value === null ? '—' : `${(value * 100).toFixed(1)}%`
}

function metricTone(value: number | null): string {
  if (value === null) return 'text-mist-500'
  if (value >= 0.95) return 'text-emerald-300'
  if (value >= 0.8) return 'text-amber-300'
  return 'text-rose-300'
}

function MetricCell({ value }: { value: number | null }) {
  return (
    <span className={`font-mono text-[11px] ${metricTone(value)}`}>
      {metricPercent(value)}
    </span>
  )
}

function SummaryCard({
  label,
  value,
  hint,
}: {
  label: string
  value: string
  hint: string
}) {
  return (
    <div className="rounded-lg border border-white/[0.06] bg-white/[0.02] px-3 py-2.5">
      <p className="eyebrow">{label}</p>
      <p className="mt-1 font-mono text-lg leading-none text-mist-100">{value}</p>
      <p className="mt-1 text-[9px] text-mist-500">{hint}</p>
    </div>
  )
}

function RuleRow({ rule }: { rule: RuleEvaluation }) {
  return (
    <tr className="border-t border-white/[0.05]">
      <td className="py-2 pr-3">
        <p className="text-[11px] font-medium text-mist-100">{rule.title}</p>
        <p className="mt-0.5 font-mono text-[9px] text-mist-500">{rule.rule_id}</p>
      </td>
      <td className="px-2 py-2 text-[10px] text-mist-400">
        {CATEGORY_LABELS[rule.category] ?? rule.category}
      </td>
      <td className="px-2 py-2 text-right font-mono text-[11px] text-mist-300">
        {rule.expected}
      </td>
      <td className="px-2 py-2 text-right font-mono text-[11px] text-mist-300">
        {rule.detected}
      </td>
      <td className="px-2 py-2 text-right font-mono text-[11px] text-mist-300">
        {rule.true_positives}
      </td>
      <td className="px-2 py-2 text-right font-mono text-[11px] text-rose-300/80">
        {rule.false_positives}
      </td>
      <td className="px-2 py-2 text-right font-mono text-[11px] text-amber-300/80">
        {rule.false_negatives}
      </td>
      <td className="px-2 py-2 text-right">
        <MetricCell value={rule.precision} />
      </td>
      <td className="px-2 py-2 text-right">
        <MetricCell value={rule.recall} />
      </td>
      <td className="px-2 py-2 text-right">
        <MetricCell value={rule.f1} />
      </td>
    </tr>
  )
}

function refText(ref: { rule_id: string; file_path: string | null }): string {
  return ref.file_path ? `${ref.rule_id} · ${ref.file_path}` : ref.rule_id
}

function SampleRow({ sample }: { sample: SampleEvaluation }) {
  const passed = sample.status === 'passed'
  return (
    <div className="rounded-md border border-white/[0.05] px-3 py-2">
      <div className="flex flex-wrap items-center gap-2">
        <span
          className={`inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[9px] ${
            passed
              ? 'border-emerald-400/20 bg-emerald-400/[0.04] text-emerald-200'
              : 'border-rose-400/25 bg-rose-400/[0.05] text-rose-200'
          }`}
        >
          {passed ? (
            <CheckCircle2 size={10} aria-hidden="true" />
          ) : (
            <AlertTriangle size={10} aria-hidden="true" />
          )}
          {passed ? '通过' : '未通过'}
        </span>
        <span className="font-mono text-[10px] text-mist-200">{sample.id}</span>
        <span className="rounded border border-white/10 bg-white/[0.03] px-1 py-0.5 text-[9px] text-mist-500">
          {ROLE_LABELS[sample.role] ?? sample.role}
        </span>
        <span className="ml-auto font-mono text-[9px] text-mist-500">
          期望 {sample.expected} · 检出 {sample.detected} · 命中 {sample.true_positives}
        </span>
      </div>
      {sample.error ? (
        <p className="mt-1 text-[10px] text-rose-300">{sample.error}</p>
      ) : null}
      {sample.false_positives.length > 0 ? (
        <p className="mt-1 text-[9px] leading-relaxed text-rose-300/80">
          误报：{sample.false_positives.map(refText).join('；')}
        </p>
      ) : null}
      {sample.false_negatives.length > 0 ? (
        <p className="mt-1 text-[9px] leading-relaxed text-amber-300/80">
          漏报：{sample.false_negatives.map(refText).join('；')}
        </p>
      ) : null}
    </div>
  )
}

export default function EvaluationPage() {
  const query = useStructureEvaluation()
  const report = query.data

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="eyebrow">Rule quality</p>
          <h1 className="mt-1 flex items-center gap-2 text-xl font-semibold tracking-tight text-mist-100">
            <Gauge size={19} className="text-signal-300" aria-hidden="true" />
            规则准确率
          </h1>
          <p className="mt-1 max-w-2xl text-xs leading-relaxed text-mist-500">
            在人工标注的最小样本集上运行确定性结构分析器，按规则统计精确率、召回率与
            F1。指标用于回归观察，不代表生产仓库的绝对准确率。
          </p>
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
          重新评测
        </button>
      </header>

      {query.isLoading ? (
        <div className="space-y-2">
          <div className="h-24 animate-pulse rounded-lg bg-white/[0.03]" />
          <div className="h-64 animate-pulse rounded-lg bg-white/[0.03]" />
        </div>
      ) : query.isError ? (
        <div className="panel px-5 py-4">
          <p className="flex items-center gap-2 text-xs text-rose-300">
            <AlertTriangle size={14} aria-hidden="true" />
            无法加载评测结果：{query.error instanceof Error ? query.error.message : '未知错误'}
          </p>
        </div>
      ) : report ? (
        <>
          <section className="panel px-5 py-4">
            <div className="flex flex-wrap items-center gap-2 text-[10px] text-mist-500">
              <span className="inline-flex items-center gap-1 rounded border border-signal-400/25 bg-signal-400/[0.05] px-1.5 py-0.5 font-mono text-signal-200">
                <FlaskConical size={11} aria-hidden="true" />
                {report.dataset} v{report.version}
              </span>
              <span>{report.samples} 个样本</span>
              <span>·</span>
              <span>{formatNumber(report.total_expected)} 条标注</span>
              <span>·</span>
              <span>{report.duration_ms} ms</span>
              <span className="ml-auto">生成于 {formatDate(report.generated_at)}</span>
            </div>
            <p className="mt-2 text-[11px] leading-relaxed text-mist-400">
              {report.description}
            </p>

            <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
              <SummaryCard
                label="精确率"
                value={metricPercent(report.precision)}
                hint="命中 / 全部检出"
              />
              <SummaryCard
                label="召回率"
                value={metricPercent(report.recall)}
                hint="命中 / 全部标注"
              />
              <SummaryCard
                label="F1"
                value={metricPercent(report.f1)}
                hint="精确率与召回率调和"
              />
              <SummaryCard
                label="准确率"
                value={metricPercent(report.accuracy)}
                hint="命中 / 标注与检出去重"
              />
              <SummaryCard
                label="TP / FP / FN"
                value={`${report.true_positives} / ${report.false_positives} / ${report.false_negatives}`}
                hint="命中 / 误报 / 漏报"
              />
            </div>
          </section>

          <section className="panel px-5 py-4">
            <h2 className="text-sm font-semibold text-mist-100">按类别统计</h2>
            <div className="mt-2 grid gap-2 sm:grid-cols-2">
              {report.categories.map((category) => (
                <div
                  key={category.category}
                  className="rounded-md border border-white/[0.05] px-3 py-2.5"
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="text-[11px] font-medium text-mist-100">
                      {CATEGORY_LABELS[category.category] ?? category.category}
                    </p>
                    <span className="font-mono text-[9px] text-mist-500">
                      标注 {category.expected} · 检出 {category.detected} · 误报{' '}
                      {category.false_positives} · 漏报 {category.false_negatives}
                    </span>
                  </div>
                  <div className="mt-2 grid grid-cols-3 gap-2">
                    <div>
                      <p className="eyebrow">精确率</p>
                      <p className={`mt-0.5 font-mono text-sm ${metricTone(category.precision)}`}>
                        {metricPercent(category.precision)}
                      </p>
                    </div>
                    <div>
                      <p className="eyebrow">召回率</p>
                      <p className={`mt-0.5 font-mono text-sm ${metricTone(category.recall)}`}>
                        {metricPercent(category.recall)}
                      </p>
                    </div>
                    <div>
                      <p className="eyebrow">F1</p>
                      <p className={`mt-0.5 font-mono text-sm ${metricTone(category.f1)}`}>
                        {metricPercent(category.f1)}
                      </p>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </section>

          <section className="panel overflow-hidden">
            <header className="border-b border-white/[0.06] px-5 py-3">
              <h2 className="text-sm font-semibold text-mist-100">按规则统计</h2>
              <p className="mt-0.5 text-[10px] text-mist-500">
                无样本或无检出的规则显示“—”，避免把未覆盖误读为满分。
              </p>
            </header>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[860px] border-collapse px-5 text-left">
                <thead>
                  <tr className="text-[9px] uppercase tracking-[0.12em] text-mist-500">
                    <th className="py-2 pr-3 font-medium">规则</th>
                    <th className="px-2 py-2 font-medium">类别</th>
                    <th className="px-2 py-2 text-right font-medium">标注</th>
                    <th className="px-2 py-2 text-right font-medium">检出</th>
                    <th className="px-2 py-2 text-right font-medium">命中</th>
                    <th className="px-2 py-2 text-right font-medium">误报</th>
                    <th className="px-2 py-2 text-right font-medium">漏报</th>
                    <th className="px-2 py-2 text-right font-medium">精确率</th>
                    <th className="px-2 py-2 text-right font-medium">召回率</th>
                    <th className="px-2 py-2 text-right font-medium">F1</th>
                  </tr>
                </thead>
                <tbody className="px-5">
                  {report.rules.map((rule) => (
                    <RuleRow key={rule.rule_id} rule={rule} />
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="panel px-5 py-4">
            <h2 className="text-sm font-semibold text-mist-100">样本结果</h2>
            <div className="mt-2 grid gap-2 lg:grid-cols-2">
              {report.sample_results.map((sample) => (
                <SampleRow key={sample.id} sample={sample} />
              ))}
            </div>
          </section>

          <section className="panel px-5 py-4">
            <h2 className="text-sm font-semibold text-mist-100">评测限制</h2>
            <ul className="mt-2 space-y-1 text-[11px] leading-relaxed text-mist-500">
              {report.limitations.map((item) => (
                <li key={item}>· {item}</li>
              ))}
            </ul>
          </section>
        </>
      ) : null}
    </div>
  )
}
