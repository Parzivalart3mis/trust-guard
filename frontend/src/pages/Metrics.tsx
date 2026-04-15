import { useEffect, useState } from 'react'
import { getDashboardStats, DashboardStats } from '../api/client'
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  BarChart,
  Bar,
  Cell,
} from 'recharts'
import { ExclamationTriangleIcon } from '@heroicons/react/24/outline'

const ACTION_COLORS: Record<string, string> = {
  no_action: '#9ca3af',
  warn_user: '#fbbf24',
  restrict_feature: '#f97316',
  temp_suspend_24h: '#ef4444',
  temp_suspend_7d: '#dc2626',
  temp_suspend_30d: '#b91c1c',
  permanent_ban: '#7f1d1d',
  content_removal: '#6366f1',
  escalate_law_enforcement: '#312e81',
  escalate_human_review: '#d97706',
}

export default function Metrics() {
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
            <div key={i} className="h-24 bg-gray-200 rounded-xl" />
          ))}
        </div>
        <div className="h-72 bg-gray-200 rounded-xl" />
        <div className="h-48 bg-gray-200 rounded-xl" />
      </div>
    )
  }

  if (!stats) {
    return (
      <div className="flex flex-col items-center justify-center h-96 text-center">
        <ExclamationTriangleIcon className="w-12 h-12 text-gray-300 mb-4" />
        <p className="text-gray-500 font-medium">Failed to load metrics</p>
      </div>
    )
  }

  const hourlyData = stats.reports_by_hour.map((item) => ({
    hour: new Date(item.hour).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    count: item.count,
  }))

  const actionData = Object.entries(stats.action_distribution)
    .filter(([, v]) => v > 0)
    .map(([action, count]) => ({
      name: action.replace(/_/g, ' '),
      rawName: action,
      count,
    }))
    .sort((a, b) => b.count - a.count)

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-gray-900">System Metrics</h1>
        <p className="text-sm text-gray-500 mt-1">Performance and operational metrics</p>
      </div>

      {/* KPI Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard
          title="Avg Confidence"
          value={`${(stats.avg_confidence * 100).toFixed(1)}%`}
          subtitle="category classification"
          quality={stats.avg_confidence >= 0.8 ? 'good' : stats.avg_confidence >= 0.6 ? 'warn' : 'bad'}
        />
        <MetricCard
          title="Auto Actionable"
          value={`${(stats.auto_actionable_rate * 100).toFixed(1)}%`}
          subtitle="of triaged reports"
          quality={stats.auto_actionable_rate >= 0.7 ? 'good' : 'warn'}
        />
        <MetricCard
          title="Escalation Rate"
          value={`${(stats.escalation_rate * 100).toFixed(1)}%`}
          subtitle="to human review"
          quality={stats.escalation_rate <= 0.2 ? 'good' : stats.escalation_rate <= 0.4 ? 'warn' : 'bad'}
        />
        <MetricCard
          title="Avg Latency"
          value={`${(stats.avg_triage_time_ms / 1000).toFixed(1)}s`}
          subtitle="per triage"
          quality={stats.avg_triage_time_ms < 5000 ? 'good' : stats.avg_triage_time_ms < 15000 ? 'warn' : 'bad'}
        />
      </div>

      {/* Hourly Volume Chart */}
      <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-6">
        <h3 className="text-base font-semibold text-gray-900 mb-4">
          Report Volume — Last 24h
        </h3>
        {hourlyData.length === 0 ? (
          <div className="h-56 flex items-center justify-center text-gray-400 text-sm">
            No reports in the last 24 hours
          </div>
        ) : (
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={hourlyData} margin={{ top: 4, right: 16, bottom: 0, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="hour" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} width={28} />
                <Tooltip />
                <Line
                  type="monotone"
                  dataKey="count"
                  stroke="#3b82f6"
                  strokeWidth={2}
                  dot={{ r: 3, fill: '#3b82f6' }}
                  activeDot={{ r: 5 }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      {/* Action Distribution */}
      <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-6">
        <h3 className="text-base font-semibold text-gray-900 mb-4">
          Enforcement Action Distribution
        </h3>
        {actionData.length === 0 ? (
          <div className="h-40 flex items-center justify-center text-gray-400 text-sm">
            No action data yet
          </div>
        ) : (
          <div className="h-52">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={actionData} margin={{ top: 4, right: 16, bottom: 24, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis
                  dataKey="name"
                  tick={{ fontSize: 10 }}
                  angle={-30}
                  textAnchor="end"
                  interval={0}
                  height={48}
                />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} width={28} />
                <Tooltip cursor={{ fill: 'rgba(0,0,0,0.04)' }} />
                <Bar dataKey="count" radius={[4, 4, 0, 0]}>
                  {actionData.map((entry) => (
                    <Cell
                      key={entry.rawName}
                      fill={ACTION_COLORS[entry.rawName] ?? '#6b7280'}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>
    </div>
  )
}

interface MetricCardProps {
  title: string
  value: string
  subtitle?: string
  quality?: 'good' | 'warn' | 'bad'
}

function MetricCard({ title, value, subtitle, quality = 'good' }: MetricCardProps) {
  const indicator = {
    good: 'bg-emerald-500',
    warn: 'bg-amber-400',
    bad: 'bg-red-500',
  }[quality]

  return (
    <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-5">
      <div className="flex items-center justify-between mb-1">
        <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide">{title}</p>
        <span className={`w-2 h-2 rounded-full ${indicator}`} title={quality} />
      </div>
      <p className="text-2xl font-bold text-gray-900">{value}</p>
      {subtitle && <p className="text-xs text-gray-400 mt-1">{subtitle}</p>}
    </div>
  )
}
