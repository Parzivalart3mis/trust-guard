import { useEffect, useState } from 'react'
import {
  ChartPieIcon,
  ExclamationTriangleIcon,
  ClockIcon,
  CheckCircleIcon,
} from '@heroicons/react/24/outline'
import { getDashboardStats, DashboardStats } from '../api/client'
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
} from 'recharts'

const SEVERITY_META: Record<string, { label: string; color: string; bg: string; text: string }> = {
  P0_critical: { label: 'P0 Critical', color: '#dc2626', bg: 'bg-red-100', text: 'text-red-700' },
  P1_high: { label: 'P1 High', color: '#ea580c', bg: 'bg-orange-100', text: 'text-orange-700' },
  P2_medium: { label: 'P2 Medium', color: '#ca8a04', bg: 'bg-yellow-100', text: 'text-yellow-700' },
  P3_low: { label: 'P3 Low', color: '#16a34a', bg: 'bg-green-100', text: 'text-green-700' },
  P4_informational: { label: 'P4 Info', color: '#0891b2', bg: 'bg-cyan-100', text: 'text-cyan-700' },
}

export default function Dashboard() {
  const [stats, setStats] = useState<DashboardStats | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    getDashboardStats()
      .then(setStats)
      .catch((e) => console.error('Failed to fetch stats:', e))
      .finally(() => setLoading(false))
  }, [])

  if (loading) {
    return (
      <div className="space-y-6 animate-pulse">
        <div className="h-8 w-48 bg-gray-200 rounded" />
        <div className="grid grid-cols-4 gap-4">
          {[...Array(4)].map((_, i) => (
            <div key={i} className="h-28 bg-gray-200 rounded-xl" />
          ))}
        </div>
        <div className="grid grid-cols-2 gap-6">
          <div className="h-72 bg-gray-200 rounded-xl" />
          <div className="h-72 bg-gray-200 rounded-xl" />
        </div>
      </div>
    )
  }

  if (!stats) {
    return (
      <div className="flex flex-col items-center justify-center h-96 text-center">
        <ExclamationTriangleIcon className="w-12 h-12 text-gray-300 mb-4" />
        <p className="text-gray-500 font-medium">Failed to load dashboard data</p>
        <p className="text-sm text-gray-400 mt-1">Check that the backend is running</p>
      </div>
    )
  }

  const severityData = Object.entries(stats.severity_distribution)
    .filter(([, v]) => v > 0)
    .map(([key, value]) => ({
      name: key,
      value,
      label: SEVERITY_META[key]?.label ?? key,
      color: SEVERITY_META[key]?.color ?? '#6b7280',
    }))

  const categoryData = Object.entries(stats.category_distribution)
    .filter(([, value]) => value > 0)
    .map(([key, value]) => ({
      name: key.replace(/_/g, ' '),
      value,
    }))
    .sort((a, b) => b.value - a.value)
    .slice(0, 8)

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Dashboard</h1>
          <p className="text-sm text-gray-500 mt-1">Overview of triage system performance</p>
        </div>
        <span className="text-xs text-gray-400 bg-gray-100 px-2.5 py-1 rounded-full font-medium">
          Live
        </span>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          title="Total Reports"
          value={stats.total_reports.toLocaleString()}
          icon={ChartPieIcon}
          badge={`+${stats.reports_today} today`}
          badgeColor="blue"
        />
        <StatCard
          title="Avg Triage Time"
          value={`${(stats.avg_triage_time_ms / 1000).toFixed(1)}s`}
          icon={ClockIcon}
          subtitle="per report"
          badgeColor="gray"
        />
        <StatCard
          title="Auto Actionable"
          value={`${(stats.auto_actionable_rate * 100).toFixed(0)}%`}
          icon={CheckCircleIcon}
          subtitle="of triaged reports"
          badgeColor="green"
        />
        <StatCard
          title="Escalation Rate"
          value={`${(stats.escalation_rate * 100).toFixed(0)}%`}
          icon={ExclamationTriangleIcon}
          subtitle="to human review"
          badgeColor="orange"
        />
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Severity Distribution */}
        <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-6">
          <h3 className="text-base font-semibold text-gray-900 mb-4">Severity Distribution</h3>
          {severityData.length === 0 ? (
            <EmptyChart label="No triaged reports yet" />
          ) : (
            <div className="flex items-center gap-6">
              <div className="w-44 h-44 shrink-0">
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
                      {severityData.map((entry, index) => (
                        <Cell key={`cell-${index}`} fill={entry.color} stroke="white" />
                      ))}
                    </Pie>
                    <Tooltip
                      formatter={(value: number, _: string, props: { payload?: { label?: string } }) =>
                        [value, props.payload?.label ?? '']
                      }
                    />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <div className="flex-1 space-y-2">
                {severityData.map((entry) => {
                  const total = severityData.reduce((s, e) => s + e.value, 0)
                  const pct = total > 0 ? Math.round((entry.value / total) * 100) : 0
                  const meta = SEVERITY_META[entry.name]
                  return (
                    <div key={entry.name} className="flex items-center gap-2">
                      <span
                        className="w-2.5 h-2.5 rounded-full shrink-0"
                        style={{ backgroundColor: entry.color }}
                      />
                      <span className={`text-xs font-medium px-1.5 py-0.5 rounded ${meta?.bg ?? ''} ${meta?.text ?? ''}`}>
                        {meta?.label ?? entry.name}
                      </span>
                      <div className="flex-1 h-1.5 bg-gray-100 rounded-full overflow-hidden">
                        <div
                          className="h-full rounded-full"
                          style={{ width: `${pct}%`, backgroundColor: entry.color }}
                        />
                      </div>
                      <span className="text-xs text-gray-500 w-8 text-right">{pct}%</span>
                    </div>
                  )
                })}
              </div>
            </div>
          )}
        </div>

        {/* Category Distribution */}
        <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-6">
          <h3 className="text-base font-semibold text-gray-900 mb-4">Reports by Category</h3>
          {categoryData.length === 0 ? (
            <EmptyChart label="No category data yet" />
          ) : (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={categoryData} layout="vertical" margin={{ left: 0, right: 16 }}>
                  <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                  <XAxis type="number" tick={{ fontSize: 11 }} />
                  <YAxis
                    dataKey="name"
                    type="category"
                    width={110}
                    tick={{ fontSize: 11 }}
                    tickFormatter={(v: string) =>
                      v.length > 14 ? v.slice(0, 13) + '…' : v
                    }
                  />
                  <Tooltip cursor={{ fill: 'rgba(59,130,246,0.05)' }} />
                  <Bar dataKey="value" fill="#3b82f6" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>

      {/* Bottom Row */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Model Usage */}
        <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-6">
          <h3 className="text-base font-semibold text-gray-900 mb-4">Model Usage</h3>
          <div className="space-y-3">
            {Object.entries(stats.model_usage).map(([model, count]) => (
              <div key={model} className="flex items-center justify-between py-1 border-b border-gray-50 last:border-0">
                <span className="text-sm text-gray-600 capitalize">{model.replace(/_/g, ' ')}</span>
                <span className="text-sm font-semibold text-gray-900 tabular-nums">
                  {count.toLocaleString()}
                </span>
              </div>
            ))}
          </div>
        </div>

        {/* Top Reported Users */}
        <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-6 lg:col-span-2">
          <h3 className="text-base font-semibold text-gray-900 mb-4">Top Reported Users</h3>
          {stats.top_reported_users.length === 0 ? (
            <p className="text-sm text-gray-400 py-4 text-center">No data yet</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full">
                <thead>
                  <tr className="border-b border-gray-100">
                    <th className="pb-2 text-left text-xs font-semibold text-gray-500 uppercase tracking-wide">
                      User ID
                    </th>
                    <th className="pb-2 text-right text-xs font-semibold text-gray-500 uppercase tracking-wide">
                      Reports
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-50">
                  {stats.top_reported_users.map((user, i) => (
                    <tr key={user.user_id} className="hover:bg-gray-50 transition-colors">
                      <td className="py-2.5 text-sm text-gray-900 font-mono flex items-center gap-2">
                        <span className="w-5 h-5 rounded-full bg-gray-100 text-gray-500 text-xs flex items-center justify-center font-semibold">
                          {i + 1}
                        </span>
                        {user.user_id}
                      </td>
                      <td className="py-2.5 text-sm font-semibold text-gray-900 text-right tabular-nums">
                        {user.report_count}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

function EmptyChart({ label }: { label: string }) {
  return (
    <div className="h-56 flex items-center justify-center text-gray-400 text-sm">{label}</div>
  )
}

interface StatCardProps {
  title: string
  value: string
  icon: React.ElementType
  badge?: string
  subtitle?: string
  badgeColor?: 'blue' | 'green' | 'orange' | 'red' | 'gray'
}

function StatCard({ title, value, icon: Icon, badge, subtitle, badgeColor = 'blue' }: StatCardProps) {
  const iconBg: Record<string, string> = {
    blue: 'bg-blue-50 text-blue-600',
    green: 'bg-green-50 text-green-600',
    orange: 'bg-orange-50 text-orange-600',
    red: 'bg-red-50 text-red-600',
    gray: 'bg-gray-100 text-gray-500',
  }
  const badgeCls: Record<string, string> = {
    blue: 'bg-blue-50 text-blue-600',
    green: 'bg-emerald-50 text-emerald-600',
    orange: 'bg-orange-50 text-orange-600',
    red: 'bg-red-50 text-red-600',
    gray: 'bg-gray-100 text-gray-500',
  }

  return (
    <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-5 flex items-center gap-4">
      <div className={`p-3 rounded-xl ${iconBg[badgeColor]} shrink-0`}>
        <Icon className="w-6 h-6" />
      </div>
      <div className="min-w-0">
        <p className="text-xs font-medium text-gray-500 uppercase tracking-wide truncate">{title}</p>
        <p className="text-2xl font-bold text-gray-900 mt-0.5 leading-none">{value}</p>
        {badge && (
          <span className={`mt-1.5 inline-block text-xs font-medium px-2 py-0.5 rounded-full ${badgeCls[badgeColor]}`}>
            {badge}
          </span>
        )}
        {subtitle && !badge && (
          <p className="text-xs text-gray-400 mt-1">{subtitle}</p>
        )}
      </div>
    </div>
  )
}
