import { Suspense, lazy } from 'react'
import { Navigate, Route, Routes, useParams } from 'react-router-dom'

import Landing from './pages/Landing'

// The landing page is the entry point for most visitors, so the reviewer
// console — and its chart library — is split out and loaded on demand.
const Layout = lazy(() => import('./components/Layout'))
const Dashboard = lazy(() => import('./pages/Dashboard'))
const Metrics = lazy(() => import('./pages/Metrics'))
const NotFound = lazy(() => import('./pages/NotFound'))
const Policies = lazy(() => import('./pages/Policies'))
const ReportDetail = lazy(() => import('./pages/ReportDetail'))
const Reports = lazy(() => import('./pages/Reports'))
const SubmitReport = lazy(() => import('./pages/SubmitReport'))

/**
 * `/` is the public landing page; the reviewer console lives under `/app`.
 * Keeping them separate means the marketing page carries none of the
 * dashboard's chrome, and vice versa.
 */
export default function App() {
  return (
    <Suspense fallback={<RouteFallback />}>
      <Routes>
        <Route path="/" element={<Landing />} />

        <Route path="/app" element={<Layout />}>
          <Route index element={<Dashboard />} />
          <Route path="submit" element={<SubmitReport />} />
          <Route path="reports" element={<Reports />} />
          <Route path="reports/:id" element={<ReportDetail />} />
          <Route path="policies" element={<Policies />} />
          <Route path="metrics" element={<Metrics />} />
        </Route>

        {/* Paths from before the landing page existed. */}
        <Route path="/reports" element={<Navigate to="/app/reports" replace />} />
        <Route path="/reports/:id" element={<LegacyReportRedirect />} />
        <Route path="/policies" element={<Navigate to="/app/policies" replace />} />
        <Route path="/metrics" element={<Navigate to="/app/metrics" replace />} />

        <Route path="*" element={<NotFound />} />
      </Routes>
    </Suspense>
  )
}

function LegacyReportRedirect() {
  const { id } = useParams<{ id: string }>()
  return <Navigate to={`/app/reports/${id}`} replace />
}

function RouteFallback() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-gray-50">
      <span className="h-6 w-6 animate-spin rounded-full border-2 border-gray-200 border-t-primary-600" />
    </div>
  )
}
