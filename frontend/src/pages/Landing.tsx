import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { motion, useReducedMotion, useScroll, useSpring } from 'framer-motion'
import {
  ArrowRightIcon,
  Bars3Icon,
  BoltIcon,
  ChartBarSquareIcon,
  ChevronDownIcon,
  DocumentMagnifyingGlassIcon,
  EyeSlashIcon,
  ScaleIcon,
  ShieldCheckIcon,
  SparklesIcon,
  XMarkIcon,
} from '@heroicons/react/24/outline'

import Backdrop from '../components/landing/Backdrop'
import Counter from '../components/landing/Counter'
import PipelineDiagram from '../components/landing/PipelineDiagram'
import { fadeUp, inView, stagger } from '../components/landing/motion'

const NAV = [
  { label: 'How it works', href: '#pipeline' },
  { label: 'Capabilities', href: '#capabilities' },
  { label: 'Guardrails', href: '#guardrails' },
  { label: 'Stack', href: '#stack' },
]

const CATEGORIES = [
  { name: 'Fraud & scams', tone: 'from-amber-400/80 to-orange-400/80' },
  { name: 'Harassment', tone: 'from-orange-400/80 to-red-400/80' },
  { name: 'Hate speech', tone: 'from-red-400/80 to-rose-400/80' },
  { name: 'Violence & threats', tone: 'from-rose-400/80 to-pink-400/80' },
  { name: 'Child safety', tone: 'from-fuchsia-400/80 to-purple-400/80' },
  { name: 'Spam & inauthenticity', tone: 'from-lime-400/80 to-emerald-400/80' },
  { name: 'IP violations', tone: 'from-teal-400/80 to-cyan-400/80' },
  { name: 'Everything else', tone: 'from-slate-400/80 to-slate-500/80' },
]

const CAPABILITIES = [
  {
    icon: SparklesIcon,
    title: 'Multi-agent classification',
    body: 'Three focused agents — category, severity, action — instead of one overloaded prompt. Each is testable, swappable and independently observable.',
  },
  {
    icon: DocumentMagnifyingGlassIcon,
    title: 'Grounded in real policy',
    body: 'Every recommendation cites the community-guideline passage it came from, retrieved by vector search. No invented justifications.',
  },
  {
    icon: ScaleIcon,
    title: 'Calibrated confidence',
    body: 'Raw model confidence is systematically over-stated. Scores are recalibrated, then low-confidence cases route to a human instead of auto-acting.',
  },
  {
    icon: EyeSlashIcon,
    title: 'PII never reaches the model',
    body: 'Emails, phone numbers, card and crypto addresses are redacted before inference and kept out of the audit log.',
  },
  {
    icon: BoltIcon,
    title: 'Built for throughput',
    body: 'Severity scoring and policy retrieval run concurrently, results are batched, and transient provider failures retry with backoff.',
  },
  {
    icon: ChartBarSquareIcon,
    title: 'Answerable decisions',
    body: 'An append-only audit trail records every guardrail, agent output and status change — the record you need for an appeal.',
  },
]

const GUARDRAILS = [
  {
    stage: 'Input',
    title: 'Prompt-injection detection',
    body: 'Pattern matching over leetspeak-normalised text, with reported-speech suppression so a victim quoting their harasser is not silenced.',
  },
  {
    stage: 'Input',
    title: 'PII redaction',
    body: 'Reversible placeholder substitution for emails, phones, SSNs, cards, IPs and wallet addresses.',
  },
  {
    stage: 'Output',
    title: 'Schema validation',
    body: 'Model output is parsed against a strict schema, with one automatic repair attempt before the pipeline gives up.',
  },
  {
    stage: 'Output',
    title: 'Hard escalation rules',
    body: 'Child-safety reports, credible violence and low-confidence classifications always reach a human — the model cannot override this.',
  },
]

const STACK = [
  { name: 'Google Gemini', role: 'Classification, severity & action reasoning' },
  { name: 'gemini-embedding-001', role: 'Policy embeddings at 1024 dimensions' },
  { name: 'FastAPI', role: 'Async API with generated OpenAPI docs' },
  { name: 'PostgreSQL + pgvector', role: 'Relational store and vector index in one' },
  { name: 'React + Tailwind', role: 'Reviewer dashboard' },
  { name: 'Prometheus', role: 'Latency, token and guardrail metrics' },
]

export default function Landing() {
  const { scrollYProgress } = useScroll()
  const progress = useSpring(scrollYProgress, { stiffness: 120, damping: 30, restDelta: 0.001 })
  const reduceMotion = useReducedMotion()

  const [menuOpen, setMenuOpen] = useState(false)
  const [scrolled, setScrolled] = useState(false)

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 12)
    onScroll()
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])

  return (
    <div className="relative min-h-screen overflow-x-hidden bg-slate-950 text-slate-100 antialiased">
      <Backdrop />

      {/* Scroll progress */}
      <motion.div
        aria-hidden
        style={{ scaleX: progress }}
        className="fixed inset-x-0 top-0 z-50 h-0.5 origin-left bg-gradient-to-r from-indigo-400 via-violet-400 to-fuchsia-400"
      />

      {/* ---------------------------------------------------------------- */}
      {/* Nav                                                               */}
      {/* ---------------------------------------------------------------- */}
      <header
        className={`fixed inset-x-0 top-0 z-40 transition-colors duration-300 ${
          scrolled ? 'border-b border-white/10 bg-slate-950/80 backdrop-blur-xl' : ''
        }`}
      >
        <nav className="mx-auto flex h-16 max-w-6xl items-center justify-between px-5 sm:px-8">
          <a href="#top" className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-indigo-500 to-violet-600 shadow-lg shadow-indigo-500/25">
              <ShieldCheckIcon className="h-5 w-5 text-white" />
            </span>
            <span className="text-[15px] font-semibold tracking-tight">TrustGuard</span>
          </a>

          <div className="hidden items-center gap-7 md:flex">
            {NAV.map((item) => (
              <a
                key={item.href}
                href={item.href}
                className="text-sm text-slate-400 transition-colors hover:text-white"
              >
                {item.label}
              </a>
            ))}
          </div>

          <div className="hidden items-center gap-3 md:flex">
            <Link
              to="/app"
              className="group inline-flex items-center gap-1.5 rounded-lg bg-white px-4 py-2 text-sm font-semibold text-slate-900 shadow-lg shadow-white/10 transition-transform hover:-translate-y-0.5"
            >
              Open dashboard
              <ArrowRightIcon className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
            </Link>
          </div>

          <button
            type="button"
            onClick={() => setMenuOpen((open) => !open)}
            aria-label={menuOpen ? 'Close menu' : 'Open menu'}
            aria-expanded={menuOpen}
            className="rounded-lg p-2 text-slate-300 transition-colors hover:bg-white/5 hover:text-white md:hidden"
          >
            {menuOpen ? <XMarkIcon className="h-5 w-5" /> : <Bars3Icon className="h-5 w-5" />}
          </button>
        </nav>

        {menuOpen && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: 'auto' }}
            className="overflow-hidden border-t border-white/10 bg-slate-950/95 backdrop-blur-xl md:hidden"
          >
            <div className="space-y-1 px-5 py-4">
              {NAV.map((item) => (
                <a
                  key={item.href}
                  href={item.href}
                  onClick={() => setMenuOpen(false)}
                  className="block rounded-lg px-3 py-2.5 text-sm text-slate-300 hover:bg-white/5 hover:text-white"
                >
                  {item.label}
                </a>
              ))}
              <Link
                to="/app"
                className="mt-2 block rounded-lg bg-white px-3 py-2.5 text-center text-sm font-semibold text-slate-900"
              >
                Open dashboard
              </Link>
            </div>
          </motion.div>
        )}
      </header>

      {/* ---------------------------------------------------------------- */}
      {/* Hero                                                              */}
      {/* ---------------------------------------------------------------- */}
      <section id="top" className="relative px-5 pb-20 pt-32 sm:px-8 sm:pt-40">
        <motion.div
          initial="hidden"
          animate="show"
          variants={stagger(0.1)}
          className="mx-auto max-w-3xl text-center"
        >
          <motion.a
            href="#pipeline"
            variants={fadeUp}
            className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/5 px-3.5 py-1.5 text-xs font-medium text-slate-300 backdrop-blur transition-colors hover:border-white/25 hover:text-white"
          >
            <span className="relative flex h-1.5 w-1.5">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />
              <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-emerald-400" />
            </span>
            Multi-agent triage, powered by Google Gemini
          </motion.a>

          <motion.h1
            variants={fadeUp}
            className="mt-7 text-balance text-4xl font-bold leading-[1.08] tracking-tight sm:text-6xl"
          >
            Abuse reports triaged in{' '}
            <span className="bg-gradient-to-r from-indigo-300 via-violet-300 to-fuchsia-300 bg-clip-text text-transparent">
              seconds
            </span>
            , not days
          </motion.h1>

          <motion.p
            variants={fadeUp}
            className="mx-auto mt-6 max-w-2xl text-pretty text-base leading-relaxed text-slate-400 sm:text-lg"
          >
            TrustGuard classifies, prioritises and recommends enforcement for user reports —
            every recommendation grounded in your actual community guidelines, every
            uncertain call handed to a human.
          </motion.p>

          <motion.div
            variants={fadeUp}
            className="mt-9 flex flex-col items-center justify-center gap-3 sm:flex-row"
          >
            <Link
              to="/app"
              className="group inline-flex w-full items-center justify-center gap-2 rounded-xl bg-white px-6 py-3 text-sm font-semibold text-slate-900 shadow-xl shadow-indigo-500/10 transition-all hover:-translate-y-0.5 hover:shadow-2xl hover:shadow-indigo-500/20 sm:w-auto"
            >
              Open the dashboard
              <ArrowRightIcon className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
            </Link>
            <Link
              to="/app/submit"
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl border border-white/15 bg-white/5 px-6 py-3 text-sm font-semibold text-white backdrop-blur transition-colors hover:border-white/25 hover:bg-white/10 sm:w-auto"
            >
              Try a live triage
            </Link>
          </motion.div>

          <motion.p variants={fadeUp} className="mt-4 text-xs text-slate-500">
            Assists human moderators. It never issues an enforcement action on its own.
          </motion.p>
        </motion.div>

        {/* Stats */}
        <motion.dl
          initial="hidden"
          whileInView="show"
          viewport={inView}
          variants={stagger(0.1)}
          className="mx-auto mt-16 grid max-w-4xl grid-cols-2 gap-4 sm:gap-6 lg:grid-cols-4"
        >
          {[
            { value: <Counter to={8} />, label: 'Abuse categories' },
            { value: <Counter to={5} suffix=" levels" />, label: 'Severity scale P0–P4' },
            { value: <Counter to={100} suffix="%" />, label: 'Decisions audited' },
            { value: <Counter to={89} suffix="%" />, label: 'Backend test coverage' },
          ].map((stat, i) => (
            <motion.div
              key={i}
              variants={fadeUp}
              className="rounded-xl border border-white/10 bg-white/[0.03] p-5 text-center backdrop-blur"
            >
              <dt className="bg-gradient-to-br from-white to-slate-400 bg-clip-text text-2xl font-bold text-transparent sm:text-3xl">
                {stat.value}
              </dt>
              <dd className="mt-1.5 text-xs text-slate-400">{stat.label}</dd>
            </motion.div>
          ))}
        </motion.dl>

        {!reduceMotion && (
          <motion.div
            aria-hidden
            animate={{ y: [0, 8, 0] }}
            transition={{ duration: 2.2, repeat: Infinity, ease: 'easeInOut' }}
            className="mt-16 flex justify-center"
          >
            <ChevronDownIcon className="h-5 w-5 text-slate-600" />
          </motion.div>
        )}
      </section>

      {/* ---------------------------------------------------------------- */}
      {/* Pipeline                                                          */}
      {/* ---------------------------------------------------------------- */}
      <Section id="pipeline" eyebrow="How it works" title="Five stages, one request">
        <p className="mx-auto mb-12 max-w-2xl text-center text-slate-400">
          A report enters, passes the guardrails, and three specialised agents reason over it
          in turn. Nothing is auto-actioned without clearing every gate.
        </p>
        <PipelineDiagram />
      </Section>

      {/* ---------------------------------------------------------------- */}
      {/* Categories                                                        */}
      {/* ---------------------------------------------------------------- */}
      <Section
        id="categories"
        eyebrow="Coverage"
        title="Eight categories, with the boundaries written down"
      >
        <p className="mx-auto mb-12 max-w-2xl text-center text-slate-400">
          Each category ships with a definition, worked examples and an explicit
          &ldquo;what this is <em>not</em>&rdquo; — the edge cases that separate a rude comment
          from harassment.
        </p>
        <motion.ul
          initial="hidden"
          whileInView="show"
          viewport={inView}
          variants={stagger(0.05)}
          className="mx-auto grid max-w-4xl grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4"
        >
          {CATEGORIES.map((category) => (
            <motion.li
              key={category.name}
              variants={fadeUp}
              whileHover={{ y: -4 }}
              className="group relative overflow-hidden rounded-xl border border-white/10 bg-white/[0.03] p-4 backdrop-blur transition-colors hover:border-white/20"
            >
              <span
                className={`mb-3 block h-1 w-8 rounded-full bg-gradient-to-r ${category.tone}`}
              />
              <span className="text-sm font-medium text-slate-200">{category.name}</span>
            </motion.li>
          ))}
        </motion.ul>
      </Section>

      {/* ---------------------------------------------------------------- */}
      {/* Capabilities                                                      */}
      {/* ---------------------------------------------------------------- */}
      <Section id="capabilities" eyebrow="Capabilities" title="Built like production software">
        <motion.div
          initial="hidden"
          whileInView="show"
          viewport={inView}
          variants={stagger(0.07)}
          className="mx-auto grid max-w-5xl grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3"
        >
          {CAPABILITIES.map((capability) => (
            <motion.article
              key={capability.title}
              variants={fadeUp}
              whileHover={{ y: -5 }}
              className="group relative overflow-hidden rounded-2xl border border-white/10 bg-white/[0.03] p-6 backdrop-blur transition-colors hover:border-white/20"
            >
              <div
                aria-hidden
                className="absolute -right-16 -top-16 h-32 w-32 rounded-full bg-indigo-500/10 blur-2xl transition-opacity duration-500 group-hover:opacity-100 md:opacity-0"
              />
              <span className="relative inline-flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500/20 to-violet-500/20 ring-1 ring-inset ring-white/10">
                <capability.icon className="h-5 w-5 text-indigo-300" />
              </span>
              <h3 className="relative mt-4 text-base font-semibold text-white">
                {capability.title}
              </h3>
              <p className="relative mt-2 text-sm leading-relaxed text-slate-400">
                {capability.body}
              </p>
            </motion.article>
          ))}
        </motion.div>
      </Section>

      {/* ---------------------------------------------------------------- */}
      {/* Guardrails                                                        */}
      {/* ---------------------------------------------------------------- */}
      <Section
        id="guardrails"
        eyebrow="Guardrails"
        title="The model is never the last line of defence"
      >
        <p className="mx-auto mb-12 max-w-2xl text-center text-slate-400">
          Guardrails are additive, not blocking. A suspected injection flags the report for a
          human — it never suppresses it, because a false positive in Trust &amp; Safety means
          silencing a real victim.
        </p>
        <motion.div
          initial="hidden"
          whileInView="show"
          viewport={inView}
          variants={stagger(0.08)}
          className="mx-auto grid max-w-4xl grid-cols-1 gap-4 md:grid-cols-2"
        >
          {GUARDRAILS.map((guardrail) => (
            <motion.div
              key={guardrail.title}
              variants={fadeUp}
              className="rounded-2xl border border-white/10 bg-gradient-to-b from-white/[0.05] to-transparent p-6 backdrop-blur"
            >
              <span className="inline-flex rounded-full bg-indigo-500/15 px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wider text-indigo-300 ring-1 ring-inset ring-indigo-400/20">
                {guardrail.stage}
              </span>
              <h3 className="mt-3.5 text-base font-semibold text-white">{guardrail.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-slate-400">{guardrail.body}</p>
            </motion.div>
          ))}
        </motion.div>
      </Section>

      {/* ---------------------------------------------------------------- */}
      {/* Stack                                                             */}
      {/* ---------------------------------------------------------------- */}
      <Section id="stack" eyebrow="Under the hood" title="The stack">
        <motion.div
          initial="hidden"
          whileInView="show"
          viewport={inView}
          variants={stagger(0.05)}
          className="mx-auto grid max-w-3xl grid-cols-1 gap-px overflow-hidden rounded-2xl border border-white/10 bg-white/10 sm:grid-cols-2"
        >
          {STACK.map((item) => (
            <motion.div key={item.name} variants={fadeUp} className="bg-slate-950/80 p-5">
              <p className="text-sm font-semibold text-white">{item.name}</p>
              <p className="mt-1 text-xs leading-relaxed text-slate-400">{item.role}</p>
            </motion.div>
          ))}
        </motion.div>
      </Section>

      {/* ---------------------------------------------------------------- */}
      {/* CTA                                                               */}
      {/* ---------------------------------------------------------------- */}
      <section className="relative px-5 py-24 sm:px-8 sm:py-32">
        <motion.div
          initial="hidden"
          whileInView="show"
          viewport={inView}
          variants={stagger(0.1)}
          className="relative mx-auto max-w-3xl overflow-hidden rounded-3xl border border-white/10 bg-gradient-to-b from-indigo-500/10 via-violet-500/5 to-transparent px-6 py-14 text-center backdrop-blur sm:px-12"
        >
          <div
            aria-hidden
            className="absolute -top-24 left-1/2 h-48 w-96 -translate-x-1/2 rounded-full bg-indigo-500/20 blur-3xl"
          />
          <motion.h2
            variants={fadeUp}
            className="relative text-balance text-3xl font-bold tracking-tight sm:text-4xl"
          >
            See it triage a real report
          </motion.h2>
          <motion.p
            variants={fadeUp}
            className="relative mx-auto mt-4 max-w-xl text-pretty text-slate-400"
          >
            Submit a report and watch the full pipeline run — classification, severity, the
            policy passages it retrieved and the audit trail it wrote.
          </motion.p>
          <motion.div
            variants={fadeUp}
            className="relative mt-8 flex flex-col justify-center gap-3 sm:flex-row"
          >
            <Link
              to="/app/submit"
              className="group inline-flex items-center justify-center gap-2 rounded-xl bg-white px-6 py-3 text-sm font-semibold text-slate-900 transition-transform hover:-translate-y-0.5"
            >
              Submit a report
              <ArrowRightIcon className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
            </Link>
            <a
              href="/docs"
              className="inline-flex items-center justify-center gap-2 rounded-xl border border-white/15 bg-white/5 px-6 py-3 text-sm font-semibold text-white transition-colors hover:bg-white/10"
            >
              Browse the API
            </a>
          </motion.div>
        </motion.div>
      </section>

      {/* ---------------------------------------------------------------- */}
      <footer className="relative border-t border-white/10 px-5 py-8 sm:px-8">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-4 text-xs text-slate-500 sm:flex-row">
          <div className="flex items-center gap-2">
            <ShieldCheckIcon className="h-4 w-4" />
            <span>TrustGuard — Trust &amp; Safety triage agent</span>
          </div>
          <div className="flex items-center gap-5">
            <Link to="/app" className="transition-colors hover:text-slate-300">
              Dashboard
            </Link>
            <a href="/docs" className="transition-colors hover:text-slate-300">
              API docs
            </a>
            <span>MIT licensed</span>
          </div>
        </div>
      </footer>
    </div>
  )
}

/** Consistent section shell: eyebrow, heading, and reveal-on-scroll header. */
function Section({
  id,
  eyebrow,
  title,
  children,
}: {
  id: string
  eyebrow: string
  title: string
  children: React.ReactNode
}) {
  return (
    <section id={id} className="relative scroll-mt-20 px-5 py-20 sm:px-8 sm:py-28">
      <motion.div
        initial="hidden"
        whileInView="show"
        viewport={inView}
        variants={stagger(0.08)}
        className="mx-auto mb-4 max-w-2xl text-center"
      >
        <motion.p
          variants={fadeUp}
          className="text-xs font-semibold uppercase tracking-[0.2em] text-indigo-400"
        >
          {eyebrow}
        </motion.p>
        <motion.h2
          variants={fadeUp}
          className="mt-3 text-balance text-3xl font-bold tracking-tight sm:text-4xl"
        >
          {title}
        </motion.h2>
      </motion.div>
      <div className="mt-10">{children}</div>
    </section>
  )
}
