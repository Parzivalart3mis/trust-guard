import axios from 'axios'

// Same-origin in production (Vercel rewrites /api/* to the Python function).
// VITE_API_BASE_URL lets a local dev server point at a remote backend.
const API_BASE_URL = `${import.meta.env.VITE_API_BASE_URL ?? ''}/api/v1`

export const api = axios.create({
  baseURL: API_BASE_URL,
  headers: { 'Content-Type': 'application/json' },
  timeout: 90_000, // triage runs three model calls
})

/** Turn an axios failure into a message worth showing a human. */
export function apiErrorMessage(error: unknown, fallback = 'Something went wrong'): string {
  if (axios.isAxiosError(error)) {
    if (error.code === 'ECONNABORTED') return 'The request timed out. Please try again.'
    const data = error.response?.data as
      | { detail?: string | { msg?: string }[]; message?: string }
      | undefined
    if (typeof data?.detail === 'string') return data.detail
    if (Array.isArray(data?.detail) && data.detail[0]?.msg) return data.detail[0].msg!
    if (data?.message) return data.message
    if (!error.response) return 'Cannot reach the API. Is the backend running?'
    return `Request failed (${error.response.status})`
  }
  return error instanceof Error ? error.message : fallback
}

// ---------------------------------------------------------------------------
// Types (mirror the FastAPI response models)
// ---------------------------------------------------------------------------
export type AbuseCategory =
  | 'fraud_scam'
  | 'harassment_bullying'
  | 'hate_speech'
  | 'spam_inauthentic'
  | 'violence_threats'
  | 'csam_child_safety'
  | 'ip_violation'
  | 'other'

export type SeverityLevel =
  | 'P0_critical'
  | 'P1_high'
  | 'P2_medium'
  | 'P3_low'
  | 'P4_informational'

export type ReportStatus =
  | 'submitted'
  | 'triaging'
  | 'triaged'
  | 'human_review'
  | 'action_taken'
  | 'dismissed'
  | 'appealed'

export type ContentType =
  | 'message'
  | 'post'
  | 'listing'
  | 'profile'
  | 'comment'
  | 'review'
  | 'other'

export interface Report {
  id: string
  reporter_user_id: string
  reported_user_id: string
  reported_content_id?: string | null
  reported_content_type?: ContentType | null
  report_text: string
  reported_content_text?: string | null
  report_source: string
  metadata: Record<string, unknown>
  status: ReportStatus
  created_at: string
  updated_at: string
  reviewer_notes?: string | null
  primary_category?: AbuseCategory | null
  severity?: SeverityLevel | null
  priority_score?: number | null
  requires_human_review: boolean
  has_triage_result: boolean
}

export interface PolicyCitation {
  chunk_id: string
  text: string
  similarity_score: number
  policy_name: string
}

export interface TriageResult {
  id: string
  report_id: string
  primary_category: AbuseCategory
  secondary_category?: AbuseCategory | null
  category_confidence: number
  category_reasoning: string
  severity: SeverityLevel
  severity_confidence: number
  severity_reasoning: string
  priority_score: number
  recommended_action: string
  action_confidence: number
  action_justification: string
  policy_citations: PolicyCitation[]
  grounding_score?: number | null
  requires_human_review: boolean
  human_review_reason?: string | null
  is_auto_actionable: boolean
  model_used: string
  total_tokens_used: number
  total_latency_ms: number
  pipeline_version: string
  guardrails_triggered: Array<Record<string, unknown>>
  created_at: string
}

export interface AuditEvent {
  id: string
  report_id?: string | null
  event_type: string
  actor: string
  details: Record<string, unknown>
  created_at: string
}

export interface TriageDetail extends TriageResult {
  report: Report
  audit_timeline: AuditEvent[]
}

export interface DashboardStats {
  total_reports: number
  reports_today: number
  pending_review: number
  avg_triage_time_ms: number
  category_distribution: Record<string, number>
  severity_distribution: Record<string, number>
  action_distribution: Record<string, number>
  status_distribution: Record<string, number>
  auto_actionable_rate: number
  escalation_rate: number
  avg_confidence: number
  avg_grounding_score: number
  reports_by_hour: Array<{ hour: string; count: number }>
  top_reported_users: Array<{ user_id: string; report_count: number }>
  model_usage: Record<string, number>
  total_tokens_used: number
}

export interface TrendData {
  metric: string
  period: string
  granularity: string
  data: Array<{ bucket: string; value: number; count: number }>
}

export interface SystemInfo {
  pipeline_version: string
  primary_model: string
  fallback_model: string
  embedding_model: string
  llm_provider: string
  llm_configured: boolean
  guardrails: Record<string, unknown>
}

export interface PolicyDocument {
  id: string
  name: string
  category?: AbuseCategory | null
  version: string
  is_active: boolean
  created_at: string
  updated_at: string
  chunk_count: number
}

export interface Paginated<T> {
  items: T[]
  total: number
  page: number
  per_page: number
  pages: number
}

export interface ReportListParams {
  status?: string
  category?: string
  severity?: string
  requires_review?: boolean
  search?: string
  sort_by?: 'created_at' | 'updated_at' | 'priority'
  sort_order?: 'asc' | 'desc'
  page?: number
  per_page?: number
}

export interface CreateReportPayload {
  reporter_user_id: string
  reported_user_id: string
  report_text: string
  reported_content_text?: string
  reported_content_id?: string
  reported_content_type?: ContentType
  metadata?: Record<string, unknown>
}

// ---------------------------------------------------------------------------
// Endpoints
// ---------------------------------------------------------------------------
export const getDashboardStats = async (): Promise<DashboardStats> =>
  (await api.get('/dashboard/stats')).data

export const getTrends = async (
  metric = 'volume',
  period = '7d',
  granularity: 'hourly' | 'daily' = 'daily',
): Promise<TrendData> =>
  (await api.get('/dashboard/stats/trends', { params: { metric, period, granularity } })).data

export const getSystemInfo = async (): Promise<SystemInfo> =>
  (await api.get('/dashboard/system')).data

export const getReports = async (params?: ReportListParams): Promise<Paginated<Report>> => {
  // Strip empty values so the API never receives `status=`.
  const clean = Object.fromEntries(
    Object.entries(params ?? {}).filter(([, v]) => v !== undefined && v !== '' && v !== null),
  )
  return (await api.get('/reports', { params: clean })).data
}

export const getReport = async (id: string): Promise<Report> =>
  (await api.get(`/reports/${id}`)).data

export const createReport = async (payload: CreateReportPayload): Promise<Report> =>
  (await api.post('/reports', payload)).data

export const updateReport = async (
  id: string,
  reviewerId: string,
  body: { status?: ReportStatus; reviewer_notes?: string },
): Promise<Report> =>
  (await api.patch(`/reports/${id}`, body, { params: { reviewer_id: reviewerId } })).data

export const getReportAudit = async (
  id: string,
): Promise<{ report_id: string; events: AuditEvent[]; total_events: number }> =>
  (await api.get(`/reports/${id}/audit`)).data

export const getTriageResult = async (reportId: string): Promise<TriageResult> =>
  (await api.get(`/triage/${reportId}`)).data

export const getTriageDetail = async (reportId: string): Promise<TriageDetail> =>
  (await api.get(`/triage/${reportId}/detail`)).data

export const triggerTriage = async (
  reportId: string,
  forceReprocess = false,
): Promise<TriageResult> =>
  (await api.post(`/triage/${reportId}`, { force_reprocess: forceReprocess })).data

export const getPolicies = async (): Promise<{ items: PolicyDocument[]; total: number }> =>
  (await api.get('/policies')).data

export const reindexPolicy = async (id: string): Promise<PolicyDocument> =>
  (await api.post(`/policies/${id}/reindex`)).data
