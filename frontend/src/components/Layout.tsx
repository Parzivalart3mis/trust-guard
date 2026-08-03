import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { AnimatePresence, motion } from 'framer-motion'
import {
  ArrowTopRightOnSquareIcon,
  Bars3Icon,
  ChartBarIcon,
  ClipboardDocumentListIcon,
  DocumentTextIcon,
  HomeIcon,
  PlusCircleIcon,
  ShieldCheckIcon,
  XMarkIcon,
} from '@heroicons/react/24/outline'

import { getSystemInfo, type SystemInfo } from '../api/client'

const NAVIGATION = [
  { name: 'Dashboard', href: '/app', icon: HomeIcon, end: true },
  { name: 'Submit report', href: '/app/submit', icon: PlusCircleIcon, end: false },
  { name: 'Reports', href: '/app/reports', icon: ClipboardDocumentListIcon, end: false },
  { name: 'Policies', href: '/app/policies', icon: DocumentTextIcon, end: false },
  { name: 'Metrics', href: '/app/metrics', icon: ChartBarIcon, end: false },
]

const BREADCRUMB_LABELS: Record<string, string> = {
  submit: 'Submit report',
  reports: 'Reports',
  policies: 'Policies',
  metrics: 'Metrics',
}

export default function Layout() {
  const location = useLocation()
  const [mobileOpen, setMobileOpen] = useState(false)
  const [system, setSystem] = useState<SystemInfo | null>(null)

  // Close the drawer whenever navigation happens.
  useEffect(() => setMobileOpen(false), [location.pathname])

  useEffect(() => {
    getSystemInfo()
      .then(setSystem)
      .catch(() => setSystem(null))
  }, [])

  return (
    <div className="min-h-screen bg-gray-50">
      <AnimatePresence>
        {mobileOpen && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={() => setMobileOpen(false)}
            className="fixed inset-0 z-40 bg-gray-900/40 backdrop-blur-sm lg:hidden"
          />
        )}
      </AnimatePresence>

      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-50 flex w-64 flex-col border-r border-gray-200 bg-white transition-transform duration-300 lg:translate-x-0 ${
          mobileOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex h-16 shrink-0 items-center justify-between border-b border-gray-200 px-5">
          <Link to="/" className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-indigo-500 to-violet-600 shadow-sm">
              <ShieldCheckIcon className="h-5 w-5 text-white" />
            </span>
            <span>
              <span className="block text-sm font-bold leading-none text-gray-900">
                TrustGuard
              </span>
              <span className="mt-0.5 block text-[10px] font-medium uppercase leading-none tracking-wide text-gray-400">
                Trust &amp; Safety
              </span>
            </span>
          </Link>
          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation"
            className="rounded-lg p-1.5 text-gray-400 hover:bg-gray-100 lg:hidden"
          >
            <XMarkIcon className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 space-y-0.5 overflow-y-auto px-3 py-4">
          <p className="px-3 py-2 text-[10px] font-semibold uppercase tracking-widest text-gray-400">
            Main menu
          </p>
          {NAVIGATION.map((item) => (
            <NavLink
              key={item.href}
              to={item.href}
              end={item.end}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-all duration-150 ${
                  isActive
                    ? 'bg-primary-50 text-primary-700 shadow-sm ring-1 ring-primary-100'
                    : 'text-gray-600 hover:bg-gray-50 hover:text-gray-900'
                }`
              }
            >
              {({ isActive }) => (
                <>
                  <item.icon
                    className={`h-5 w-5 shrink-0 ${
                      isActive ? 'text-primary-600' : 'text-gray-400'
                    }`}
                  />
                  {item.name}
                  {isActive && (
                    <motion.span
                      layoutId="nav-active-dot"
                      className="ml-auto h-1.5 w-1.5 rounded-full bg-primary-600"
                    />
                  )}
                </>
              )}
            </NavLink>
          ))}
        </nav>

        <div className="shrink-0 border-t border-gray-100 p-4">
          {system && (
            <div className="mb-3 rounded-lg bg-gray-50 px-3 py-2.5">
              <div className="flex items-center gap-1.5">
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    system.llm_configured ? 'bg-emerald-500' : 'bg-amber-500'
                  }`}
                />
                <span className="text-[11px] font-medium text-gray-600">
                  {system.llm_configured ? 'Gemini connected' : 'API key missing'}
                </span>
              </div>
              <p
                className="mt-1 truncate text-[10px] text-gray-400"
                title={system.primary_model}
              >
                {system.primary_model}
              </p>
            </div>
          )}
          <Link
            to="/"
            className="flex items-center gap-2 px-2 text-[11px] text-gray-400 transition-colors hover:text-gray-600"
          >
            <ArrowTopRightOnSquareIcon className="h-3.5 w-3.5" />
            Back to site
            <span className="ml-auto">v{system?.pipeline_version ?? '2.0.0'}</span>
          </Link>
        </div>
      </aside>

      {/* Main */}
      <div className="flex min-h-screen flex-col lg:pl-64">
        <header className="sticky top-0 z-30 flex h-14 shrink-0 items-center border-b border-gray-200 bg-white/95 px-4 backdrop-blur sm:px-8">
          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            aria-label="Open navigation"
            className="-ml-1 mr-3 rounded-lg p-2 text-gray-500 hover:bg-gray-100 lg:hidden"
          >
            <Bars3Icon className="h-5 w-5" />
          </button>
          <Breadcrumb pathname={location.pathname} />
          <Link
            to="/app/submit"
            className="ml-auto inline-flex items-center gap-1.5 rounded-lg bg-primary-600 px-3 py-1.5 text-xs font-semibold text-white transition-colors hover:bg-primary-700"
          >
            <PlusCircleIcon className="h-4 w-4" />
            <span className="hidden sm:inline">New report</span>
          </Link>
        </header>

        <main className="flex-1 p-4 sm:p-6 lg:p-8">
          <Outlet />
        </main>
      </div>
    </div>
  )
}

function Breadcrumb({ pathname }: { pathname: string }) {
  // "/app/reports/abc" -> ["reports", "abc"]
  const segments = pathname.split('/').filter(Boolean).slice(1)

  if (segments.length === 0) {
    return <span className="text-sm font-medium text-gray-700">Dashboard</span>
  }

  return (
    <nav aria-label="Breadcrumb" className="flex items-center gap-1.5 overflow-hidden text-sm">
      <Link to="/app" className="shrink-0 text-gray-400 transition-colors hover:text-gray-600">
        Dashboard
      </Link>
      {segments.map((segment, index) => {
        const isLast = index === segments.length - 1
        const label =
          BREADCRUMB_LABELS[segment] ??
          (segment.length > 12 ? `${segment.slice(0, 8)}…` : segment)
        const href = `/app/${segments.slice(0, index + 1).join('/')}`

        return (
          <span key={href} className="flex min-w-0 items-center gap-1.5">
            <span className="text-gray-300">/</span>
            {isLast ? (
              <span className="truncate font-medium text-gray-700">{label}</span>
            ) : (
              <Link
                to={href}
                className="shrink-0 text-gray-400 transition-colors hover:text-gray-600"
              >
                {label}
              </Link>
            )}
          </span>
        )
      })}
    </nav>
  )
}
