import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { AnimatePresence, motion } from 'framer-motion'
import { formatDistanceToNow } from 'date-fns'
import {
  ArrowPathIcon,
  ClipboardDocumentListIcon,
  ExclamationTriangleIcon,
  FunnelIcon,
  MagnifyingGlassIcon,
  PlusCircleIcon,
} from '@heroicons/react/24/outline'

import {
  apiErrorMessage,
  getReports,
  type Report,
  type ReportListParams,
} from '../api/client'
import {
  CATEGORY_LABELS,
  SEVERITY_META,
  STATUS_META,
  formatLabel,
} from '../lib/labels'

const PER_PAGE = 20

const STATUS_OPTIONS = [
  'submitted',
  'triaging',
  'triaged',
  'human_review',
  'action_taken',
  'dismissed',
] as const

export default function Reports() {
  const [reports, setReports] = useState<Report[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [total, setTotal] = useState(0)
  const [totalPages, setTotalPages] = useState(0)

  const [page, setPage] = useState(1)
  const [status, setStatus] = useState('')
  const [category, setCategory] = useState('')
  const [severity, setSeverity] = useState('')
  const [reviewOnly, setReviewOnly] = useState(false)
  const [search, setSearch] = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [sortBy, setSortBy] = useState<ReportListParams['sort_by']>('created_at')

  // Debounce the search box so typing does not fire a request per keystroke.
  useEffect(() => {
    const timer = setTimeout(() => setDebouncedSearch(search.trim()), 350)
    return () => clearTimeout(timer)
  }, [search])

  // Any filter change invalidates the current page number.
  useEffect(() => {
    setPage(1)
  }, [status, category, severity, reviewOnly, debouncedSearch, sortBy])

  const fetchReports = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await getReports({
        page,
        per_page: PER_PAGE,
        status: status || undefined,
        // These were collected by the old UI and then never sent, so
        // selecting a category silently did nothing.
        category: category || undefined,
        severity: severity || undefined,
        requires_review: reviewOnly || undefined,
        search: debouncedSearch || undefined,
        sort_by: sortBy,
        sort_order: 'desc',
      })
      setReports(data.items)
      setTotal(data.total)
      setTotalPages(data.pages)
    } catch (err) {
      setError(apiErrorMessage(err, 'Could not load reports'))
      setReports([])
      setTotal(0)
      setTotalPages(0)
    } finally {
      setLoading(false)
    }
  }, [page, status, category, severity, reviewOnly, debouncedSearch, sortBy])

  useEffect(() => {
    void fetchReports()
  }, [fetchReports])

  const hasFilters = useMemo(
    () => Boolean(status || category || severity || reviewOnly || debouncedSearch),
    [status, category, severity, reviewOnly, debouncedSearch],
  )

  const clearFilters = () => {
    setStatus('')
    setCategory('')
    setSeverity('')
    setReviewOnly(false)
    setSearch('')
  }

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Abuse reports</h1>
          <p className="mt-1 text-sm text-gray-500">
            {total > 0
              ? `${total.toLocaleString()} report${total === 1 ? '' : 's'}${
                  hasFilters ? ' matching your filters' : ' total'
                }`
              : 'Review and triage incoming reports'}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => void fetchReports()}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm font-medium text-gray-600 transition-colors hover:bg-gray-50 disabled:opacity-50"
          >
            <ArrowPathIcon className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
          <Link
            to="/app/submit"
            className="inline-flex items-center gap-1.5 rounded-lg bg-primary-600 px-3 py-2 text-sm font-semibold text-white transition-colors hover:bg-primary-700"
          >
            <PlusCircleIcon className="h-4 w-4" />
            New report
          </Link>
        </div>
      </div>

      {/* Filters */}
      <div className="rounded-xl border border-gray-200 bg-white p-4">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
          <div className="relative flex-1">
            <MagnifyingGlassIcon className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search report text or user ID…"
              className="w-full rounded-lg border border-gray-200 py-2 pl-9 pr-3 text-sm placeholder:text-gray-400 focus:border-primary-400 focus:outline-none focus:ring-2 focus:ring-primary-100"
            />
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <FunnelIcon
              className={`h-4 w-4 shrink-0 ${hasFilters ? 'text-primary-600' : 'text-gray-400'}`}
            />
            <Select value={status} onChange={setStatus} label="All statuses">
              {STATUS_OPTIONS.map((value) => (
                <option key={value} value={value}>
                  {formatLabel(value)}
                </option>
              ))}
            </Select>
            <Select value={category} onChange={setCategory} label="All categories">
              {Object.entries(CATEGORY_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </Select>
            <Select value={severity} onChange={setSeverity} label="All severities">
              {Object.entries(SEVERITY_META).map(([value, meta]) => (
                <option key={value} value={value}>
                  {meta.label}
                </option>
              ))}
            </Select>
            <Select
              value={sortBy ?? 'created_at'}
              onChange={(value) => setSortBy(value as ReportListParams['sort_by'])}
              label={null}
            >
              <option value="created_at">Newest first</option>
              <option value="priority">Highest priority</option>
              <option value="updated_at">Recently updated</option>
            </Select>

            <label className="flex cursor-pointer select-none items-center gap-1.5 rounded-lg border border-gray-200 px-3 py-2 text-sm text-gray-600 transition-colors hover:bg-gray-50">
              <input
                type="checkbox"
                checked={reviewOnly}
                onChange={(e) => setReviewOnly(e.target.checked)}
                className="h-3.5 w-3.5 rounded border-gray-300 text-primary-600 focus:ring-primary-500"
              />
              Needs review
            </label>

            {hasFilters && (
              <button
                type="button"
                onClick={clearFilters}
                className="text-xs text-gray-500 underline transition-colors hover:text-gray-800"
              >
                Clear
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Results */}
      <div className="overflow-hidden rounded-xl border border-gray-200 bg-white shadow-sm">
        {error ? (
          <EmptyState
            icon={ExclamationTriangleIcon}
            title="Could not load reports"
            body={error}
            action={
              <button
                type="button"
                onClick={() => void fetchReports()}
                className="rounded-lg bg-primary-600 px-4 py-2 text-sm font-semibold text-white hover:bg-primary-700"
              >
                Try again
              </button>
            }
          />
        ) : loading ? (
          <div className="divide-y divide-gray-50">
            {Array.from({ length: 6 }).map((_, i) => (
              <div key={i} className="flex animate-pulse items-center gap-4 px-6 py-4">
                <div className="flex-1 space-y-2">
                  <div className="h-3.5 w-32 rounded bg-gray-200" />
                  <div className="h-3 w-64 rounded bg-gray-100" />
                </div>
                <div className="h-5 w-20 rounded-full bg-gray-200" />
                <div className="h-5 w-16 rounded-full bg-gray-200" />
              </div>
            ))}
          </div>
        ) : reports.length === 0 ? (
          <EmptyState
            icon={ClipboardDocumentListIcon}
            title="No reports found"
            body={
              hasFilters
                ? 'No reports match the current filters.'
                : 'Submit a report to see the triage pipeline in action.'
            }
            action={
              hasFilters ? (
                <button
                  type="button"
                  onClick={clearFilters}
                  className="rounded-lg border border-gray-200 px-4 py-2 text-sm font-medium text-gray-600 hover:bg-gray-50"
                >
                  Clear filters
                </button>
              ) : (
                <Link
                  to="/app/submit"
                  className="rounded-lg bg-primary-600 px-4 py-2 text-sm font-semibold text-white hover:bg-primary-700"
                >
                  Submit a report
                </Link>
              )
            }
          />
        ) : (
          <>
            {/* Desktop table */}
            <div className="hidden overflow-x-auto md:block">
              <table className="min-w-full">
                <thead>
                  <tr className="border-b border-gray-100 bg-gray-50">
                    <Th>Report</Th>
                    <Th>Category</Th>
                    <Th>Severity</Th>
                    <Th>Status</Th>
                    <Th>Submitted</Th>
                    <Th className="text-right">Action</Th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-50">
                  <AnimatePresence initial={false}>
                    {reports.map((report) => (
                      <motion.tr
                        key={report.id}
                        initial={{ opacity: 0 }}
                        animate={{ opacity: 1 }}
                        exit={{ opacity: 0 }}
                        className="group transition-colors hover:bg-gray-50"
                      >
                        <td className="max-w-sm px-6 py-4">
                          <p className="font-mono text-sm font-medium text-gray-700">
                            #{report.id.slice(0, 8)}
                          </p>
                          <p className="mt-0.5 max-w-xs truncate text-xs text-gray-400">
                            {report.report_text}
                          </p>
                        </td>
                        <td className="whitespace-nowrap px-4 py-4">
                          <CategoryBadge category={report.primary_category} />
                        </td>
                        <td className="whitespace-nowrap px-4 py-4">
                          <SeverityBadge
                            severity={report.severity}
                            priority={report.priority_score}
                          />
                        </td>
                        <td className="whitespace-nowrap px-4 py-4">
                          <StatusBadge
                            status={report.status}
                            needsReview={report.requires_human_review}
                          />
                        </td>
                        <td className="whitespace-nowrap px-4 py-4 text-sm text-gray-400">
                          {formatDistanceToNow(new Date(report.created_at), {
                            addSuffix: true,
                          })}
                        </td>
                        <td className="whitespace-nowrap px-4 py-4 text-right">
                          <Link
                            to={`/app/reports/${report.id}`}
                            className="text-sm font-medium text-primary-600 transition-opacity hover:text-primary-800 md:opacity-0 md:group-hover:opacity-100"
                          >
                            View →
                          </Link>
                        </td>
                      </motion.tr>
                    ))}
                  </AnimatePresence>
                </tbody>
              </table>
            </div>

            {/* Mobile cards */}
            <ul className="divide-y divide-gray-100 md:hidden">
              {reports.map((report) => (
                <li key={report.id}>
                  <Link
                    to={`/app/reports/${report.id}`}
                    className="block px-4 py-4 transition-colors active:bg-gray-50"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <p className="font-mono text-sm font-medium text-gray-700">
                        #{report.id.slice(0, 8)}
                      </p>
                      <StatusBadge
                        status={report.status}
                        needsReview={report.requires_human_review}
                      />
                    </div>
                    <p className="mt-1.5 line-clamp-2 text-xs text-gray-500">
                      {report.report_text}
                    </p>
                    <div className="mt-2.5 flex flex-wrap items-center gap-2">
                      <CategoryBadge category={report.primary_category} />
                      <SeverityBadge
                        severity={report.severity}
                        priority={report.priority_score}
                      />
                      <span className="ml-auto text-[11px] text-gray-400">
                        {formatDistanceToNow(new Date(report.created_at), {
                          addSuffix: true,
                        })}
                      </span>
                    </div>
                  </Link>
                </li>
              ))}
            </ul>

            {totalPages > 1 && (
              <div className="flex items-center justify-between border-t border-gray-100 bg-gray-50 px-4 py-3 sm:px-6">
                <p className="text-sm text-gray-500">
                  Page {page} of {totalPages}
                </p>
                <div className="flex items-center gap-2">
                  <PageButton
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    disabled={page === 1}
                  >
                    Prev
                  </PageButton>
                  <PageButton
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    disabled={page >= totalPages}
                  >
                    Next
                  </PageButton>
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Presentational helpers
// ---------------------------------------------------------------------------
function Th({ children, className = '' }: { children: React.ReactNode; className?: string }) {
  return (
    <th
      className={`px-4 py-3 text-left text-xs font-semibold uppercase tracking-wide text-gray-500 first:px-6 ${className}`}
    >
      {children}
    </th>
  )
}

function Select({
  value,
  onChange,
  label,
  children,
}: {
  value: string
  onChange: (value: string) => void
  label: string | null
  children: React.ReactNode
}) {
  return (
    <select
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className="rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm text-gray-700 transition-colors focus:border-primary-400 focus:outline-none focus:ring-2 focus:ring-primary-100"
    >
      {label !== null && <option value="">{label}</option>}
      {children}
    </select>
  )
}

function CategoryBadge({ category }: { category?: string | null }) {
  if (!category) return <span className="text-xs text-gray-300">—</span>
  return (
    <span className="inline-flex rounded-full bg-gray-100 px-2.5 py-1 text-xs font-medium text-gray-700">
      {CATEGORY_LABELS[category] ?? formatLabel(category)}
    </span>
  )
}

function SeverityBadge({
  severity,
  priority,
}: {
  severity?: string | null
  priority?: number | null
}) {
  if (!severity) return <span className="text-xs text-gray-300">—</span>
  const meta = SEVERITY_META[severity]
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ${
        meta?.badge ?? 'bg-gray-100 text-gray-600'
      }`}
      title={priority != null ? `Priority ${priority}/100` : undefined}
    >
      {meta?.label ?? severity}
    </span>
  )
}

function StatusBadge({ status, needsReview }: { status: string; needsReview: boolean }) {
  const meta = STATUS_META[status]
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ${
        meta?.badge ?? 'bg-gray-100 text-gray-600'
      }`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${meta?.dot ?? 'bg-gray-400'}`} />
      {needsReview && status === 'human_review' ? 'Needs review' : formatLabel(status)}
    </span>
  )
}

function PageButton({
  children,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      type="button"
      {...props}
      className="rounded-lg border border-gray-200 bg-white px-3 py-1.5 text-sm font-medium text-gray-600 transition-colors hover:bg-gray-50 disabled:cursor-not-allowed disabled:opacity-40"
    >
      {children}
    </button>
  )
}

function EmptyState({
  icon: Icon,
  title,
  body,
  action,
}: {
  icon: React.ComponentType<{ className?: string }>
  title: string
  body: string
  action?: React.ReactNode
}) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-20 text-center">
      <Icon className="mb-4 h-12 w-12 text-gray-200" />
      <p className="font-medium text-gray-600">{title}</p>
      <p className="mt-1 max-w-sm text-sm text-gray-400">{body}</p>
      {action && <div className="mt-5">{action}</div>}
    </div>
  )
}
