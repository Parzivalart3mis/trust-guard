import { useCallback, useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import toast from 'react-hot-toast'
import {
  ArrowPathIcon,
  CheckCircleIcon,
  DocumentTextIcon,
  ExclamationTriangleIcon,
  Square3Stack3DIcon,
  XCircleIcon,
} from '@heroicons/react/24/outline'

import {
  apiErrorMessage,
  getPolicies,
  reindexPolicy,
  type PolicyDocument,
} from '../api/client'
import { CATEGORY_COLORS, CATEGORY_LABELS, formatLabel } from '../lib/labels'

export default function Policies() {
  const [policies, setPolicies] = useState<PolicyDocument[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [reindexing, setReindexing] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await getPolicies()
      setPolicies(data.items)
    } catch (err) {
      setError(apiErrorMessage(err, 'Could not load policies'))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const handleReindex = async (policy: PolicyDocument) => {
    setReindexing(policy.id)
    const toastId = toast.loading(`Re-embedding ${policy.name}…`)
    try {
      const updated = await reindexPolicy(policy.id)
      setPolicies((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      )
      toast.success(`${policy.name} reindexed (${updated.chunk_count} chunks)`, {
        id: toastId,
      })
    } catch (err) {
      toast.error(apiErrorMessage(err, 'Reindex failed'), { id: toastId })
    } finally {
      setReindexing(null)
    }
  }

  const totalChunks = policies.reduce((sum, policy) => sum + policy.chunk_count, 0)

  if (loading) {
    return (
      <div className="animate-pulse space-y-6">
        <div className="h-8 w-48 rounded bg-gray-200" />
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="h-44 rounded-xl bg-gray-200" />
          ))}
        </div>
      </div>
    )
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
      className="space-y-6"
    >
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Policy documents</h1>
          <p className="mt-1 text-sm text-gray-500">
            {policies.length > 0
              ? `${policies.length} policies · ${totalChunks} indexed chunks used to ground enforcement recommendations`
              : 'Community guidelines that ground every recommendation'}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => void load()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm font-medium text-gray-600 transition-colors hover:bg-gray-50"
          >
            <ArrowPathIcon className="h-4 w-4" />
            Refresh
          </button>
          {policies.length > 0 && (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1.5 text-sm font-medium text-emerald-700 ring-1 ring-emerald-200">
              <CheckCircleIcon className="h-4 w-4" />
              {policies.filter((p) => p.is_active).length} active
            </span>
          )}
        </div>
      </div>

      {error ? (
        <div className="flex flex-col items-center justify-center rounded-xl border border-gray-200 bg-white py-20 text-center shadow-sm">
          <ExclamationTriangleIcon className="mb-4 h-12 w-12 text-gray-200" />
          <p className="font-medium text-gray-600">Could not load policies</p>
          <p className="mt-1 text-sm text-gray-400">{error}</p>
        </div>
      ) : policies.length === 0 ? (
        <div className="flex flex-col items-center justify-center rounded-xl border border-gray-200 bg-white py-24 text-center shadow-sm">
          <DocumentTextIcon className="mb-4 h-12 w-12 text-gray-200" />
          <p className="font-medium text-gray-600">No policies loaded yet</p>
          <p className="mt-1 text-sm text-gray-400">
            Run{' '}
            <code className="rounded bg-gray-100 px-1.5 py-0.5 font-mono text-xs">
              make seed-policies
            </code>{' '}
            to chunk, embed and index the community guidelines.
          </p>
          <p className="mt-3 max-w-sm text-xs text-gray-400">
            Without indexed policies the action agent has nothing to cite, and every
            recommendation is flagged as ungrounded.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {policies.map((policy, index) => {
            const colors =
              CATEGORY_COLORS[policy.category ?? 'other'] ?? CATEGORY_COLORS.other
            return (
              <motion.article
                key={policy.id}
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.35, delay: index * 0.04 }}
                className="flex flex-col gap-3 rounded-xl border border-gray-200 bg-white p-5 shadow-sm transition-all duration-150 hover:border-gray-300 hover:shadow-md"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex min-w-0 items-center gap-2">
                    <span className={`shrink-0 rounded-lg p-2 ${colors.badge}`}>
                      <DocumentTextIcon className="h-4 w-4" />
                    </span>
                    <h3 className="text-sm font-semibold leading-snug text-gray-900">
                      {policy.name}
                    </h3>
                  </div>
                  <span
                    className={`inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ${
                      policy.is_active
                        ? 'bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200'
                        : 'bg-gray-100 text-gray-500'
                    }`}
                  >
                    {policy.is_active ? (
                      <CheckCircleIcon className="h-3 w-3" />
                    ) : (
                      <XCircleIcon className="h-3 w-3" />
                    )}
                    {policy.is_active ? 'Active' : 'Inactive'}
                  </span>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {policy.category ? (
                    <span
                      className={`inline-flex w-fit rounded-full px-2 py-0.5 text-xs font-medium ${colors.badge}`}
                    >
                      {CATEGORY_LABELS[policy.category] ?? formatLabel(policy.category)}
                    </span>
                  ) : (
                    <span className="inline-flex w-fit rounded-full bg-gray-100 px-2 py-0.5 text-xs font-medium text-gray-600">
                      All categories
                    </span>
                  )}
                  <span
                    className={`inline-flex items-center gap-1 text-xs ${
                      policy.chunk_count === 0 ? 'text-amber-600' : 'text-gray-400'
                    }`}
                  >
                    <Square3Stack3DIcon className="h-3.5 w-3.5" />
                    {policy.chunk_count} chunk{policy.chunk_count === 1 ? '' : 's'}
                  </span>
                </div>

                {policy.chunk_count === 0 && (
                  <p className="rounded-lg bg-amber-50 px-2.5 py-1.5 text-xs text-amber-700">
                    Not indexed — this policy cannot be retrieved.
                  </p>
                )}

                <div className="mt-auto flex items-center justify-between border-t border-gray-50 pt-3 text-xs text-gray-400">
                  <span>
                    v{policy.version} · {new Date(policy.created_at).toLocaleDateString()}
                  </span>
                  <button
                    type="button"
                    onClick={() => void handleReindex(policy)}
                    disabled={reindexing === policy.id}
                    className="inline-flex items-center gap-1 font-medium text-primary-600 transition-colors hover:text-primary-800 disabled:opacity-50"
                  >
                    <ArrowPathIcon
                      className={`h-3.5 w-3.5 ${
                        reindexing === policy.id ? 'animate-spin' : ''
                      }`}
                    />
                    {reindexing === policy.id ? 'Reindexing…' : 'Reindex'}
                  </button>
                </div>
              </motion.article>
            )
          })}
        </div>
      )}
    </motion.div>
  )
}
