import { Activity, FolderGit2, Gauge, History, LogOut, ShieldCheck } from 'lucide-react'
import { Link, NavLink, Outlet } from 'react-router-dom'

import { useAuth } from '../auth/AuthContext'

const NAV_ITEMS = [
  { label: 'Projects', sublabel: '项目', to: '/projects', icon: FolderGit2 },
  { label: 'History', sublabel: '历史审查', to: '/history', icon: History },
  { label: 'Quality', sublabel: '规则准确率', to: '/evaluation', icon: Gauge },
]

function navClass({ isActive }: { isActive: boolean }): string {
  return [
    'flex items-center gap-2 rounded-md px-2.5 py-1.5 text-xs transition',
    isActive
      ? 'bg-white/[0.07] text-mist-100'
      : 'text-mist-400 hover:bg-white/[0.04] hover:text-mist-100',
  ].join(' ')
}

export default function AppShell() {
  const { user, logout } = useAuth()

  return (
    <div className="flex min-h-screen flex-col">
      <header className="fixed inset-x-0 top-0 z-40 h-14 border-b border-white/[0.07] bg-ink-950/90 backdrop-blur-xl">
        <div className="mx-auto flex h-full w-full max-w-[1580px] items-center gap-4 px-4 sm:px-6">
          <Link to="/projects" className="flex shrink-0 items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg border border-signal-400/30 bg-signal-400/10 text-signal-300">
              <ShieldCheck size={17} strokeWidth={1.9} aria-hidden="true" />
            </span>
            <span className="leading-tight">
              <span className="block text-[13px] font-semibold tracking-tight text-mist-100">
                ShipShape AI
              </span>
              <span className="hidden font-mono text-[8px] uppercase tracking-[0.18em] text-mist-500 sm:block">
                Review workspace
              </span>
            </span>
          </Link>

          <nav className="ml-2 flex items-center gap-1" aria-label="主导航">
            {NAV_ITEMS.map((item) => (
              <NavLink key={item.to} to={item.to} className={navClass}>
                <item.icon size={14} strokeWidth={1.8} aria-hidden="true" />
                {item.label}
                <span className="hidden text-[10px] text-mist-500 md:inline">
                  {item.sublabel}
                </span>
              </NavLink>
            ))}
          </nav>

          <div className="ml-auto flex items-center gap-2">
            <Link
              to="/status"
              className="hidden items-center gap-1.5 rounded-md px-2 py-1.5 text-[11px] text-mist-500 transition hover:bg-white/[0.04] hover:text-mist-300 sm:flex"
            >
              <Activity size={13} aria-hidden="true" />
              诊断
            </Link>
            <span className="hidden max-w-44 truncate text-[11px] text-mist-500 md:block">
              {user?.email}
            </span>
            <button
              type="button"
              className="rounded-md p-1.5 text-mist-400 transition hover:bg-white/[0.05] hover:text-mist-100"
              onClick={() => void logout()}
              title="退出登录"
              aria-label="退出登录"
            >
              <LogOut size={14} aria-hidden="true" />
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-[1580px] flex-1 px-4 pb-10 pt-20 sm:px-6">
        <Outlet />
      </main>

      <footer className="border-t border-white/[0.05]">
        <div className="mx-auto flex w-full max-w-[1580px] flex-wrap items-center justify-between gap-2 px-4 py-4 text-[10px] text-mist-500 sm:px-6">
          <span>ShipShape AI · 上线前工程审查与受控修复</span>
          <span className="font-mono">
            扫描不执行代码 · AI 推断需人工复核 · 修复必须审批
          </span>
        </div>
      </footer>
    </div>
  )
}
