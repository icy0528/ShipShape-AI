import { TerminalSquare } from 'lucide-react'

import type { ScannerTool } from '../types/scan'

interface ScannerToolsPanelProps {
  tools: ScannerTool[]
  loading?: boolean
}

export function ScannerToolsPanel({ tools, loading = false }: ScannerToolsPanelProps) {
  return (
    <section className="panel overflow-hidden">
      <header className="flex items-center gap-2 border-b border-white/[0.06] px-5 py-4">
        <TerminalSquare size={15} className="text-signal-300" aria-hidden="true" />
        <h2 className="text-sm font-semibold text-mist-100">扫描工具</h2>
      </header>

      {loading ? (
        <div className="space-y-3 p-5">
          {Array.from({ length: 3 }).map((_, index) => (
            <div key={index} className="h-10 animate-pulse rounded bg-white/[0.04]" />
          ))}
        </div>
      ) : (
        <ul className="divide-y divide-white/[0.05]">
          {tools.map((tool) => (
            <li key={tool.name} className="px-5 py-3">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span
                    className={`h-1.5 w-1.5 rounded-full ${
                      tool.status === 'available' ? 'bg-emerald-400' : 'bg-mist-500'
                    }`}
                    aria-hidden="true"
                  />
                  <span className="text-xs font-medium capitalize text-mist-100">{tool.name}</span>
                </div>
                <span className="font-mono text-[10px] text-mist-500">
                  {tool.version ?? '未安装'}
                </span>
              </div>
              <p className="mt-1 text-[11px] leading-relaxed text-mist-500">{tool.detail}</p>
            </li>
          ))}
        </ul>
      )}

      <p className="border-t border-white/[0.06] px-5 py-3 text-[10px] leading-relaxed text-mist-500">
        工具不可用时扫描会记录 skipped，不会生成伪造结果。
      </p>
    </section>
  )
}
