import { useEffect, useState } from 'react'
import { getPolicies, PolicyDocument } from '../api/client'
import { DocumentTextIcon, CheckCircleIcon, XCircleIcon } from '@heroicons/react/24/outline'

const categoryColors: Record<string, { bg: string; text: string }> = {
  csam_child_safety: { bg: 'bg-red-100', text: 'text-red-700' },
  violence_threats: { bg: 'bg-orange-100', text: 'text-orange-700' },
  hate_speech: { bg: 'bg-yellow-100', text: 'text-yellow-700' },
  harassment_bullying: { bg: 'bg-amber-100', text: 'text-amber-700' },
  fraud_scam: { bg: 'bg-purple-100', text: 'text-purple-700' },
  spam_inauthentic: { bg: 'bg-green-100', text: 'text-green-700' },
  ip_violation: { bg: 'bg-blue-100', text: 'text-blue-700' },
  other: { bg: 'bg-gray-100', text: 'text-gray-600' },
}

export default function Policies() {
  const [policies, setPolicies] = useState<PolicyDocument[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    getPolicies()
      .then((d) => setPolicies(d.items))
      .catch((e) => console.error('Failed to fetch policies:', e))
      .finally(() => setLoading(false))
  }, [])

  if (loading) {
    return (
      <div className="space-y-6">
        <div className="h-8 w-48 bg-gray-200 rounded animate-pulse" />
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {[...Array(6)].map((_, i) => (
            <div key={i} className="h-40 bg-gray-200 rounded-xl animate-pulse" />
          ))}
        </div>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Policy Documents</h1>
          <p className="text-sm text-gray-500 mt-1">
            {policies.length > 0
              ? `${policies.length} policies loaded — used for RAG-grounded enforcement recommendations`
              : 'Community guidelines and enforcement policies'}
          </p>
        </div>
        {policies.length > 0 && (
          <div className="flex items-center gap-1.5 text-sm text-emerald-700 bg-emerald-50 px-3 py-1.5 rounded-full font-medium ring-1 ring-emerald-200">
            <CheckCircleIcon className="w-4 h-4" />
            {policies.filter((p) => p.is_active).length} active
          </div>
        )}
      </div>

      {/* Grid */}
      {policies.length === 0 ? (
        <div className="flex flex-col items-center justify-center py-24 bg-white rounded-xl border border-gray-100 shadow-sm text-center">
          <DocumentTextIcon className="w-12 h-12 text-gray-200 mb-4" />
          <p className="text-gray-500 font-medium">No policies loaded yet</p>
          <p className="text-sm text-gray-400 mt-1">
            Run <code className="font-mono text-xs bg-gray-100 px-1.5 py-0.5 rounded">make seed</code> to load policy documents
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {policies.map((policy) => {
            const catColor = categoryColors[policy.category ?? 'other'] ?? categoryColors.other
            return (
              <div
                key={policy.id}
                className="bg-white rounded-xl border border-gray-100 shadow-sm p-5 hover:shadow-md hover:border-gray-200 transition-all duration-150 flex flex-col gap-3"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <div className={`p-2 rounded-lg ${catColor.bg}`}>
                      <DocumentTextIcon className={`w-4 h-4 ${catColor.text}`} />
                    </div>
                    <h3 className="text-sm font-semibold text-gray-900 leading-snug">
                      {policy.name}
                    </h3>
                  </div>
                  <span
                    className={`shrink-0 inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded-full ${
                      policy.is_active
                        ? 'bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200'
                        : 'bg-gray-100 text-gray-500'
                    }`}
                  >
                    {policy.is_active ? (
                      <CheckCircleIcon className="w-3 h-3" />
                    ) : (
                      <XCircleIcon className="w-3 h-3" />
                    )}
                    {policy.is_active ? 'Active' : 'Inactive'}
                  </span>
                </div>

                {policy.category && (
                  <span
                    className={`inline-flex w-fit text-xs font-medium px-2 py-0.5 rounded-full ${catColor.bg} ${catColor.text}`}
                  >
                    {policy.category.replace(/_/g, ' ')}
                  </span>
                )}

                <div className="mt-auto pt-3 border-t border-gray-50 flex items-center justify-between text-xs text-gray-400">
                  <span>v{policy.version}</span>
                  <span>{new Date(policy.created_at).toLocaleDateString()}</span>
                </div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
