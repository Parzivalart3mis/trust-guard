import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { getReports, Report } from '../api/client'
import { formatDistanceToNow } from 'date-fns'
import { ClipboardDocumentListIcon, FunnelIcon } from '@heroicons/react/24/outline'

const severityBadge: Record<string, string> = {
  P0_critical: 'bg-red-100 text-red-700 ring-1 ring-red-200',
  P1_high: 'bg-orange-100 text-orange-700 ring-1 ring-orange-200',
  P2_medium: 'bg-yellow-100 text-yellow-700 ring-1 ring-yellow-200',
  P3_low: 'bg-green-100 text-green-700 ring-1 ring-green-200',
  P4_informational: 'bg-blue-100 text-blue-700 ring-1 ring-blue-200',
}

const statusBadge: Record<string, string> = {
  submitted: 'bg-gray-100 text-gray-600 ring-1 ring-gray-200',
  triaging: 'bg-blue-100 text-blue-700 ring-1 ring-blue-200',
  triaged: 'bg-emerald-100 text-emerald-700 ring-1 ring-emerald-200',
  human_review: 'bg-amber-100 text-amber-700 ring-1 ring-amber-200',
  resolved: 'bg-purple-100 text-purple-700 ring-1 ring-purple-200',
}

const statusDot: Record<string, string> = {
  submitted: 'bg-gray-400',
  triaging: 'bg-blue-500 animate-pulse',
  triaged: 'bg-emerald-500',
  human_review: 'bg-amber-500',
  resolved: 'bg-purple-500',
}

export default function Reports() {
  const [reports, setReports] = useState<Report[]>([])
  const [loading, setLoading] = useState(true)
  const [page, setPage] = useState(1)
  const [total, setTotal] = useState(0)
  const [totalPages, setTotalPages] = useState(1)
  const [statusFilter, setStatusFilter] = useState('')
  const [categoryFilter, setCategoryFilter] = useState('')

  useEffect(() => {
    setPage(1)
  }, [statusFilter, categoryFilter])

  useEffect(() => {
    const fetchReports = async () => {
      setLoading(true)
      try {
        const data = await getReports({
          page,
          per_page: 20,
          ...(statusFilter ? { status: statusFilter } : {}),
        })
        setReports(data.items)
        setTotal(data.total)
        setTotalPages(data.pages)
      } catch (error) {
        console.error('Failed to fetch reports:', error)
      } finally {
        setLoading(false)
      }
    }
    fetchReports()
  }, [page, statusFilter, categoryFilter])

  const hasActiveFilters = statusFilter || categoryFilter

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Abuse Reports</h1>
          <p className="text-sm text-gray-500 mt-1">
            {total > 0 ? `${total.toLocaleString()} reports total` : 'Review and manage incoming reports'}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <FunnelIcon
            className={`w-4 h-4 ${hasActiveFilters ? 'text-primary-600' : 'text-gray-400'}`}
          />
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="border border-gray-200 rounded-lg px-3 py-2 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-primary-500 focus:border-transparent transition"
          >
            <option value="">All Statuses</option>
            <option value="submitted">Submitted</option>
            <option value="triaging">Triaging</option>
            <option value="triaged">Triaged</option>
            <option value="human_review">Human Review</option>
          </select>
          <select
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="border border-gray-200 rounded-lg px-3 py-2 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-primary-500 focus:border-transparent transition"
          >
            <option value="">All Categories</option>
            <option value="fraud_scam">Fraud & Scam</option>
            <option value="harassment_bullying">Harassment</option>
            <option value="hate_speech">Hate Speech</option>
            <option value="violence_threats">Violence</option>
            <option value="spam_inauthentic">Spam</option>
            <option value="csam_child_safety">Child Safety</option>
            <option value="ip_violation">IP Violation</option>
            <option value="other">Other</option>
          </select>
          {hasActiveFilters && (
            <button
              onClick={() => { setStatusFilter(''); setCategoryFilter('') }}
              className="text-xs text-gray-500 hover:text-gray-800 underline"
            >
              Clear
            </button>
          )}
        </div>
      </div>

      {/* Table Card */}
      <div className="bg-white rounded-xl border border-gray-100 shadow-sm overflow-hidden">
        {loading ? (
          <div className="divide-y divide-gray-50">
            {[...Array(6)].map((_, i) => (
              <div key={i} className="px-6 py-4 flex items-center gap-4 animate-pulse">
                <div className="flex-1 space-y-2">
                  <div className="h-3.5 w-32 bg-gray-200 rounded" />
                  <div className="h-3 w-64 bg-gray-100 rounded" />
                </div>
                <div className="h-5 w-20 bg-gray-200 rounded-full" />
                <div className="h-5 w-16 bg-gray-200 rounded-full" />
                <div className="h-3 w-24 bg-gray-100 rounded" />
              </div>
            ))}
          </div>
        ) : reports.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-20 text-center">
            <ClipboardDocumentListIcon className="w-12 h-12 text-gray-200 mb-4" />
            <p className="text-gray-500 font-medium">No reports found</p>
            {hasActiveFilters && (
              <p className="text-sm text-gray-400 mt-1">
                Try clearing your filters
              </p>
            )}
          </div>
        ) : (
          <>
            <table className="min-w-full">
              <thead>
                <tr className="border-b border-gray-100 bg-gray-50">
                  <th className="px-6 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wide">
                    Report
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wide">
                    Type
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wide">
                    Status
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wide">
                    Submitted
                  </th>
                  <th className="px-4 py-3 text-right text-xs font-semibold text-gray-500 uppercase tracking-wide">
                    Action
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-50">
                {reports.map((report) => (
                  <tr
                    key={report.id}
                    className="hover:bg-gray-50 transition-colors group"
                  >
                    <td className="px-6 py-4 max-w-sm">
                      <p className="text-sm font-mono font-medium text-gray-700">
                        #{report.id.slice(0, 8)}
                      </p>
                      <p className="text-xs text-gray-400 mt-0.5 truncate max-w-xs">
                        {report.report_text.length > 72
                          ? report.report_text.slice(0, 72) + '…'
                          : report.report_text}
                      </p>
                    </td>
                    <td className="px-4 py-4 whitespace-nowrap">
                      <span className="text-sm text-gray-600 capitalize">
                        {report.reported_content_type?.replace('_', ' ') ?? '—'}
                      </span>
                    </td>
                    <td className="px-4 py-4 whitespace-nowrap">
                      <span
                        className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium ${
                          statusBadge[report.status] ?? 'bg-gray-100 text-gray-600'
                        }`}
                      >
                        <span
                          className={`w-1.5 h-1.5 rounded-full ${
                            statusDot[report.status] ?? 'bg-gray-400'
                          }`}
                        />
                        {report.status.replace('_', ' ')}
                      </span>
                    </td>
                    <td className="px-4 py-4 whitespace-nowrap text-sm text-gray-400">
                      {formatDistanceToNow(new Date(report.created_at), { addSuffix: true })}
                    </td>
                    <td className="px-4 py-4 whitespace-nowrap text-right">
                      <Link
                        to={`/reports/${report.id}`}
                        className="text-sm font-medium text-primary-600 hover:text-primary-800 opacity-0 group-hover:opacity-100 transition-opacity"
                      >
                        View →
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>

            {/* Pagination */}
            {totalPages > 1 && (
              <div className="px-6 py-3 border-t border-gray-100 flex items-center justify-between bg-gray-50">
                <p className="text-sm text-gray-500">
                  Page {page} of {totalPages}
                </p>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    disabled={page === 1}
                    className="px-3 py-1.5 border border-gray-200 text-sm font-medium rounded-lg text-gray-600 bg-white hover:bg-gray-50 disabled:opacity-40 disabled:cursor-not-allowed transition"
                  >
                    Prev
                  </button>
                  <button
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    disabled={page === totalPages}
                    className="px-3 py-1.5 border border-gray-200 text-sm font-medium rounded-lg text-gray-600 bg-white hover:bg-gray-50 disabled:opacity-40 disabled:cursor-not-allowed transition"
                  >
                    Next
                  </button>
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  )
}
