import { useEffect, useState } from 'react'
import { ArrowRight, Loader2, LockKeyhole, ShieldCheck } from 'lucide-react'
import { useLocation, useNavigate } from 'react-router-dom'

import { ApiError } from '../api/client'
import { useAuth } from '../auth/AuthContext'

export default function LoginPage() {
  const { user, loading, login } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const from = (location.state as { from?: string } | null)?.from ?? '/'

  useEffect(() => {
    if (!loading && user) navigate(from, { replace: true })
  }, [loading, user, navigate, from])

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setError(null)
    setSubmitting(true)
    try {
      await login(email, password)
      navigate(from, { replace: true })
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : '登录失败，请检查服务状态后重试。',
      )
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="relative flex min-h-screen items-center justify-center bg-ink-950 px-4 py-12">
      <div
        className="pointer-events-none absolute inset-0 opacity-40"
        style={{
          backgroundImage:
            'radial-gradient(circle at 20% 20%, rgba(34,211,238,.14), transparent 30%), radial-gradient(circle at 80% 70%, rgba(52,211,153,.08), transparent 24%)',
        }}
        aria-hidden="true"
      />
      <div className="relative grid w-full max-w-4xl overflow-hidden rounded-2xl border border-white/[0.08] bg-ink-900/70 shadow-2xl backdrop-blur-xl md:grid-cols-[1.05fr_.95fr]">
        <div className="hidden flex-col justify-between border-r border-white/[0.06] p-8 md:flex">
          <div>
            <div className="flex items-center gap-3">
              <span className="flex h-10 w-10 items-center justify-center rounded-lg border border-signal-400/30 bg-signal-400/10 text-signal-200">
                <ShieldCheck size={21} />
              </span>
              <div>
                <p className="text-sm font-semibold text-mist-100">ShipShape AI</p>
                <p className="font-mono text-[9px] uppercase tracking-[0.2em] text-mist-500">
                  Engineering review console
                </p>
              </div>
            </div>
            <h1 className="mt-12 text-3xl font-semibold tracking-tight text-mist-100">
              登录审查控制台
            </h1>
            <p className="mt-3 max-w-sm text-sm leading-relaxed text-mist-300">
              项目、扫描、Finding、审批和报告都按服务端身份隔离。
              前端隐藏按钮不是权限控制；所有资源访问都由后端重新校验。
            </p>
          </div>
          <div className="space-y-2 text-[11px] leading-relaxed text-mist-500">
            <p>· 审批人来自登录身份，不接受客户端伪造</p>
            <p>· JWT 带过期时间并支持服务端注销</p>
            <p>· 无权访问的项目统一返回 404，避免枚举</p>
          </div>
        </div>

        <div className="p-6 sm:p-8">
          <div className="flex items-center gap-2 text-signal-200">
            <LockKeyhole size={16} />
            <span className="text-xs font-medium uppercase tracking-[0.16em]">
              Secure sign in
            </span>
          </div>
          <h2 className="mt-5 text-xl font-semibold text-mist-100">登录</h2>
          <p className="mt-1 text-xs text-mist-500">
            账号由管理员通过 CLI 创建；本项目不开放匿名注册。
          </p>

          <form className="mt-6 space-y-4" onSubmit={(event) => void handleSubmit(event)}>
            <label className="block">
              <span className="field-label">邮箱</span>
              <input
                className="field-input mt-1.5"
                type="email"
                autoComplete="username"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                required
                disabled={submitting}
                placeholder="owner@example.com"
              />
            </label>
            <label className="block">
              <span className="field-label">密码</span>
              <input
                className="field-input mt-1.5"
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                required
                disabled={submitting}
                placeholder="••••••••••••"
              />
            </label>

            {error ? (
              <p
                className="rounded-lg border border-rose-400/25 bg-rose-500/[0.06] px-3 py-2 text-xs text-rose-200"
                role="alert"
              >
                {error}
              </p>
            ) : null}

            <button
              type="submit"
              className="btn-primary w-full"
              disabled={submitting || !email || !password}
            >
              {submitting ? (
                <Loader2 size={15} className="animate-spin" />
              ) : (
                <ArrowRight size={15} />
              )}
              {submitting ? '正在登录…' : '登录控制台'}
            </button>
          </form>

          <p className="mt-6 border-t border-white/[0.06] pt-4 text-[10px] leading-relaxed text-mist-500">
            没有账号？在服务器上运行
            <code className="mx-1 rounded bg-white/[0.04] px-1 py-0.5 text-mist-300">
              scripts/create_user.py --email ...
            </code>
            创建。密码不会写入日志或前端存储。
          </p>
        </div>
      </div>
    </div>
  )
}
