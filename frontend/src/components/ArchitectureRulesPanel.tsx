import { useEffect, useMemo, useState } from 'react'
import {
  CheckCircle2,
  Loader2,
  Plus,
  Save,
  Settings2,
  Trash2,
  Wand2,
} from 'lucide-react'

import { ApiError } from '../api/client'
import {
  useArchitectureRules,
  useConfirmArchitectureRules,
  useSaveArchitectureRules,
} from '../hooks/useProjects'
import type {
  ArchitectureEdge,
  ArchitectureLayer,
  ArchitectureRuleUpdate,
} from '../types/project'

const LAYERS: Array<{ key: ArchitectureLayer; label: string; hint: string }> = [
  { key: 'controller', label: '入口层', hint: 'app/api、controller、routes' },
  { key: 'service', label: '服务层', hint: 'app/services、usecase' },
  { key: 'repository', label: '数据访问层', hint: 'app/repositories、dao' },
  { key: 'domain', label: '领域层', hint: 'app/domain、models' },
]

const LAYER_LABELS: Record<ArchitectureLayer, string> = {
  controller: '入口层',
  service: '服务层',
  repository: '数据访问层',
  domain: '领域层',
}

const THREE_LAYER_ALLOWED: ArchitectureEdge[] = [
  ['controller', 'service'],
  ['service', 'repository'],
  ['controller', 'domain'],
  ['service', 'domain'],
]

const SUGGESTED_PREFIX: Record<ArchitectureLayer, string> = {
  controller: 'app/api',
  service: 'app/services',
  repository: 'app/repositories',
  domain: 'app/domain',
}

function emptyLayers(): Record<ArchitectureLayer, string> {
  return { controller: '', service: '', repository: '', domain: '' }
}

interface ArchitectureRulesPanelProps {
  projectId: string
  inferredLayers: string[]
}

export function ArchitectureRulesPanel({
  projectId,
  inferredLayers,
}: ArchitectureRulesPanelProps) {
  const rulesQuery = useArchitectureRules(projectId)
  const save = useSaveArchitectureRules(projectId)
  const confirm = useConfirmArchitectureRules(projectId)
  const data = rulesQuery.data

  const [architectureType, setArchitectureType] = useState<'three_layer' | 'custom'>(
    'three_layer',
  )
  const [layerInputs, setLayerInputs] = useState(emptyLayers)
  const [forbidden, setForbidden] = useState<ArchitectureEdge[]>([])

  useEffect(() => {
    if (!data) return
    setArchitectureType(data.architecture_type)
    setLayerInputs({
      controller: (data.layers.controller ?? []).join(', '),
      service: (data.layers.service ?? []).join(', '),
      repository: (data.layers.repository ?? []).join(', '),
      domain: (data.layers.domain ?? []).join(', '),
    })
    setForbidden(data.forbidden_edges)
  }, [data])

  const payload = useMemo<ArchitectureRuleUpdate>(() => {
    const layers: ArchitectureRuleUpdate['layers'] = {}
    for (const { key } of LAYERS) {
      const values = layerInputs[key]
        .split(/[,，\s]+/)
        .map((item) => item.trim())
        .filter(Boolean)
      if (values.length > 0) layers[key] = values
    }
    return {
      architecture_type: architectureType,
      layers,
      allowed_edges: architectureType === 'three_layer' ? THREE_LAYER_ALLOWED : [],
      forbidden_edges: forbidden,
    }
  }, [architectureType, layerInputs, forbidden])

  const busy = save.isPending || confirm.isPending
  const error =
    save.error instanceof ApiError
      ? save.error.message
      : confirm.error instanceof ApiError
        ? confirm.error.message
        : rulesQuery.error instanceof ApiError
          ? rulesQuery.error.message
          : null

  const status = !data?.exists
    ? { label: '未配置 · 使用内置默认', tone: 'text-amber-200 border-amber-400/25 bg-amber-400/[0.05]' }
    : data.status === 'confirmed'
      ? {
          label: `已确认 · v${data.version}`,
          tone: 'text-emerald-200 border-emerald-400/20 bg-emerald-400/[0.04]',
        }
      : {
          label: '草稿 · 仅作为建议',
          tone: 'text-signal-200 border-signal-400/20 bg-signal-400/[0.04]',
        }

  const fillInferred = () => {
    setLayerInputs((previous) => {
      const next = { ...previous }
      for (const layer of inferredLayers as ArchitectureLayer[]) {
        if (!next[layer]) next[layer] = SUGGESTED_PREFIX[layer]
      }
      return next
    })
  }

  const addForbidden = () => {
    const exists = (edge: ArchitectureEdge) =>
      forbidden.some(([source, target]) => source === edge[0] && target === edge[1])
    const source =
      (['controller', 'service', 'repository', 'domain'] as ArchitectureLayer[]).find(
        (layer) => !exists([layer, 'repository']),
      ) ?? 'controller'
    setForbidden((previous) => [...previous, [source, 'repository']])
  }

  const handleSave = async () => {
    try {
      await save.mutateAsync(payload)
    } catch {
      /* error rendered below */
    }
  }

  const handleConfirm = async () => {
    try {
      await save.mutateAsync(payload)
      await confirm.mutateAsync()
    } catch {
      /* error rendered below */
    }
  }

  return (
    <div className="space-y-3 rounded-xl border border-white/[0.07] bg-ink-900/30 p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="flex items-center gap-1.5 text-xs font-semibold text-mist-100">
            <Settings2 size={13} className="text-signal-300" aria-hidden="true" />
            架构约定
          </h2>
          <p className="mt-1 text-[10px] leading-relaxed text-mist-500">
            未确认的约定只输出建议；确认后，后续扫描才会把越层依赖判为违规。
          </p>
        </div>
        <span className={`rounded border px-1.5 py-0.5 text-[9px] ${status.tone}`}>
          {status.label}
        </span>
      </div>

      {rulesQuery.isLoading ? (
        <p className="text-[10px] text-mist-500">正在读取架构约定…</p>
      ) : (
        <>
          <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
            {LAYERS.map((layer) => (
              <label key={layer.key} className="block">
                <span className="text-[9px] uppercase tracking-[0.12em] text-mist-500">
                  {layer.label}
                </span>
                <input
                  value={layerInputs[layer.key]}
                  onChange={(event) =>
                    setLayerInputs((previous) => ({
                      ...previous,
                      [layer.key]: event.target.value,
                    }))
                  }
                  placeholder={layer.hint}
                  className="mt-1 w-full rounded border border-white/10 bg-ink-950/40 px-2 py-1.5 font-mono text-[10px] text-mist-200 outline-none placeholder:text-mist-600 focus:border-signal-400/40"
                />
              </label>
            ))}
          </div>

          {inferredLayers.length > 0 ? (
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-[9px] text-mist-500">本次扫描推测：</span>
              {inferredLayers.map((layer) => (
                <span
                  key={layer}
                  className="rounded border border-white/10 px-1.5 py-0.5 text-[9px] text-mist-400"
                >
                  {LAYER_LABELS[layer as ArchitectureLayer] ?? layer}
                </span>
              ))}
              <button
                type="button"
                onClick={fillInferred}
                className="flex items-center gap-1 text-[9px] text-signal-300 hover:text-signal-200"
              >
                <Wand2 size={10} aria-hidden="true" />
                填入推荐前缀
              </button>
            </div>
          ) : null}

          <div>
            <p className="eyebrow">禁止依赖</p>
            <div className="mt-1 space-y-1">
              {forbidden.length === 0 ? (
                <p className="text-[10px] text-mist-500">
                  未声明禁止依赖；确认后不会产生越层违规。
                </p>
              ) : (
                forbidden.map(([source, target], index) => (
                  <div key={`${source}-${target}-${index}`} className="flex items-center gap-1.5">
                    <select
                      value={source}
                      onChange={(event) =>
                        setForbidden((previous) =>
                          previous.map((edge, position) =>
                            position === index
                              ? [event.target.value as ArchitectureLayer, edge[1]]
                              : edge,
                          ),
                        )
                      }
                      className="rounded border border-white/10 bg-ink-950/40 px-1.5 py-1 text-[10px] text-mist-200"
                    >
                      {LAYERS.map((layer) => (
                        <option key={layer.key} value={layer.key}>
                          {layer.label}
                        </option>
                      ))}
                    </select>
                    <span className="text-[10px] text-mist-500">→</span>
                    <select
                      value={target}
                      onChange={(event) =>
                        setForbidden((previous) =>
                          previous.map((edge, position) =>
                            position === index
                              ? [edge[0], event.target.value as ArchitectureLayer]
                              : edge,
                          ),
                        )
                      }
                      className="rounded border border-white/10 bg-ink-950/40 px-1.5 py-1 text-[10px] text-mist-200"
                    >
                      {LAYERS.map((layer) => (
                        <option key={layer.key} value={layer.key}>
                          {layer.label}
                        </option>
                      ))}
                    </select>
                    <button
                      type="button"
                      onClick={() =>
                        setForbidden((previous) =>
                          previous.filter((_, position) => position !== index),
                        )
                      }
                      className="rounded p-1 text-mist-500 hover:text-rose-300"
                      aria-label="删除该禁止依赖"
                    >
                      <Trash2 size={11} />
                    </button>
                  </div>
                ))
              )}
            </div>
            <button
              type="button"
              onClick={addForbidden}
              className="mt-1.5 flex items-center gap-1 text-[10px] text-signal-300 hover:text-signal-200"
            >
              <Plus size={11} aria-hidden="true" />
              添加禁止依赖
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <select
              value={architectureType}
              onChange={(event) =>
                setArchitectureType(event.target.value as 'three_layer' | 'custom')
              }
              className="rounded border border-white/10 bg-ink-950/40 px-2 py-1.5 text-[10px] text-mist-200"
            >
              <option value="three_layer">三层架构预设</option>
              <option value="custom">自定义</option>
            </select>
            <button
              type="button"
              onClick={handleSave}
              disabled={busy}
              className="btn-ghost flex items-center gap-1 px-3 py-1.5 text-[10px]"
            >
              {save.isPending ? (
                <Loader2 size={11} className="animate-spin" aria-hidden="true" />
              ) : (
                <Save size={11} aria-hidden="true" />
              )}
              保存草稿
            </button>
            <button
              type="button"
              onClick={handleConfirm}
              disabled={busy}
              className="btn-primary flex items-center gap-1 px-3 py-1.5 text-[10px]"
            >
              {confirm.isPending ? (
                <Loader2 size={11} className="animate-spin" aria-hidden="true" />
              ) : (
                <CheckCircle2 size={11} aria-hidden="true" />
              )}
              保存并确认生效
            </button>
          </div>

          {error ? <p className="text-[10px] text-rose-300">{error}</p> : null}
          <p className="text-[9px] leading-relaxed text-mist-500">
            约定变更只影响之后的新扫描；旧扫描保留当时的规则版本。未匹配层前缀的模块不参与越层判定。
          </p>
        </>
      )}
    </div>
  )
}
