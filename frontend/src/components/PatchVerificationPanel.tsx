import { FileCheck2, FlaskConical, GitBranch } from 'lucide-react'

import type { PatchRecord, Verification } from '../types/scan'

const PATCH_STATUS: Record<string, string> = {
  pending: 'border-white/10 text-mist-300',
  verified: 'border-emerald-400/25 bg-emerald-400/10 text-emerald-300',
  failed: 'border-rose-400/30 bg-rose-400/10 text-rose-300',
  skipped: 'border-white/10 text-mist-400',
}

const COMMAND_STATUS: Record<string, string> = {
  passed: 'text-emerald-300',
  failed: 'text-rose-300',
  skipped: 'text-mist-500',
}

interface PatchVerificationPanelProps {
  patches: PatchRecord[]
  verification: Verification[]
}

export function PatchVerificationPanel({
  patches,
  verification,
}: PatchVerificationPanelProps) {
  if (patches.length === 0 && verification.length === 0) {
    return null
  }

  return (
    <section className="panel overflow-hidden">
      <header className="flex items-center gap-2 border-b border-white/[0.06] px-5 py-4">
        <FileCheck2 size={15} className="text-signal-300" aria-hidden="true" />
        <h2 className="text-sm font-semibold text-mist-100">补丁与验证</h2>
        <span className="ml-auto font-mono text-[10px] text-mist-500">
          原始项目只读
        </span>
      </header>

      <div className="space-y-4 px-5 py-4">
        {patches.map((patch) => {
          const results = verification.filter((item) => item.patch_id === patch.id)
          return (
            <article
              key={patch.id}
              className="rounded-lg border border-white/[0.07] bg-ink-900/30 p-4"
            >
              <div className="flex flex-wrap items-center gap-2">
                <GitBranch size={13} className="text-signal-300" aria-hidden="true" />
                <span className="text-xs font-medium text-mist-100">
                  {patch.patch_summary}
                </span>
                <span
                  className={`rounded-full border px-2 py-0.5 text-[10px] ${
                    PATCH_STATUS[patch.verification_status] ?? PATCH_STATUS.pending
                  }`}
                >
                  {patch.verification_status}
                </span>
                <span className="ml-auto font-mono text-[10px] text-mist-500">
                  {patch.execution_status}
                </span>
              </div>
              <p className="mt-2 font-mono text-[10px] text-mist-500">
                {patch.changed_files.join(', ') || '无文件变更'}
              </p>

              {results.length > 0 ? (
                <ul className="mt-3 space-y-2 border-t border-white/[0.06] pt-3">
                  {results.map((result) => (
                    <li key={result.id}>
                      <details>
                        <summary className="flex cursor-pointer list-none items-center gap-2 text-[11px] [&::-webkit-details-marker]:hidden">
                          <FlaskConical
                            size={12}
                            className="text-mist-500"
                            aria-hidden="true"
                          />
                          <span className="text-mist-300">{result.command_name}</span>
                          <span className={COMMAND_STATUS[result.status] ?? 'text-mist-400'}>
                            {result.status}
                          </span>
                          <span className="font-mono text-[10px] text-mist-500">
                            exit={result.exit_code ?? '—'}
                          </span>
                        </summary>
                        {result.sanitized_output ? (
                          <pre className="mt-1 max-h-48 overflow-auto whitespace-pre-wrap break-words rounded border border-white/[0.06] bg-ink-950/60 px-3 py-2 font-mono text-[10px] leading-relaxed text-mist-400">
                            {result.sanitized_output}
                          </pre>
                        ) : null}
                      </details>
                    </li>
                  ))}
                </ul>
              ) : null}
            </article>
          )
        })}
      </div>

      <p className="border-t border-white/[0.06] px-5 py-3 text-[10px] leading-relaxed text-mist-500">
        补丁只写入隔离工作副本；测试与复扫结果来自真实执行器。失败不会被标记为已验证。
      </p>
    </section>
  )
}
