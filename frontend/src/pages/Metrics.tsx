import { useCallback, useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { ExclamationTriangleIcon } from '@heroicons/react/24/outline'

import {
  apiErrorMessage,
  getDashboardStats,
  getSystemInfo,
  getTrends,
  type DashboardStats,
  type SystemInfo,
  type TrendData,
} from '../api/client'
import { ACTION_LABELS, formatDuration, formatLabel, formatPercent } from '../lib/labels'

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

const METRIC_OPTIONS = [
  { value: 'escalation_rate', label: 'Escalation rate', format: 'percent' },
  { value: 'auto_actionable_rate', label: 'Auto-actionable rate', format: 'percent' },
  { value: 'avg_confidence', label: 'Avg confidence', format: 'percent' },
  { value: 'avg_latency_ms', label: 'Avg latency', format: 'duration' },
] as const

const PERIODS = ['24h', '7d', '30d', '90d'] as const

export default function Metrics() {
  const [stats, setStats] = useState<DashboardStats | null>(null)
  const [system, setSystem] = useState<SystemInfo | null>(null)
  const [trend, setTrend] = useState<TrendData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [metric, setMetric] = useState<(typeof METRIC_OPTIONS)[number]['value']>(
    'escalation_rate',
  )
  const [period, setPeriod] = useState<(typeof PERIODS)[number]>('30d')

  useEffect(() => {
    Promise.all([getDashboardStats(), getSystemInfo().catch(() => null)])
      .then(([statsData, systemData]) => {
        setStats(statsData)
        setSystem(systemData)
      })
      .catch((err) => setError(apiErrorMessage(err, 'Could not load metrics')))
      .finally(() => setLoading(false))
  }, [])

  const loadTrend = useCallback(() => {
    getTrends(metric, period, period === '24h' ? 'hourly' : 'daily')
      .then(setTrend)
      .catch(() => setTrend(null))
  }, [metric, period])

  useEffect(() => loadTrend(), [loadTrend])

  if (loading) return <MetricsSkeleton />

  if (error || !stats) {
    return (
      <div className="flex h-96 flex-col items-center justify-center text-center">
        <ExclamationTriangleIcon className="mb-4 h-12 w-12 text-gray-300" />
        <p className="font-medium text-gray-600">Failed to load metrics</p>
        <p className="mt-1 text-sm text-gray-400">{error ?? 'Is the backend running?'}</p>
      </div>
    )
  }

  const metricConfig = METRIC_OPTIONS.find((option) => option.value === metric)!

  const trendData = (trend?.data ?? []).map((point) => ({
    label: point.bucket.slice(5, 16),
    value: metricConfig.format === 'percent' ? point.value * 100 : point.value,
    count: point.count,
  }))

  const actionData = Object.entries(stats.action_distribution)
    .filter(([, value]) => value > 0)
    .map(([key, value]) => ({
      name: ACTION_LABELS[key] ?? formatLabel(key),
      value,
      color: ACTION_COLORS[key] ?? '#6b7280',
    }))
    .sort((a, b) => b.value - a.value)

  const statusData = Object.entries(stats.status_distribution).filter(([, v]) => v > 0)

  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
      className="space-y-6"
    >
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Metrics</h1>
        <p className="mt-1 text-sm text-gray-500">
          Pipeline performance, enforcement mix and model configuration
        </p>
      </div>

      {/* Headline numbers */}
      <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        <Tile label="Avg triage latency" value={formatDuration(stats.avg_triage_time_ms)} />
        <Tile label="Avg confidence" value={formatPercent(stats.avg_confidence)} />
        <Tile
          label="Avg grounding"
          value={
            stats.avg_grounding_score > 0 ? stats.avg_grounding_score.toFixed(3) : '—'
          }
        />
        <Tile label="Tokens used" value={stats.total_tokens_used.toLocaleString()} />
      </div>

      {/* Trend explorer */}
      <section className="rounded-xl border border-gray-200 bg-white p-5 shadow-sm sm:p-6">
        <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <h3 className="text-base font-semibold text-gray-900">Trend</h3>
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={metric}
              onChange={(e) => setMetric(e.target.value as typeof metric)}
              className="rounded-lg border border-gray-200 bg-white px-3 py-1.5 text-sm text-gray-700 focus:border-primary-400 focus:outline-none focus:ring-2 focus:ring-primary-100"
            >
              {METRIC_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
            <div className="flex rounded-lg border border-gray-200 p-0.5">
              {PERIODS.map((value) => (
                <button
                  key={value}
                  type="button"
                  onClick={() => setPeriod(value)}
                  className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                    period === value
                      ? 'bg-primary-600 text-white'
                      : 'text-gray-500 hover:bg-gray-50'
                  }`}
                >
                  {value}
                </button>
              ))}
            </div>
          </div>
        </div>

        {trendData.length === 0 ? (
          <EmptyChart label="No triage data in this period" />
        ) : (
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={trendData} margin={{ top: 4, right: 8, left: -16, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                <XAxis dataKey="label" tick={{ fontSize: 11 }} tickLine={false} axisLine={false} />
                <YAxis
                  tick={{ fontSize: 11 }}
                  tickLine={false}
                  axisLine={false}
                  tickFormatter={(value: number) =>
                    metricConfig.format === 'percent'
                      ? `${value.toFixed(0)}%`
                      : formatDuration(value)
                  }
                />
                <Tooltip
                  contentStyle={{ borderRadius: 8, border: '1px solid #e5e7eb', fontSize: 12 }}
                  formatter={(value: number) => [
                    metricConfig.format === 'percent'
                      ? `${value.toFixed(1)}%`
                      : formatDuration(value),
                    metricConfig.label,
                  ]}
                />
                <Line
                  type="monotone"
                  dataKey="value"
                  stroke="#6366f1"
                  strokeWidth={2}
                  dot={{ r: 3, fill: '#6366f1' }}
                  activeDot={{ r: 5 }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </section>

      {/* Enforcement mix */}
      <section className="rounded-xl border border-gray-200 bg-white p-5 shadow-sm sm:p-6">
        <h3 className="mb-4 text-base font-semibold text-gray-900">
          Recommended enforcement actions
        </h3>
        {actionData.length === 0 ? (
          <EmptyChart label="No enforcement recommendations yet" />
        ) : (
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={actionData} layout="vertical" margin={{ left: 0, right: 16 }}>
                <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#f1f5f9" />
                <XAxis type="number" tick={{ fontSize: 11 }} allowDecimals={false} />
                <YAxis
                  dataKey="name"
                  type="category"
                  width={150}
                  tick={{ fontSize: 11 }}
                  tickFormatter={(value: string) =>
                    value.length > 20 ? `${value.slice(0, 19)}…` : value
                  }
                />
                <Tooltip
                  cursor={{ fill: 'rgba(99,102,241,0.05)' }}
                  contentStyle={{ borderRadius: 8, border: '1px solid #e5e7eb', fontSize: 12 }}
                />
                <Bar dataKey="value" radius={[0, 4, 4, 0]}>
                  {actionData.map((entry) => (
                    <Cell key={entry.name} fill={entry.color} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </section>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Workflow status */}
        <section className="rounded-xl border border-gray-200 bg-white p-5 shadow-sm sm:p-6">
          <h3 className="mb-4 text-base font-semibold text-gray-900">Workflow status</h3>
          {statusData.length === 0 ? (
            <p className="py-8 text-center text-sm text-gray-400">No reports yet</p>
          ) : (
            <ul className="space-y-2">
              {statusData.map(([status, count]) => {
                const total = statusData.reduce((sum, [, value]) => sum + value, 0)
                const percent = total > 0 ? (count / total) * 100 : 0
                return (
                  <li key={status} className="flex items-center gap-3">
                    <span className="w-28 shrink-0 text-xs text-gray-600">
                      {formatLabel(status)}
                    </span>
                    <div className="h-2 flex-1 overflow-hidden rounded-full bg-gray-100">
                      <motion.div
                        initial={{ width: 0 }}
                        animate={{ width: `${percent}%` }}
                        transition={{ duration: 0.7, ease: [0.22, 1, 0.36, 1] }}
                        className="h-full rounded-full bg-primary-500"
                      />
                    </div>
                    <span className="w-10 shrink-0 text-right text-sm font-semibold tabular-nums text-gray-900">
                      {count}
                    </span>
                  </li>
                )
              })}
            </ul>
          )}
        </section>

        {/* System configuration */}
        <section className="rounded-xl border border-gray-200 bg-white p-5 shadow-sm sm:p-6">
          <h3 className="mb-4 text-base font-semibold text-gray-900">System configuration</h3>
          {system ? (
            <dl className="space-y-2.5 text-sm">
              <ConfigRow label="Provider" value={system.llm_provider} />
              <ConfigRow label="Primary model" value={system.primary_model} mono />
              <ConfigRow label="Fallback model" value={system.fallback_model} mono />
              <ConfigRow label="Embeddings" value={system.embedding_model} mono />
              <ConfigRow label="Pipeline version" value={system.pipeline_version} />
              <ConfigRow
                label="API key"
                value={system.llm_configured ? 'configured' : 'missing'}
                tone={system.llm_configured ? 'ok' : 'warn'}
              />
              {Object.entries(system.guardrails).map(([key, value]) => (
                <ConfigRow key={key} label={formatLabel(key)} value={String(value)} />
              ))}
            </dl>
          ) : (
            <p className="py-8 text-center text-sm text-gray-400">
              System information unavailable
            </p>
          )}
        </section>
      </div>
    </motion.div>
  )
}

// ---------------------------------------------------------------------------
function Tile({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-gray-200 bg-white p-4 shadow-sm">
      <p className="text-xs font-medium uppercase tracking-wide text-gray-500">{label}</p>
      <p className="mt-1 truncate text-xl font-bold text-gray-900" title={value}>
        {value}
      </p>
    </div>
  )
}

function ConfigRow({
  label,
  value,
  mono,
  tone,
}: {
  label: string
  value: string
  mono?: boolean
  tone?: 'ok' | 'warn'
}) {
  const toneClass =
    tone === 'ok' ? 'text-emerald-600' : tone === 'warn' ? 'text-amber-600' : 'text-gray-800'
  return (
    <div className="flex items-baseline justify-between gap-3 border-b border-gray-50 pb-2 last:border-0">
      <dt className="shrink-0 text-gray-500">{label}</dt>
      <dd
        className={`truncate text-right ${mono ? 'font-mono text-xs' : ''} ${toneClass}`}
        title={value}
      >
        {value}
      </dd>
    </div>
  )
}

function EmptyChart({ label }: { label: string }) {
  return (
    <div className="flex h-56 items-center justify-center text-sm text-gray-400">{label}</div>
  )
}

function MetricsSkeleton() {
  return (
    <div className="animate-pulse space-y-6">
      <div className="h-8 w-48 rounded bg-gray-200" />
      <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <div key={i} className="h-20 rounded-xl bg-gray-200" />
        ))}
      </div>
      <div className="h-80 rounded-xl bg-gray-200" />
      <div className="h-80 rounded-xl bg-gray-200" />
    </div>
  )
}
