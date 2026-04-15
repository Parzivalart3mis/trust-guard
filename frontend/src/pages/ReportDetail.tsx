import { useEffect, useState } from 'react'
import { useParams, useNavigate, Link } from 'react-router-dom'
import { getReport, getTriageResult, triggerTriage, Report, TriageResult } from '../api/client'
import { formatDistanceToNow } from 'date-fns'
import toast from 'react-hot-toast'
import {
  ArrowLeftIcon,
  SparklesIcon,
  ExclamationTriangleIcon,
  CheckBadgeIcon,
  ClockIcon,
  CpuChipIcon,
} from '@heroicons/react/24/outline'

const severityMeta: Record<string, { cls: string; label: string }> = {
  P0_critical: { cls: 'bg-red-100 text-red-700 ring-1 ring-red-200', label: 'P0 Critical' },
  P1_high: { cls: 'bg-orange-100 text-orange-700 ring-1 ring-orange-200', label: 'P1 High' },
  P2_medium: { cls: 'bg-yellow-100 text-yellow-700 ring-1 ring-yellow-200', label: 'P2 Medium' },
  P3_low: { cls: 'bg-green-100 text-green-700 ring-1 ring-green-200', label: 'P3 Low' },
  P4_informational: { cls: 'bg-blue-100 text-blue-700 ring-1 ring-blue-200', label: 'P4 Info' },
}

const categoryMeta: Record<string, string> = {
  csam_child_safety: 'bg-red-100 text-red-800',
  violence_threats: 'bg-red-100 text-red-800',
  hate_speech: 'bg-orange-100 text-orange-800',
  harassment_bullying: 'bg-yellow-100 text-yellow-800',
  fraud_scam: 'bg-yellow-100 text-yellow-800',
  spam_inauthentic: 'bg-green-100 text-green-800',
  ip_violation: 'bg-blue-100 text-blue-800',
  other: 'bg-gray-100 text-gray-800',
}

const statusMeta: Record<string, { cls: string }> = {
  human_review: { cls: 'bg-amber-100 text-amber-700' },
  triaged: { cls: 'bg-emerald-100 text-emerald-700' },
  triaging: { cls: 'bg-blue-100 text-blue-700' },
  submitted: { cls: 'bg-gray-100 text-gray-600' },
}

export default function ReportDetail() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const [report, setReport] = useState<Report | null>(null)
  const [triage, setTriage] = useState<TriageResult | null>(null)
  const [loading, setLoading] = useState(true)
  const [triaging, setTriaging] = useState(false)

  useEffect(() => {
    if (!id) return
    Promise.all([getReport(id), getTriageResult(id).catch(() => null)])
      .then(([r, t]) => { setReport(r); setTriage(t) })
      .catch(() => toast.error('Failed to load report'))
      .finally(() => setLoading(false))
  }, [id])

  const handleTriage = async () => {
    if (!id) return
    setTriaging(true)
    try {
      const result = await triggerTriage(id)
      setTriage(result)
      toast.success('Triage completed')
    } catch {
      toast.error('Triage failed')
    } finally {
      setTriaging(false)
    }
  }

  if (loading) {
    return (
      <div className="space-y-6 animate-pulse">
        <div className="h-8 w-64 bg-gray-200 rounded" />
        <div className="grid grid-cols-2 gap-6">
          <div className="h-72 bg-gray-200 rounded-xl" />
          <div className="h-72 bg-gray-200 rounded-xl" />
        </div>
      </div>
    )
  }

  if (!report) {
    return (
      <div className="flex flex-col items-center justify-center h-96 text-center">
        <ExclamationTriangleIcon className="w-12 h-12 text-gray-300 mb-4" />
        <p className="text-gray-500 font-medium">Report not found</p>
        <button
          onClick={() => navigate('/reports')}
          className="mt-4 text-sm text-primary-600 hover:text-primary-800 font-medium"
        >
          Back to Reports
        </button>
      </div>
    )
  }

  const sm = statusMeta[report.status]

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-start justify-between">
        <div>
          <Link
            to="/reports"
            className="inline-flex items-center gap-1.5 text-sm text-gray-400 hover:text-gray-700 mb-3 transition-colors"
          >
            <ArrowLeftIcon className="w-4 h-4" />
            Back to Reports
          </Link>
          <h1 className="text-2xl font-bold text-gray-900">Report Details</h1>
          <p className="text-sm font-mono text-gray-400 mt-1">#{report.id}</p>
        </div>
        <div className="flex items-center gap-2">
          {!triage && (
            <button
              onClick={handleTriage}
              disabled={triaging}
              className="inline-flex items-center gap-2 bg-primary-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-primary-700 disabled:opacity-50 disabled:cursor-not-allowed transition shadow-sm"
            >
              <SparklesIcon className="w-4 h-4" />
              {triaging ? 'Running triage…' : 'Run Triage'}
            </button>
          )}
          <span
            className={`px-3 py-1.5 rounded-lg text-sm font-medium ${sm?.cls ?? 'bg-gray-100 text-gray-600'}`}
          >
            {report.status.replace('_', ' ')}
          </span>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Report Info */}
        <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-6 space-y-5">
          <h2 className="text-base font-semibold text-gray-900">Report Information</h2>

          <div className="grid grid-cols-2 gap-4">
            <Field label="Reporter" value={report.reporter_user_id} mono />
            <Field label="Reported User" value={report.reported_user_id} mono />
            <Field
              label="Content Type"
              value={report.reported_content_type?.replace('_', ' ') ?? 'Unknown'}
              capitalize
            />
            <Field
              label="Submitted"
              value={formatDistanceToNow(new Date(report.created_at), { addSuffix: true })}
            />
          </div>

          <div>
            <p className="text-xs font-semibold text-gray-400 uppercase tracking-wide mb-1.5">
              Report Text
            </p>
            <div className="p-4 bg-gray-50 rounded-lg text-sm text-gray-800 leading-relaxed border border-gray-100">
              {report.report_text}
            </div>
          </div>

          {report.reported_content_text && (
            <div>
              <p className="text-xs font-semibold text-gray-400 uppercase tracking-wide mb-1.5">
                Reported Content
              </p>
              <div className="p-4 bg-gray-50 rounded-lg text-sm text-gray-800 font-mono leading-relaxed border border-gray-100">
                {report.reported_content_text}
              </div>
            </div>
          )}
        </div>

        {/* Triage Result */}
        {triage ? (
          <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-6 space-y-5">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-gray-900">Triage Result</h2>
              {triage.requires_human_review && (
                <span className="inline-flex items-center gap-1.5 bg-red-50 text-red-700 px-2.5 py-1 rounded-full text-xs font-semibold ring-1 ring-red-200">
                  <ExclamationTriangleIcon className="w-3.5 h-3.5" />
                  Human Review
                </span>
              )}
              {!triage.requires_human_review && (
                <span className="inline-flex items-center gap-1.5 bg-emerald-50 text-emerald-700 px-2.5 py-1 rounded-full text-xs font-semibold ring-1 ring-emerald-200">
                  <CheckBadgeIcon className="w-3.5 h-3.5" />
                  Auto Actionable
                </span>
              )}
            </div>

            <div className="grid grid-cols-2 gap-4">
              <div>
                <p className="text-xs font-semibold text-gray-400 uppercase tracking-wide mb-1.5">
                  Category
                </p>
                <div className="flex flex-col gap-1">
                  <span
                    className={`inline-flex w-fit px-2.5 py-1 rounded-full text-xs font-semibold ${
                      categoryMeta[triage.primary_category] ?? 'bg-gray-100 text-gray-800'
                    }`}
                  >
                    {triage.primary_category.replace(/_/g, ' ')}
                  </span>
                  <ConfidenceBar value={triage.category_confidence} label="confidence" />
                </div>
              </div>
              <div>
                <p className="text-xs font-semibold text-gray-400 uppercase tracking-wide mb-1.5">
                  Severity
                </p>
                <div className="flex flex-col gap-1">
                  <span
                    className={`inline-flex w-fit px-2.5 py-1 rounded-full text-xs font-semibold ${
                      severityMeta[triage.severity]?.cls ?? 'bg-gray-100 text-gray-800'
                    }`}
                  >
                    {severityMeta[triage.severity]?.label ?? triage.severity}
                  </span>
                  <p className="text-xs text-gray-400">Score: {triage.priority_score}</p>
                </div>
              </div>
            </div>

            <div className="p-3.5 bg-primary-50 rounded-lg border border-primary-100">
              <p className="text-xs font-semibold text-primary-600 uppercase tracking-wide mb-1">
                Recommended Action
              </p>
              <p className="text-sm font-bold text-primary-800">
                {triage.recommended_action.replace(/_/g, ' ')}
              </p>
              <ConfidenceBar value={triage.action_confidence} label="confidence" className="mt-1.5" />
            </div>

            <div>
              <p className="text-xs font-semibold text-gray-400 uppercase tracking-wide mb-1.5">
                Reasoning
              </p>
              <p className="text-sm text-gray-700 leading-relaxed">{triage.category_reasoning}</p>
            </div>

            <div className="pt-4 border-t border-gray-100 grid grid-cols-3 gap-2">
              <Stat icon={CpuChipIcon} label="Model" value={triage.model_used.split('-').slice(0,3).join('-')} />
              <Stat icon={ClockIcon} label="Latency" value={`${triage.total_latency_ms}ms`} />
              <Stat label="Tokens" value={triage.total_tokens_used.toLocaleString()} />
            </div>
          </div>
        ) : (
          <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-6 flex items-center justify-center">
            <div className="text-center">
              <SparklesIcon className="w-10 h-10 text-gray-200 mx-auto mb-3" />
              <p className="text-gray-500 font-medium">Not yet triaged</p>
              <p className="text-sm text-gray-400 mt-1 mb-4">
                Run triage to classify and score this report
              </p>
              <button
                onClick={handleTriage}
                disabled={triaging}
                className="inline-flex items-center gap-2 bg-primary-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-primary-700 disabled:opacity-50 transition shadow-sm"
              >
                <SparklesIcon className="w-4 h-4" />
                {triaging ? 'Running…' : 'Run Triage'}
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Policy Citations */}
      {triage?.policy_citations && triage.policy_citations.length > 0 && (
        <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-6">
          <h2 className="text-base font-semibold text-gray-900 mb-4">
            Policy Citations
            <span className="ml-2 text-xs font-medium text-gray-400 bg-gray-100 px-2 py-0.5 rounded-full">
              {triage.policy_citations.length}
            </span>
          </h2>
          <div className="space-y-3">
            {triage.policy_citations.map((citation) => (
              <div
                key={citation.chunk_id}
                className="border-l-4 border-primary-400 pl-4 py-2 bg-primary-50/40 rounded-r-lg"
              >
                <div className="flex items-center justify-between mb-1.5">
                  <span className="text-xs font-semibold text-primary-700 bg-primary-100 px-2 py-0.5 rounded">
                    {citation.policy_name}
                  </span>
                  <span className="text-xs text-gray-400 font-mono">
                    score {citation.similarity_score.toFixed(3)}
                  </span>
                </div>
                <p className="text-sm text-gray-700 leading-relaxed">
                  {citation.text.length > 220 ? citation.text.substring(0, 220) + '…' : citation.text}
                </p>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

function Field({
  label,
  value,
  mono,
  capitalize,
}: {
  label: string
  value: string
  mono?: boolean
  capitalize?: boolean
}) {
  return (
    <div>
      <p className="text-xs font-semibold text-gray-400 uppercase tracking-wide mb-0.5">{label}</p>
      <p className={`text-sm text-gray-800 ${mono ? 'font-mono' : ''} ${capitalize ? 'capitalize' : ''}`}>
        {value}
      </p>
    </div>
  )
}

function ConfidenceBar({ value, label, className = '' }: { value: number; label: string; className?: string }) {
  const pct = Math.round(value * 100)
  const color = pct >= 80 ? 'bg-emerald-500' : pct >= 60 ? 'bg-yellow-400' : 'bg-red-400'
  return (
    <div className={`flex items-center gap-2 ${className}`}>
      <div className="flex-1 h-1.5 bg-gray-100 rounded-full overflow-hidden">
        <div className={`h-full rounded-full ${color}`} style={{ width: `${pct}%` }} />
      </div>
      <span className="text-xs text-gray-400 tabular-nums shrink-0">{pct}% {label}</span>
    </div>
  )
}

function Stat({
  icon: Icon,
  label,
  value,
}: {
  icon?: React.ElementType
  label: string
  value: string
}) {
  return (
    <div className="flex flex-col items-center text-center p-2 bg-gray-50 rounded-lg">
      {Icon && <Icon className="w-4 h-4 text-gray-400 mb-1" />}
      <p className="text-xs font-medium text-gray-800 truncate w-full">{value}</p>
      <p className="text-[10px] text-gray-400 mt-0.5">{label}</p>
    </div>
  )
}
