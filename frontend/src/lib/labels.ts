/**
 * Shared display vocabulary.
 *
 * Every page previously carried its own copy of these maps, so a colour or
 * label change had to be made in four places and they had already drifted.
 */

export interface SeverityMeta {
  label: string
  badge: string
  chart: string
  bar: string
}

export const SEVERITY_META: Record<string, SeverityMeta> = {
  P0_critical: {
    label: 'P0 Critical',
    badge: 'bg-red-100 text-red-700 ring-1 ring-red-200',
    chart: '#dc2626',
    bar: 'bg-red-500',
  },
  P1_high: {
    label: 'P1 High',
    badge: 'bg-orange-100 text-orange-700 ring-1 ring-orange-200',
    chart: '#ea580c',
    bar: 'bg-orange-500',
  },
  P2_medium: {
    label: 'P2 Medium',
    badge: 'bg-yellow-100 text-yellow-700 ring-1 ring-yellow-200',
    chart: '#ca8a04',
    bar: 'bg-yellow-500',
  },
  P3_low: {
    label: 'P3 Low',
    badge: 'bg-green-100 text-green-700 ring-1 ring-green-200',
    chart: '#16a34a',
    bar: 'bg-green-500',
  },
  P4_informational: {
    label: 'P4 Info',
    badge: 'bg-cyan-100 text-cyan-700 ring-1 ring-cyan-200',
    chart: '#0891b2',
    bar: 'bg-cyan-500',
  },
}

export const CATEGORY_LABELS: Record<string, string> = {
  fraud_scam: 'Fraud & scam',
  harassment_bullying: 'Harassment',
  hate_speech: 'Hate speech',
  spam_inauthentic: 'Spam',
  violence_threats: 'Violence',
  csam_child_safety: 'Child safety',
  ip_violation: 'IP violation',
  other: 'Other',
}

export const CATEGORY_COLORS: Record<string, { badge: string; chart: string }> = {
  csam_child_safety: { badge: 'bg-red-100 text-red-800', chart: '#7c2d12' },
  violence_threats: { badge: 'bg-red-100 text-red-800', chart: '#991b1b' },
  hate_speech: { badge: 'bg-orange-100 text-orange-800', chart: '#9a3412' },
  harassment_bullying: { badge: 'bg-amber-100 text-amber-800', chart: '#c2410c' },
  fraud_scam: { badge: 'bg-yellow-100 text-yellow-800', chart: '#b45309' },
  spam_inauthentic: { badge: 'bg-lime-100 text-lime-800', chart: '#65a30d' },
  ip_violation: { badge: 'bg-teal-100 text-teal-800', chart: '#0d9488' },
  other: { badge: 'bg-gray-100 text-gray-700', chart: '#4b5563' },
}

export const STATUS_META: Record<string, { badge: string; dot: string }> = {
  submitted: { badge: 'bg-gray-100 text-gray-600 ring-1 ring-gray-200', dot: 'bg-gray-400' },
  triaging: {
    badge: 'bg-blue-100 text-blue-700 ring-1 ring-blue-200',
    dot: 'bg-blue-500 animate-pulse',
  },
  triaged: {
    badge: 'bg-emerald-100 text-emerald-700 ring-1 ring-emerald-200',
    dot: 'bg-emerald-500',
  },
  human_review: {
    badge: 'bg-amber-100 text-amber-700 ring-1 ring-amber-200',
    dot: 'bg-amber-500',
  },
  action_taken: {
    badge: 'bg-purple-100 text-purple-700 ring-1 ring-purple-200',
    dot: 'bg-purple-500',
  },
  dismissed: { badge: 'bg-gray-100 text-gray-500 ring-1 ring-gray-200', dot: 'bg-gray-300' },
  appealed: {
    badge: 'bg-indigo-100 text-indigo-700 ring-1 ring-indigo-200',
    dot: 'bg-indigo-500',
  },
}

/** Actions that end a user's access, shown with more visual weight. */
export const HIGH_IMPACT_ACTIONS = new Set([
  'permanent_ban',
  'escalate_law_enforcement',
  'temp_suspend_30d',
])

export const ACTION_LABELS: Record<string, string> = {
  no_action: 'No action',
  warn_user: 'Warn user',
  restrict_feature: 'Restrict feature',
  temp_suspend_24h: 'Suspend 24h',
  temp_suspend_7d: 'Suspend 7 days',
  temp_suspend_30d: 'Suspend 30 days',
  permanent_ban: 'Permanent ban',
  content_removal: 'Remove content',
  escalate_law_enforcement: 'Escalate to law enforcement',
  escalate_human_review: 'Escalate to human review',
}

/** snake_case → "Snake case". Fallback for anything not in a map above. */
export function formatLabel(value: string): string {
  const spaced = value.replace(/_/g, ' ')
  return spaced.charAt(0).toUpperCase() + spaced.slice(1)
}

/** 0.87 → "87%" */
export function formatPercent(value: number, decimals = 0): string {
  return `${(value * 100).toFixed(decimals)}%`
}

/** 3400 → "3.4s"; 820 → "820ms" */
export function formatDuration(ms: number): string {
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)}s` : `${Math.round(ms)}ms`
}
