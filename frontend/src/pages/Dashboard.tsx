import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { motion } from 'framer-motion'
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import {
  ChartPieIcon,
  ClockIcon,
  ExclamationTriangleIcon,
  InboxStackIcon,
} from '@heroicons/react/24/outline'

import {
  apiErrorMessage,
  getDashboardStats,
  getTrends,
  type DashboardStats,
  type TrendData,
} from '../api/client'
import {
  CATEGORY_COLORS,
  CATEGORY_LABELS,
  SEVERITY_META,
  formatDuration,
  formatLabel,
  formatPercent,
} from '../lib/labels'

export default function Dashboard() {
  const [stats, setStats] = useState<DashboardStats | null>(null)
  const [trend, setTrend] = useState<TrendData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    Promise.all([getDashboardStats(), getTrends('volume', '7d', 'daily').catch(() => null)])
      .then(([statsData, trendData]) => {
        setStats(statsData)
        setTrend(trendData)
      })
      .catch((err) => setError(apiErrorMessage(err, 'Could not load dashboard data')))
      .finally(() => setLoading(false))
  }, [])

  if (loading) return <DashboardSkeleton />

  if (error || !stats) {
    return (
      <div className="flex h-96 flex-col items-center justify-center text-center">
        <ExclamationTriangleIcon className="mb-4 h-12 w-12 text-gray-300" />
        <p className="font-medium text-gray-600">Failed to load dashboard data</p>
        <p className="mt-1 max-w-sm text-sm text-gray-400">
          {error ?? 'Check that the backend is running.'}
        </p>
      </div>
    )
  }

  const severityData = Object.entries(stats.severity_distribution)
    .filter(([, value]) => value > 0)
    .map(([key, value]) => ({
      name: key,
      value,
      label: SEVERITY_META[key]?.label ?? key,
      color: SEVERITY_META[key]?.chart ?? '#6b7280',
    }))

  const categoryData = Object.entries(stats.category_distribution)
    .filter(([, value]) => value > 0)
    .map(([key, value]) => ({
      name: CATEGORY_LABELS[key] ?? formatLabel(key),
      value,
      color: CATEGORY_COLORS[key]?.chart ?? '#3b82f6',
    }))
    .sort((a, b) => b.value - a.value)

  const trendData = (trend?.data ?? []).map((point) => ({
    label: point.bucket.slice(5, 10), // MM-DD
    value: point.count,
  }))

  const hasTriageData = severityData.length > 0

  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
      className="space-y-6"
    >
      {/* Header */}
      <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Dashboard</h1>
          <p className="mt-1 text-sm text-gray-500">Triage system overview</p>
        </div>
        <span className="inline-flex w-fit items-center gap-1.5 rounded-full bg-gray-100 px-2.5 py-1 text-xs font-medium text-gray-500">
          <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-500" />
          Live
        </span>
      </div>

      {/* KPIs */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          title="Total reports"
          value={stats.total_reports.toLocaleString()}
          icon={ChartPieIcon}
          badge={stats.reports_today > 0 ? `+${stats.reports_today} today` : undefined}
          subtitle={stats.reports_today === 0 ? 'none today' : undefined}
          tone="blue"
        />
        <StatCard
          title="Pending review"
          value={stats.pending_review.toLocaleString()}
          icon={InboxStackIcon}
          subtitle="awaiting a decision"
          tone={stats.pending_review > 0 ? 'orange' : 'gray'}
          href="/app/reports?status=human_review"
        />
        <StatCard
          title="Avg triage time"
          value={stats.avg_triage_time_ms > 0 ? formatDuration(stats.avg_triage_time_ms) : '—'}
          icon={ClockIcon}
          subtitle="per report"
          tone="gray"
        />
        <StatCard
          title="Escalation rate"
          value={formatPercent(stats.escalation_rate)}
          icon={ExclamationTriangleIcon}
          subtitle="to human review"
          tone="orange"
        />
      </div>

      {/* Volume trend */}
      <Panel
        title="Report volume"
        subtitle="Last 7 days"
        empty={trendData.length === 0 ? 'No reports in this period' : undefined}
      >
        <div className="h-48">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={trendData} margin={{ top: 4, right: 8, left: -20, bottom: 0 }}>
              <defs>
                <linearGradient id="volumeFill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#6366f1" stopOpacity={0.35} />
                  <stop offset="100%" stopColor="#6366f1" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
              <XAxis dataKey="label" tick={{ fontSize: 11 }} tickLine={false} axisLine={false} />
              <YAxis tick={{ fontSize: 11 }} tickLine={false} axisLine={false} allowDecimals={false} />
              <Tooltip
                contentStyle={{
                  borderRadius: 8,
                  border: '1px solid #e5e7eb',
                  fontSize: 12,
                }}
              />
              <Area
                type="monotone"
                dataKey="value"
                stroke="#6366f1"
                strokeWidth={2}
                fill="url(#volumeFill)"
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </Panel>

      {/* Distributions */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Panel
          title="Severity distribution"
          empty={hasTriageData ? undefined : 'No triaged reports yet'}
        >
          <div className="flex flex-col items-center gap-6 sm:flex-row">
            <div className="h-44 w-44 shrink-0">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={severityData}
                    cx="50%"
                    cy="50%"
                    innerRadius={48}
                    outerRadius={72}
                    dataKey="value"
                    strokeWidth={2}
                  >
                    {severityData.map((entry) => (
                      <Cell key={entry.name} fill={entry.color} stroke="white" />
                    ))}
                  </Pie>
                  <Tooltip
                    formatter={(value: number, _name, item) => [
                      value,
                      (item?.payload as { label?: string })?.label ?? '',
                    ]}
                    contentStyle={{
                      borderRadius: 8,
                      border: '1px solid #e5e7eb',
                      fontSize: 12,
                    }}
                  />
                </PieChart>
              </ResponsiveContainer>
            </div>
            <ul className="w-full flex-1 space-y-2">
              {severityData.map((entry) => {
                const total = severityData.reduce((sum, e) => sum + e.value, 0)
                const percent = total > 0 ? Math.round((entry.value / total) * 100) : 0
                return (
                  <li key={entry.name} className="flex items-center gap-2">
                    <span
                      className="h-2.5 w-2.5 shrink-0 rounded-full"
                      style={{ backgroundColor: entry.color }}
                    />
                    <span
                      className={`shrink-0 rounded px-1.5 py-0.5 text-xs font-medium ${
                        SEVERITY_META[entry.name]?.badge ?? 'bg-gray-100 text-gray-600'
                      }`}
                    >
                      {entry.label}
                    </span>
                    <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-gray-100">
                      <motion.div
                        initial={{ width: 0 }}
                        animate={{ width: `${percent}%` }}
                        transition={{ duration: 0.7, ease: [0.22, 1, 0.36, 1] }}
                        className="h-full rounded-full"
                        style={{ backgroundColor: entry.color }}
                      />
                    </div>
                    <span className="w-8 shrink-0 text-right text-xs text-gray-500">
                      {percent}%
                    </span>
                  </li>
                )
              })}
            </ul>
          </div>
        </Panel>

        <Panel
          title="Reports by category"
          empty={categoryData.length === 0 ? 'No category data yet' : undefined}
        >
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={categoryData} layout="vertical" margin={{ left: 0, right: 16 }}>
                <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#f1f5f9" />
                <XAxis type="number" tick={{ fontSize: 11 }} allowDecimals={false} />
                <YAxis
                  dataKey="name"
                  type="category"
                  width={110}
                  tick={{ fontSize: 11 }}
                  tickFormatter={(value: string) =>
                    value.length > 14 ? `${value.slice(0, 13)}…` : value
                  }
                />
                <Tooltip
                  cursor={{ fill: 'rgba(99,102,241,0.05)' }}
                  contentStyle={{
                    borderRadius: 8,
                    border: '1px solid #e5e7eb',
                    fontSize: 12,
                  }}
                />
                <Bar dataKey="value" radius={[0, 4, 4, 0]}>
                  {categoryData.map((entry) => (
                    <Cell key={entry.name} fill={entry.color} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Panel>
      </div>

      {/* Quality + usage */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Panel title="Decision quality">
          <dl className="space-y-3">
            <QualityRow
              label="Avg classification confidence"
              value={formatPercent(stats.avg_confidence)}
              ratio={stats.avg_confidence}
            />
            <QualityRow
              label="Avg policy grounding"
              value={
                stats.avg_grounding_score > 0
                  ? stats.avg_grounding_score.toFixed(3)
                  : 'ungrounded'
              }
              ratio={stats.avg_grounding_score}
            />
            <QualityRow
              label="Auto-actionable"
              value={formatPercent(stats.auto_actionable_rate)}
              ratio={stats.auto_actionable_rate}
            />
          </dl>
        </Panel>

        <Panel title="Model usage" empty={
          Object.keys(stats.model_usage).length === 0 ? 'No triage runs yet' : undefined
        }>
          <ul className="space-y-2">
            {Object.entries(stats.model_usage).map(([model, count]) => (
              <li
                key={model}
                className="flex items-center justify-between border-b border-gray-50 py-1.5 last:border-0"
              >
                <span className="truncate font-mono text-xs text-gray-600" title={model}>
                  {model}
                </span>
                <span className="ml-2 shrink-0 text-sm font-semibold tabular-nums text-gray-900">
                  {count.toLocaleString()}
                </span>
              </li>
            ))}
          </ul>
          {stats.total_tokens_used > 0 && (
            <p className="mt-3 border-t border-gray-100 pt-3 text-xs text-gray-400">
              {stats.total_tokens_used.toLocaleString()} tokens consumed in total
            </p>
          )}
        </Panel>

        <Panel
          title="Most reported accounts"
          empty={stats.top_reported_users.length === 0 ? 'No data yet' : undefined}
        >
          <ol className="space-y-1">
            {stats.top_reported_users.map((user, index) => (
              <li
                key={user.user_id}
                className="flex items-center gap-2.5 border-b border-gray-50 py-2 last:border-0"
              >
                <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-gray-100 text-xs font-semibold text-gray-500">
                  {index + 1}
                </span>
                <Link
                  to={`/app/reports?search=${encodeURIComponent(user.user_id)}`}
                  className="truncate font-mono text-sm text-gray-700 transition-colors hover:text-primary-600"
                >
                  {user.user_id}
                </Link>
                <span className="ml-auto shrink-0 text-sm font-semibold tabular-nums text-gray-900">
                  {user.report_count}
                </span>
              </li>
            ))}
          </ol>
        </Panel>
      </div>
    </motion.div>
  )
}

// ---------------------------------------------------------------------------
// Presentational helpers
// ---------------------------------------------------------------------------
function Panel({
  title,
  subtitle,
  empty,
  children,
}: {
  title: string
  subtitle?: string
  empty?: string
  children: React.ReactNode
}) {
  return (
    <section className="rounded-xl border border-gray-200 bg-white p-5 shadow-sm sm:p-6">
      <div className="mb-4">
        <h3 className="text-base font-semibold text-gray-900">{title}</h3>
        {subtitle && <p className="mt-0.5 text-xs text-gray-400">{subtitle}</p>}
      </div>
      {empty ? (
        <div className="flex h-40 items-center justify-center text-sm text-gray-400">
          {empty}
        </div>
      ) : (
        children
      )}
    </section>
  )
}

function QualityRow({
  label,
  value,
  ratio,
}: {
  label: string
  value: string
  ratio: number
}) {
  const tone = ratio >= 0.85 ? 'bg-emerald-500' : ratio >= 0.5 ? 'bg-amber-500' : 'bg-gray-300'
  return (
    <div>
      <div className="mb-1 flex items-baseline justify-between">
        <dt className="text-xs text-gray-500">{label}</dt>
        <dd className="text-sm font-semibold tabular-nums text-gray-900">{value}</dd>
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-gray-100">
        <motion.div
          initial={{ width: 0 }}
          animate={{ width: `${Math.min(100, Math.max(0, ratio * 100))}%` }}
          transition={{ duration: 0.7, ease: [0.22, 1, 0.36, 1] }}
          className={`h-full rounded-full ${tone}`}
        />
      </div>
    </div>
  )
}

function StatCard({
  title,
  value,
  icon: Icon,
  badge,
  subtitle,
  tone = 'blue',
  href,
}: {
  title: string
  value: string
  icon: React.ElementType
  badge?: string
  subtitle?: string
  tone?: 'blue' | 'green' | 'orange' | 'gray'
  href?: string
}) {
  const tones: Record<string, string> = {
    blue: 'bg-blue-50 text-blue-600',
    green: 'bg-emerald-50 text-emerald-600',
    orange: 'bg-orange-50 text-orange-600',
    gray: 'bg-gray-100 text-gray-500',
  }

  const body = (
    <div className="flex items-center gap-4 rounded-xl border border-gray-200 bg-white p-5 shadow-sm transition-shadow hover:shadow-md">
      <div className={`shrink-0 rounded-xl p-3 ${tones[tone]}`}>
        <Icon className="h-6 w-6" />
      </div>
      <div className="min-w-0">
        <p className="truncate text-xs font-medium uppercase tracking-wide text-gray-500">
          {title}
        </p>
        <p className="mt-0.5 text-2xl font-bold leading-none text-gray-900">{value}</p>
        {badge ? (
          <span
            className={`mt-1.5 inline-block rounded-full px-2 py-0.5 text-xs font-medium ${tones[tone]}`}
          >
            {badge}
          </span>
        ) : (
          subtitle && <p className="mt-1 text-xs text-gray-400">{subtitle}</p>
        )}
      </div>
    </div>
  )

  return href ? (
    <Link to={href} className="block">
      {body}
    </Link>
  ) : (
    body
  )
}

function DashboardSkeleton() {
  return (
    <div className="animate-pulse space-y-6">
      <div className="h-8 w-48 rounded bg-gray-200" />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <div key={i} className="h-28 rounded-xl bg-gray-200" />
        ))}
      </div>
      <div className="h-56 rounded-xl bg-gray-200" />
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="h-72 rounded-xl bg-gray-200" />
        <div className="h-72 rounded-xl bg-gray-200" />
      </div>
    </div>
  )
}
