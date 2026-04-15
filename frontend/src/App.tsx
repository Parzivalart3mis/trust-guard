import { Routes, Route } from 'react-router-dom'
import Layout from './components/Layout'
import Dashboard from './pages/Dashboard'
import Reports from './pages/Reports'
import ReportDetail from './pages/ReportDetail'
import Policies from './pages/Policies'
import Metrics from './pages/Metrics'

function App() {
  return (
    <Layout>
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/reports" element={<Reports />} />
        <Route path="/reports/:id" element={<ReportDetail />} />
        <Route path="/policies" element={<Policies />} />
        <Route path="/metrics" element={<Metrics />} />
      </Routes>
    </Layout>
  )
}

export default App
