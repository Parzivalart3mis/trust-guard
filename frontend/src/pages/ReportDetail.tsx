import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { motion } from 'framer-motion'
import { format, formatDistanceToNow } from 'date-fns'
import toast from 'react-hot-toast'
import {
  ArrowLeftIcon,
  ArrowPathIcon,
  CheckBadgeIcon,
  ClockIcon,
  CpuChipIcon,
  DocumentTextIcon,
  ExclamationTriangleIcon,
  ShieldExclamationIcon,
  SparklesIcon,
} from '@heroicons/react/24/outline'

import {
  apiErrorMessage,
  getReport,
  getReportAudit,
  getTriageResult,
  triggerTriage,
  updateReport,
  type AuditEvent,
  type Report,
  type ReportStatus,
  type TriageResult,
} from '../api/client'
import {
  ACTION_LABELS,
  CATEGORY_COLORS,
  CATEGORY_LABELS,
  HIGH_IMPACT_ACTIONS,
  SEVERITY_META,
  STATUS_META,
  formatDuration,
  formatLabel,
  formatPercent,
} from '../lib/labels'

const REVIEWER_ID = 'reviewer_console'

const RESOLUTIONS: Array<{ status: ReportStatus; label: string; tone: string }> = [
  {
    status: 'action_taken',
    label: 'Uphold & action',
    tone: 'bg-emerald-600 hover:bg-emerald-700 text-white',
  },
  {
    status: 'dismissed',
    label: 'Dismiss',
    tone: 'border border-gray-200 text-gray-600 hover:bg-gray-50',
  },
]

export default function ReportDetail() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()

  const [report, setReport] = useState<Report | null>(null)
  const [triage, setTriage] = useState<TriageResult | null>(null)
  const [audit, setAudit] = useState<AuditEvent[]>([])
  const [loading, setLoading] = useState(true)
  const [notFound, setNotFound] = useState(false)
  const [triaging, setTriaging] = useState(false)
  const [saving, setSaving] = useState(false)
  const [notes, setNotes] = useState('')

  const load = useCallback(async () => {
    if (!id) return
    setLoading(true)
    try {
      // Triage and audit are optional — an untriaged report is a valid state.
      const [reportData, triageData, auditData] = await Promise.all([
        getReport(id),
        getTriageResult(id).catch(() => null),
        getReportAudit(id).catch(() => null),
      ])
      setReport(reportData)
      setTriage(triageData)
      setAudit(auditData?.events ?? [])
      setNotes(reportData.reviewer_notes ?? '')
    } catch (error) {
      setNotFound(true)
      toast.error(apiErrorMessage(error, 'Could not load the report'))
    } finally {
      setLoading(false)
    }
  }, [id])

  useEffect(() => {
    void load()
  }, [load])

  const handleTriage = async (force = false) => {
    if (!id) return
    setTriaging(true)
    const toastId = toast.loading(force ? 'Re-running triage…' : 'Running triage…')
    try {
      const result = await triggerTriage(id, force)
      setTriage(result)
      toast.success('Triage complete', { id: toastId })
      // Status and audit trail both changed.
      const [reportData, auditData] = await Promise.all([
        getReport(id),
        getReportAudit(id).catch(() => null),
      ])
      setReport(reportData)
      setAudit(auditData?.events ?? [])
    } catch (error) {
      toast.error(apiErrorMessage(error, 'Triage failed'), { id: toastId })
    } finally {
      setTriaging(false)
    }
  }

  const handleResolve = async (status: ReportStatus) => {
    if (!id) return
    setSaving(true)
    try {
      const updated = await updateReport(id, REVIEWER_ID, {
        status,
        reviewer_notes: notes.trim() || undefined,
      })
      setReport(updated)
      const auditData = await getReportAudit(id).catch(() => null)
      setAudit(auditData?.events ?? [])
      toast.success(`Report marked as ${formatLabel(status).toLowerCase()}`)
    } catch (error) {
      toast.error(apiErrorMessage(error, 'Could not update the report'))
    } finally {
      setSaving(false)
    }
  }

  if (loading) return <DetailSkeleton />

  if (notFound || !report) {
    return (
      <div className="flex h-96 flex-col items-center justify-center text-center">
        <ExclamationTriangleIcon className="mb-4 h-12 w-12 text-gray-300" />
        <p className="font-medium text-gray-600">Report not found</p>
        <button
          type="button"
          onClick={() => navigate('/app/reports')}
          className="mt-4 text-sm font-medium text-primary-600 hover:text-primary-800"
        >
          Back to reports
        </button>
      </div>
    )
  }

  const statusMeta = STATUS_META[report.status]

  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
      className="space-y-6"
    >
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <Link
            to="/app/reports"
            className="mb-3 inline-flex items-center gap-1.5 text-sm text-gray-400 transition-colors hover:text-gray-700"
          >
            <ArrowLeftIcon className="h-4 w-4" />
            Back to reports
          </Link>
          <h1 className="text-2xl font-bold text-gray-900">Report details</h1>
          <p className="mt-1 truncate font-mono text-sm text-gray-400">#{report.id}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => void handleTriage(Boolean(triage))}
            disabled={triaging}
            className="inline-flex items-center gap-2 rounded-lg bg-primary-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-primary-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {triaging ? (
              <ArrowPathIcon className="h-4 w-4 animate-spin" />
            ) : (
              <SparklesIcon className="h-4 w-4" />
            )}
            {triaging ? 'Running…' : triage ? 'Re-run triage' : 'Run triage'}
          </button>
          <span
            className={`rounded-lg px-3 py-1.5 text-sm font-medium ${
              statusMeta?.badge ?? 'bg-gray-100 text-gray-600'
            }`}
          >
            {formatLabel(report.status)}
          </span>
        </div>
      </div>

      {triage?.requires_human_review && (
        <div className="flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4">
          <ShieldExclamationIcon className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
          <div>
            <p className="text-sm font-semibold text-amber-900">Human review required</p>
            <p className="mt-0.5 text-sm text-amber-800">
              {triage.human_review_reason ?? 'This report was escalated by the guardrails.'}
            </p>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Report information */}
        <Card title="Report information">
          <div className="grid grid-cols-2 gap-4">
            <Field label="Reporter" value={report.reporter_user_id} mono />
            <Field label="Reported user" value={report.reported_user_id} mono />
            <Field
              label="Content type"
              value={formatLabel(report.reported_content_type ?? 'unknown')}
            />
            <Field
              label="Submitted"
              value={formatDistanceToNow(new Date(report.created_at), { addSuffix: true })}
              title={format(new Date(report.created_at), 'PPpp')}
            />
          </div>

          <Block label="Report text">{report.report_text}</Block>
          {report.reported_content_text && (
            <Block label="Reported content" mono>
              {report.reported_content_text}
            </Block>
          )}
        </Card>

        {/* Triage result */}
        {triage ? (
          <Card title="Triage result">
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`rounded-full px-2.5 py-1 text-xs font-semibold ${
                  CATEGORY_COLORS[triage.primary_category]?.badge ?? 'bg-gray-100 text-gray-700'
                }`}
              >
                {CATEGORY_LABELS[triage.primary_category] ??
                  formatLabel(triage.primary_category)}
              </span>
              {triage.secondary_category && (
                <span className="rounded-full bg-gray-100 px-2.5 py-1 text-xs font-medium text-gray-500">
                  also {CATEGORY_LABELS[triage.secondary_category]}
                </span>
              )}
              <span
                className={`rounded-full px-2.5 py-1 text-xs font-semibold ${
                  SEVERITY_META[triage.severity]?.badge ?? 'bg-gray-100 text-gray-600'
                }`}
              >
                {SEVERITY_META[triage.severity]?.label ?? triage.severity}
              </span>
              {triage.is_auto_actionable && (
                <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2.5 py-1 text-xs font-medium text-emerald-700">
                  <CheckBadgeIcon className="h-3.5 w-3.5" />
                  Auto-actionable
                </span>
              )}
            </div>

            <ConfidenceBar
              label="Category confidence"
              value={triage.category_confidence}
              detail={triage.category_reasoning}
            />
            <ConfidenceBar
              label="Severity confidence"
              value={triage.severity_confidence}
              detail={`Priority ${triage.priority_score}/100 — ${triage.severity_reasoning}`}
            />

            <div className="rounded-lg border border-gray-100 bg-gray-50 p-4">
              <p className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-gray-400">
                Recommended action
              </p>
              <div className="flex flex-wrap items-center gap-2">
                <span
                  className={`rounded-lg px-3 py-1.5 text-sm font-semibold ${
                    HIGH_IMPACT_ACTIONS.has(triage.recommended_action)
                      ? 'bg-red-100 text-red-700'
                      : 'bg-blue-100 text-blue-700'
                  }`}
                >
                  {ACTION_LABELS[triage.recommended_action] ??
                    formatLabel(triage.recommended_action)}
                </span>
                <span className="text-xs text-gray-400">
                  {formatPercent(triage.action_confidence)} confidence
                </span>
              </div>
              <p className="mt-2.5 text-sm leading-relaxed text-gray-600">
                {triage.action_justification}
              </p>
            </div>

            <div className="grid grid-cols-3 gap-3 border-t border-gray-100 pt-4">
              <Metric
                icon={CpuChipIcon}
                label="Model"
                value={triage.model_used.replace('gemini-', '')}
              />
              <Metric
                icon={ClockIcon}
                label="Latency"
                value={formatDuration(triage.total_latency_ms)}
              />
              <Metric
                icon={SparklesIcon}
                label="Tokens"
                value={triage.total_tokens_used.toLocaleString()}
              />
            </div>
          </Card>
        ) : (
          <Card title="Triage result">
            <div className="flex flex-col items-center justify-center py-12 text-center">
              <SparklesIcon className="mb-3 h-10 w-10 text-gray-200" />
              <p className="text-sm font-medium text-gray-500">Not yet triaged</p>
              <p className="mt-1 max-w-xs text-xs text-gray-400">
                Run the pipeline to classify this report, score its severity and get a
                policy-grounded recommendation.
              </p>
            </div>
          </Card>
        )}
      </div>

      {/* Policy grounding */}
      {triage && (
        <Card
          title="Policy grounding"
          subtitle={
            triage.policy_citations.length > 0
              ? `${triage.policy_citations.length} passage${
                  triage.policy_citations.length === 1 ? '' : 's'
                } retrieved · average similarity ${(triage.grounding_score ?? 0).toFixed(3)}`
              : 'No policy passages cleared the similarity threshold'
          }
        >
          {triage.policy_citations.length > 0 ? (
            <ul className="space-y-3">
              {triage.policy_citations.map((citation, index) => (
                <li
                  key={`${citation.chunk_id}-${index}`}
                  className="rounded-lg border border-gray-100 bg-gray-50 p-4"
                >
                  <div className="mb-2 flex items-center justify-between gap-3">
                    <span className="inline-flex items-center gap-1.5 text-sm font-medium text-gray-700">
                      <DocumentTextIcon className="h-4 w-4 text-gray-400" />
                      {citation.policy_name}
                    </span>
                    <span className="shrink-0 rounded-full bg-white px-2 py-0.5 text-xs font-medium text-gray-500 ring-1 ring-gray-200">
                      {citation.similarity_score.toFixed(3)}
                    </span>
                  </div>
                  <p className="whitespace-pre-line text-sm leading-relaxed text-gray-600">
                    {citation.text.length > 600
                      ? `${citation.text.slice(0, 600)}…`
                      : citation.text}
                  </p>
                </li>
              ))}
            </ul>
          ) : (
            <p className="py-6 text-center text-sm text-gray-400">
              The recommendation is ungrounded. Seed the policy documents with{' '}
              <code className="rounded bg-gray-100 px-1.5 py-0.5 text-xs">make seed-policies</code>{' '}
              to enable retrieval.
            </p>
          )}
        </Card>
      )}

      {/* Guardrails */}
      {triage && triage.guardrails_triggered.length > 0 && (
        <Card title="Guardrails triggered">
          <ul className="space-y-2">
            {triage.guardrails_triggered.map((guardrail, index) => (
              <li
                key={index}
                className="flex items-start gap-3 rounded-lg border border-gray-100 bg-gray-50 p-3"
              >
                <ShieldExclamationIcon className="mt-0.5 h-4 w-4 shrink-0 text-amber-500" />
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium text-gray-700">
                    {formatLabel(String(guardrail.type ?? 'guardrail'))}
                  </p>
                  <p className="mt-0.5 break-words font-mono text-xs text-gray-500">
                    {Object.entries(guardrail)
                      .filter(([key]) => key !== 'type')
                      .map(([key, value]) => `${key}: ${JSON.stringify(value)}`)
                      .join('  ·  ')}
                  </p>
                </div>
              </li>
            ))}
          </ul>
        </Card>
      )}

      {/* Reviewer decision */}
      <Card
        title="Reviewer decision"
        subtitle="Recorded in the audit trail against your reviewer ID"
      >
        <textarea
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          rows={3}
          maxLength={5000}
          placeholder="Notes for the audit trail (optional)…"
          className="w-full resize-y rounded-lg border border-gray-200 px-3 py-2 text-sm placeholder:text-gray-400 focus:border-primary-400 focus:outline-none focus:ring-2 focus:ring-primary-100"
        />
        <div className="flex flex-wrap gap-2">
          {RESOLUTIONS.map((resolution) => (
            <button
              key={resolution.status}
              type="button"
              disabled={saving || report.status === resolution.status}
              onClick={() => void handleResolve(resolution.status)}
              className={`rounded-lg px-4 py-2 text-sm font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${resolution.tone}`}
            >
              {resolution.label}
            </button>
          ))}
        </div>
        {report.reviewer_notes && (
          <p className="text-xs text-gray-400">
            Last note: &ldquo;{report.reviewer_notes}&rdquo;
          </p>
        )}
      </Card>

      {/* Audit trail */}
      {audit.length > 0 && (
        <Card title="Audit trail" subtitle={`${audit.length} events`}>
          <ol className="relative space-y-4 border-l border-gray-200 pl-5">
            {audit.map((event) => (
              <li key={event.id} className="relative">
                <span className="absolute -left-[1.4rem] top-1.5 h-2 w-2 rounded-full bg-primary-500 ring-4 ring-white" />
                <div className="flex flex-wrap items-baseline gap-x-2">
                  <p className="font-mono text-sm font-medium text-gray-700">
                    {event.event_type}
                  </p>
                  <span className="text-xs text-gray-400">{event.actor}</span>
                  <span className="ml-auto text-xs text-gray-400">
                    {format(new Date(event.created_at), 'HH:mm:ss')}
                  </span>
                </div>
                {Object.keys(event.details).length > 0 && (
                  <pre className="mt-1.5 overflow-x-auto rounded-lg bg-gray-50 p-2.5 text-[11px] leading-relaxed text-gray-500">
                    {JSON.stringify(event.details, null, 2)}
                  </pre>
                )}
              </li>
            ))}
          </ol>
        </Card>
      )}
    </motion.div>
  )
}

// ---------------------------------------------------------------------------
// Presentational helpers
// ---------------------------------------------------------------------------
function Card({
  title,
  subtitle,
  children,
}: {
  title: string
  subtitle?: string
  children: React.ReactNode
}) {
  return (
    <section className="space-y-4 rounded-xl border border-gray-200 bg-white p-5 shadow-sm sm:p-6">
      <div>
        <h2 className="text-base font-semibold text-gray-900">{title}</h2>
        {subtitle && <p className="mt-0.5 text-xs text-gray-400">{subtitle}</p>}
      </div>
      {children}
    </section>
  )
}

function Field({
  label,
  value,
  mono,
  title,
}: {
  label: string
  value: string
  mono?: boolean
  title?: string
}) {
  return (
    <div className="min-w-0">
      <p className="text-xs font-semibold uppercase tracking-wide text-gray-400">{label}</p>
      <p
        title={title}
        className={`mt-0.5 truncate text-sm text-gray-800 ${mono ? 'font-mono' : ''}`}
      >
        {value}
      </p>
    </div>
  )
}

function Block({
  label,
  children,
  mono,
}: {
  label: string
  children: React.ReactNode
  mono?: boolean
}) {
  return (
    <div>
      <p className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-gray-400">
        {label}
      </p>
      <div
        className={`whitespace-pre-line rounded-lg border border-gray-100 bg-gray-50 p-4 text-sm leading-relaxed text-gray-800 ${
          mono ? 'font-mono' : ''
        }`}
      >
        {children}
      </div>
    </div>
  )
}

function ConfidenceBar({
  label,
  value,
  detail,
}: {
  label: string
  value: number
  detail: string
}) {
  // Below 0.5 the pipeline forces human review — colour reflects that boundary.
  const tone = value >= 0.85 ? 'bg-emerald-500' : value >= 0.5 ? 'bg-amber-500' : 'bg-red-500'
  return (
    <div>
      <div className="mb-1.5 flex items-baseline justify-between">
        <span className="text-xs font-semibold uppercase tracking-wide text-gray-400">
          {label}
        </span>
        <span className="text-sm font-medium text-gray-700">{formatPercent(value)}</span>
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-gray-100">
        <motion.div
          initial={{ width: 0 }}
          animate={{ width: `${Math.min(100, value * 100)}%` }}
          transition={{ duration: 0.7, ease: [0.22, 1, 0.36, 1] }}
          className={`h-full rounded-full ${tone}`}
        />
      </div>
      <p className="mt-1.5 text-sm leading-relaxed text-gray-600">{detail}</p>
    </div>
  )
}

function Metric({
  icon: Icon,
  label,
  value,
}: {
  icon: React.ComponentType<{ className?: string }>
  label: string
  value: string
}) {
  return (
    <div className="text-center">
      <Icon className="mx-auto mb-1 h-4 w-4 text-gray-300" />
      <p className="truncate text-sm font-semibold text-gray-800" title={value}>
        {value}
      </p>
      <p className="text-[10px] uppercase tracking-wide text-gray-400">{label}</p>
    </div>
  )
}

function DetailSkeleton() {
  return (
    <div className="animate-pulse space-y-6">
      <div className="h-8 w-64 rounded bg-gray-200" />
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="h-80 rounded-xl bg-gray-200" />
        <div className="h-80 rounded-xl bg-gray-200" />
      </div>
      <div className="h-40 rounded-xl bg-gray-200" />
    </div>
  )
}
