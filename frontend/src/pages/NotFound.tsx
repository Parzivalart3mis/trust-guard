import { Link } from 'react-router-dom'
import { motion } from 'framer-motion'
import { ArrowLeftIcon, ShieldCheckIcon } from '@heroicons/react/24/outline'

export default function NotFound() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-slate-950 px-6 text-center text-slate-200">
      <motion.div
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5 }}
        className="max-w-md"
      >
        <span className="mx-auto mb-6 flex h-12 w-12 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600">
          <ShieldCheckIcon className="h-6 w-6 text-white" />
        </span>
        <p className="text-5xl font-bold tracking-tight">404</p>
        <h1 className="mt-3 text-lg font-semibold">This page does not exist</h1>
        <p className="mt-2 text-sm text-slate-400">
          The link may be out of date, or the report you are looking for was removed.
        </p>
        <div className="mt-7 flex flex-col justify-center gap-3 sm:flex-row">
          <Link
            to="/"
            className="inline-flex items-center justify-center gap-2 rounded-lg bg-white px-5 py-2.5 text-sm font-semibold text-slate-900 transition-transform hover:-translate-y-0.5"
          >
            <ArrowLeftIcon className="h-4 w-4" />
            Back home
          </Link>
          <Link
            to="/app"
            className="inline-flex items-center justify-center rounded-lg border border-white/15 bg-white/5 px-5 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-white/10"
          >
            Open the dashboard
          </Link>
        </div>
      </motion.div>
    </div>
  )
}
