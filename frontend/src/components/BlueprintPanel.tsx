import { Layers3, Route, ShieldCheck } from 'lucide-react'

import type {
  ArchitectureBlueprint,
  BlueprintMiddleware,
  BlueprintStatus,
} from '../types/report'

const STATUS_META: Record<
  BlueprintStatus,
  { label: string; className: string }
> = {
  recommended: {
    label: '建议',
    className: 'border-emerald-400/25 bg-emerald-400/10 text-emerald-300',
  },
  conditional: {
    label: '条件性',
    className: 'border-amber-400/25 bg-amber-400/10 text-amber-300',
  },
  not_needed: {
    label: '暂不需要',
    className: 'border-white/10 bg-white/[0.03] text-mist-400',
  },
}

const PRIORITY_LABELS: Record<string, string> = {
  high: '高',
  medium: '中',
  low: '低',
}

function MiddlewareCard({ item }: { item: BlueprintMiddleware }) {
  return (
    <article className="rounded-lg border border-white/[0.07] bg-ink-900/30 p-4">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs font-semibold text-mist-100">{item.name}</span>
        <span
          className={`rounded-full border px-2 py-0.5 text-[10px] ${STATUS_META[item.status].className}`}
        >
          {STATUS_META[item.status].label}
        </span>
        <span className="font-mono text-[10px] text-mist-500">
          {item.category} · 优先级 {PRIORITY_LABELS[item.priority] ?? item.priority}
        </span>
      </div>
      <p className="mt-2 text-[11px] leading-relaxed text-mist-300">
        {item.rationale}
      </p>
      <p className="mt-2 text-[10px] text-mist-500">
        成本：{item.cost}
      </p>
      <details className="mt-2">
        <summary className="cursor-pointer list-none text-[11px] text-signal-300 [&::-webkit-details-marker]:hidden">
          条件、替代方案与证据
        </summary>
        <div className="mt-2 space-y-2 border-t border-white/[0.06] pt-2 text-[11px] leading-relaxed text-mist-400">
          <div>
            <p className="eyebrow">适用条件</p>
            <ul className="mt-1 space-y-1">
              {item.conditions.map((condition) => (
                <li key={condition}>· {condition}</li>
              ))}
            </ul>
          </div>
          <div>
            <p className="eyebrow">替代方案</p>
            <ul className="mt-1 space-y-1">
              {item.alternatives.map((alternative) => (
                <li key={alternative}>· {alternative}</li>
              ))}
            </ul>
          </div>
          <p className="font-mono text-[10px] text-mist-500">
            证据：{item.evidence.join(' · ') || '静态画像'}
          </p>
        </div>
      </details>
    </article>
  )
}

export function BlueprintPanel({ blueprint }: { blueprint: ArchitectureBlueprint }) {
  return (
    <section className="panel overflow-hidden">
      <header className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.06] px-5 py-4">
        <div className="flex items-center gap-2">
          <Layers3 size={15} className="text-signal-300" aria-hidden="true" />
          <h2 className="text-sm font-semibold text-mist-100">{blueprint.title}</h2>
          <span className="font-mono text-[10px] text-mist-500">
            v{blueprint.version}
          </span>
        </div>
        <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-mist-500">
          {blueprint.generator}
        </span>
      </header>

      <div className="space-y-5 px-5 py-4">
        <p className="text-xs leading-relaxed text-mist-300">{blueprint.summary}</p>

        <div className="grid gap-3 md:grid-cols-2">
          <div className="rounded-lg border border-white/[0.07] bg-white/[0.02] p-4">
            <p className="eyebrow">当前状态</p>
            <ul className="mt-2 space-y-1.5 text-[11px] leading-relaxed text-mist-300">
              {blueprint.current_state.map((item) => (
                <li key={item}>· {item}</li>
              ))}
            </ul>
          </div>
          <div className="rounded-lg border border-signal-400/20 bg-signal-400/[0.04] p-4">
            <p className="eyebrow">目标状态</p>
            <ul className="mt-2 space-y-1.5 text-[11px] leading-relaxed text-mist-300">
              {blueprint.target_state.map((item) => (
                <li key={item}>· {item}</li>
              ))}
            </ul>
          </div>
        </div>

        <div>
          <p className="eyebrow">架构原则</p>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {blueprint.principles.map((item) => (
              <span
                key={item}
                className="rounded-full border border-white/10 bg-white/[0.03] px-2.5 py-1 text-[10px] text-mist-300"
              >
                {item}
              </span>
            ))}
          </div>
        </div>

        <div className="space-y-2">
          {blueprint.layers.map((layer) => (
            <details
              key={layer.name}
              className="rounded-lg border border-white/[0.07] bg-ink-900/20 px-4 py-3"
            >
              <summary className="cursor-pointer list-none [&::-webkit-details-marker]:hidden">
                <span className="text-xs font-medium text-mist-100">
                  {layer.name}
                </span>
                <span className="ml-2 text-[11px] text-mist-500">
                  {layer.responsibility}
                </span>
              </summary>
              <div className="mt-3 grid gap-3 border-t border-white/[0.06] pt-3 text-[11px] leading-relaxed md:grid-cols-2">
                <div>
                  <p className="eyebrow">现状</p>
                  <p className="mt-1 text-mist-400">{layer.current_state}</p>
                </div>
                <div>
                  <p className="eyebrow">目标</p>
                  <p className="mt-1 text-mist-400">{layer.target_state}</p>
                </div>
                <div className="md:col-span-2">
                  <p className="eyebrow">动作</p>
                  <ul className="mt-1 space-y-1 text-mist-400">
                    {layer.actions.map((action) => (
                      <li key={action}>· {action}</li>
                    ))}
                  </ul>
                </div>
              </div>
            </details>
          ))}
        </div>

        <div>
          <div className="flex items-center gap-2">
            <ShieldCheck size={14} className="text-signal-300" aria-hidden="true" />
            <h3 className="text-xs font-semibold text-mist-100">
              条件性中间件建议
            </h3>
          </div>
          <p className="mt-1 text-[10px] leading-relaxed text-mist-500">
            不要求一次性引入全部组件；只有触发条件成立并有成本/回滚方案时才落地。
          </p>
          <div className="mt-3 grid gap-2">
            {blueprint.middleware.map((item) => (
              <MiddlewareCard key={item.key} item={item} />
            ))}
          </div>
        </div>

        <div>
          <div className="flex items-center gap-2">
            <Route size={14} className="text-signal-300" aria-hidden="true" />
            <h3 className="text-xs font-semibold text-mist-100">实施顺序</h3>
          </div>
          <ol className="mt-3 space-y-3">
            {blueprint.steps.map((step) => (
              <li key={step.order} className="flex gap-3">
                <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-signal-400/30 bg-signal-400/10 font-mono text-[10px] text-signal-200">
                  {step.order}
                </span>
                <div>
                  <p className="text-xs font-medium text-mist-100">{step.title}</p>
                  <p className="mt-1 text-[11px] leading-relaxed text-mist-400">
                    {step.description}
                  </p>
                  <p className="mt-1 text-[10px] leading-relaxed text-mist-500">
                    验收：{step.acceptance_criteria.join('；')}
                  </p>
                </div>
              </li>
            ))}
          </ol>
        </div>

        <div className="rounded-lg border border-amber-400/20 bg-amber-400/[0.04] px-4 py-3 text-[11px] leading-relaxed text-amber-100/80">
          <p className="font-medium">蓝图限制</p>
          <ul className="mt-1 space-y-1">
            {blueprint.limitations.map((item) => (
              <li key={item}>· {item}</li>
            ))}
          </ul>
        </div>
      </div>
    </section>
  )
}
