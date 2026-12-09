import { useEffect, useRef } from 'react'
import {
  AlertTriangle,
  ArrowUp,
  Bot,
  CheckCircle2,
  Loader2,
  MessageSquare,
  ShieldQuestion,
  Sparkles,
  X,
} from 'lucide-react'

import type { ChatMessage } from '../types/chat'
import type { Finding } from '../types/scan'
import { formatDate } from '../utils/format'

interface AssistantPanelProps {
  projectName: string
  language: string | null
  scanStatus: string | null
  aiEnabled: boolean | null
  messages: ChatMessage[]
  draft: string
  onDraftChange: (value: string) => void
  onSend: () => void
  sending: boolean
  loading: boolean
  error: string | null
  focusedFinding: Finding | null
  onClearFinding: () => void
  onPrefill: (value: string) => void
}

const QUICK_PROMPTS = [
  {
    label: '解释高风险问题',
    prompt: '请解释当前扫描中最需要优先处理的风险，并说明证据和影响。',
  },
  {
    label: '制定修复计划',
    prompt: '基于当前扫描结果，给出一个最小、可验证的修复顺序，并指出哪些动作需要审批。',
  },
  {
    label: '检查架构',
    prompt: '根据当前项目画像和已发现问题，指出最值得优先验证的架构风险与条件性改进。',
  },
]

export function AssistantPanel({
  projectName,
  language,
  scanStatus,
  aiEnabled,
  messages,
  draft,
  onDraftChange,
  onSend,
  sending,
  loading,
  error,
  focusedFinding,
  onClearFinding,
  onPrefill,
}: AssistantPanelProps) {
  const bottomRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [messages.length, sending])

  const submit = () => {
    if (!draft.trim() || sending) return
    onSend()
  }

  return (
    <aside className="flex min-h-[620px] flex-col overflow-hidden rounded-xl border border-white/[0.07] bg-ink-850/60">
      <header className="border-b border-white/[0.06] px-4 py-3">
        <div className="flex items-center gap-2">
          <span className="flex h-7 w-7 items-center justify-center rounded-md border border-signal-400/25 bg-signal-400/10 text-signal-300">
            <Bot size={15} aria-hidden="true" />
          </span>
          <div className="min-w-0">
            <p className="text-xs font-semibold text-mist-100">审查助手</p>
            <p className="truncate font-mono text-[9px] text-mist-500">
              {projectName} · {language || 'unknown'} · {scanStatus || '未扫描'}
            </p>
          </div>
          <span className="ml-auto rounded border border-white/10 px-1.5 py-0.5 font-mono text-[9px] text-mist-500">
            {messages.length} 条
          </span>
        </div>
      </header>

      <div className="flex-1 space-y-3 overflow-y-auto px-4 py-4">
        {aiEnabled === false ? (
          <div className="rounded-lg border border-amber-400/20 bg-amber-400/[0.05] px-3 py-2 text-[11px] leading-relaxed text-amber-200">
            AI 对话未启用。服务端未配置 LLM Provider；扫描、审批和报告仍可使用。
          </div>
        ) : null}

        {focusedFinding ? (
          <div className="rounded-lg border border-amber-400/20 bg-amber-400/[0.05] px-3 py-2">
            <div className="flex items-start gap-2">
              <ShieldQuestion size={14} className="mt-0.5 text-amber-300" aria-hidden="true" />
              <div className="min-w-0 flex-1">
                <p className="text-[11px] font-medium text-amber-200">
                  当前上下文：{focusedFinding.title}
                </p>
                <p className="mt-0.5 font-mono text-[9px] text-amber-300/70">
                  {focusedFinding.rule_id} · {focusedFinding.severity} ·{' '}
                  {focusedFinding.evidence_kind === 'inferred' ? 'AI 推断' : '工具证据'}
                </p>
              </div>
              <button
                type="button"
                onClick={onClearFinding}
                className="text-amber-300/60 hover:text-amber-200"
                aria-label="清除 Finding 上下文"
              >
                <X size={13} />
              </button>
            </div>
          </div>
        ) : null}

        {loading ? (
          <div className="flex items-center gap-2 text-xs text-mist-500">
            <Loader2 size={13} className="animate-spin" aria-hidden="true" />
            正在加载对话…
          </div>
        ) : null}

        {!loading && messages.length === 0 ? (
          <div className="rounded-lg border border-dashed border-white/10 px-4 py-5">
            <div className="flex items-center gap-2 text-signal-300">
              <Sparkles size={14} aria-hidden="true" />
              <p className="text-xs font-medium">从证据开始，而不是从猜测开始</p>
            </div>
            <p className="mt-2 text-[11px] leading-relaxed text-mist-400">
              这个对话只绑定当前项目和当前扫描。助手能读取有限的 Finding、项目画像和清单摘要，
              不会假装运行了测试，也不会直接修改文件。
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
              {QUICK_PROMPTS.map((item) => (
                <button
                  key={item.label}
                  type="button"
                  className="rounded-md border border-white/10 bg-white/[0.02] px-2.5 py-1.5 text-[10px] text-mist-300 transition hover:border-signal-400/30 hover:text-mist-100"
                  onClick={() => onPrefill(item.prompt)}
                >
                  {item.label}
                </button>
              ))}
            </div>
          </div>
        ) : null}

        {messages.map((message) => {
          const isUser = message.role === 'user'
          return (
            <article
              key={message.id}
              className={[
                'rounded-lg border px-3 py-2.5',
                isUser
                  ? 'ml-5 border-signal-400/15 bg-signal-400/[0.05]'
                  : 'mr-2 border-white/[0.07] bg-ink-900/60',
              ].join(' ')}
            >
              <div className="flex items-center gap-1.5">
                {isUser ? (
                  <MessageSquare size={11} className="text-signal-300" aria-hidden="true" />
                ) : (
                  <Bot size={11} className="text-signal-300" aria-hidden="true" />
                )}
                <span className="text-[10px] font-medium text-mist-300">
                  {isUser ? '你' : 'ShipShape 助手'}
                </span>
                <span className="ml-auto font-mono text-[9px] text-mist-500">
                  {formatDate(message.created_at)}
                </span>
              </div>
              <p className="mt-1.5 whitespace-pre-wrap break-words text-[12px] leading-relaxed text-mist-200">
                {message.content}
              </p>
              {!isUser && message.context?.provider ? (
                <p className="mt-1.5 inline-flex items-center gap-1 font-mono text-[9px] text-mist-500">
                  <CheckCircle2 size={10} aria-hidden="true" />
                  模型回答 · {message.context.provider}/{message.context.model}
                </p>
              ) : null}
            </article>
          )
        })}
        {sending ? (
          <div className="flex items-center gap-2 text-[11px] text-mist-500">
            <Loader2 size={12} className="animate-spin" aria-hidden="true" />
            AI 正在分析当前上下文…
          </div>
        ) : null}
        <div ref={bottomRef} />
      </div>

      {error ? (
        <div className="mx-4 mb-2 flex items-start gap-2 rounded-md border border-rose-400/20 bg-rose-500/[0.05] px-3 py-2 text-[10px] leading-relaxed text-rose-200">
          <AlertTriangle size={12} className="mt-0.5 shrink-0" aria-hidden="true" />
          {error}
        </div>
      ) : null}

      <div className="border-t border-white/[0.06] p-3">
        <div className="flex items-end gap-2 rounded-lg border border-white/10 bg-ink-950/60 px-2.5 py-2 focus-within:border-signal-400/40">
          <textarea
            className="min-h-10 max-h-32 flex-1 resize-none border-0 bg-transparent p-0 text-[12px] leading-relaxed text-mist-100 outline-none placeholder:text-mist-500"
            rows={2}
            value={draft}
            onChange={(event) => onDraftChange(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'Enter' && !event.shiftKey) {
                event.preventDefault()
                submit()
              }
            }}
            placeholder={
              aiEnabled === false
                ? 'AI 对话未启用'
                : '询问当前项目、Finding 或修复计划…'
            }
            disabled={sending || aiEnabled === false}
          />
          <button
            type="button"
            className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-signal-300 text-ink-950 transition hover:bg-signal-200 disabled:cursor-not-allowed disabled:opacity-40"
            onClick={submit}
            disabled={!draft.trim() || sending || aiEnabled === false}
            aria-label="发送消息"
          >
            {sending ? <Loader2 size={13} className="animate-spin" /> : <ArrowUp size={14} />}
          </button>
        </div>
        <p className="mt-1.5 text-[9px] text-mist-500">
          AI 回答基于有限上下文，不等同于安全结论。修复仍需审批。
        </p>
      </div>
    </aside>
  )
}
