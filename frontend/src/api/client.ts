import axios from 'axios'

const API_BASE_URL = import.meta.env.VITE_API_URL
  ? `${import.meta.env.VITE_API_URL}/api/v1`
  : '/api/v1'

export const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
})

// Types
export interface Report {
  id: string
  reporter_user_id: string
  reported_user_id: string
  reported_content_id?: string
  reported_content_type?: string
  report_text: string
  reported_content_text?: string
  status: string
  created_at: string
  updated_at: string
}

export interface TriageResult {
  id: string
  report_id: string
  primary_category: string
  secondary_category?: string
  category_confidence: number
  category_reasoning: string
  severity: string
  severity_confidence: number
  severity_reasoning: string
  priority_score: number
  recommended_action: string
  action_confidence: number
  action_justification: string
  policy_citations: Array<{
    chunk_id: string
    text: string
    similarity_score: number
    policy_name: string
  }>
  grounding_score?: number
  model_used: string
  total_tokens_used: number
  total_latency_ms: number
  requires_human_review: boolean
  human_review_reason?: string
  created_at: string
}

export interface DashboardStats {
  total_reports: number
  reports_today: number
  avg_triage_time_ms: number
  category_distribution: Record<string, number>
  severity_distribution: Record<string, number>
  action_distribution: Record<string, number>
  auto_actionable_rate: number
  escalation_rate: number
  avg_confidence: number
  reports_by_hour: Array<{ hour: string; count: number }>
  top_reported_users: Array<{ user_id: string; report_count: number }>
  model_usage: Record<string, number>
}

export interface PolicyDocument {
  id: string
  name: string
  category?: string
  version: string
  is_active: boolean
  created_at: string
}

// API functions
export const getDashboardStats = async (): Promise<DashboardStats> => {
  const response = await api.get('/dashboard/stats')
  return response.data
}

export const getReports = async (params?: {
  status?: string
  page?: number
  per_page?: number
}): Promise<{ items: Report[]; total: number; pages: number }> => {
  const response = await api.get('/reports', { params })
  return response.data
}

export const getReport = async (id: string): Promise<Report> => {
  const response = await api.get(`/reports/${id}`)
  return response.data
}

export const getTriageResult = async (reportId: string): Promise<TriageResult> => {
  const response = await api.get(`/triage/${reportId}`)
  return response.data
}

export const triggerTriage = async (reportId: string): Promise<TriageResult> => {
  const response = await api.post(`/triage/${reportId}`)
  return response.data
}

export const getPolicies = async (): Promise<{ items: PolicyDocument[] }> => {
  const response = await api.get('/policies')
  return response.data
}
