import { ArrowLeft, Compass } from 'lucide-react'
import { Link } from 'react-router-dom'

export default function NotFoundPage() {
  return (
    <div className="flex min-h-screen items-center justify-center px-4">
      <div className="panel w-full max-w-md p-8 text-center">
        <span className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl border border-white/10 bg-white/[0.04] text-signal-300">
          <Compass size={22} strokeWidth={1.8} aria-hidden="true" />
        </span>
        <p className="eyebrow mt-5">404 / Route not found</p>
        <h1 className="mt-2 text-xl font-semibold text-mist-100">页面不存在</h1>
        <p className="mt-2 text-sm leading-relaxed text-mist-300">
          当前工作台只保留 Projects、Workspace 与 Review History 三个主要区域；诊断页位于 /status。
        </p>
        <Link to="/" className="btn-primary mt-6">
          <ArrowLeft size={15} aria-hidden="true" />
          返回系统状态
        </Link>
      </div>
    </div>
  )
}
