import { motion, useReducedMotion } from 'framer-motion'
import { EASE, inView } from './motion'

/**
 * Animated pipeline diagram — the hero visual.
 *
 * Stages light up in sequence with a packet travelling the connectors, which
 * communicates "a report flows through these stages" faster than prose does.
 */

const STAGES = [
  { label: 'Guardrails', sub: 'PII · injection', tone: 'from-sky-400 to-cyan-400' },
  { label: 'Classify', sub: '8 categories', tone: 'from-indigo-400 to-blue-400' },
  { label: 'Severity', sub: 'P0 – P4', tone: 'from-violet-400 to-purple-400' },
  { label: 'Retrieve', sub: 'policy RAG', tone: 'from-fuchsia-400 to-pink-400' },
  { label: 'Action', sub: 'grounded', tone: 'from-emerald-400 to-teal-400' },
]

export default function PipelineDiagram() {
  const reduceMotion = useReducedMotion()

  return (
    <motion.div
      initial="hidden"
      whileInView="show"
      viewport={inView}
      className="relative mx-auto w-full max-w-5xl"
    >
      {/* Glow behind the rail */}
      <div
        aria-hidden
        className="absolute inset-x-8 top-1/2 h-24 -translate-y-1/2 rounded-full bg-indigo-500/20 blur-3xl"
      />

      <div className="relative rounded-2xl border border-white/10 bg-slate-900/60 p-5 shadow-2xl backdrop-blur-xl sm:p-8">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-stretch sm:gap-2">
          {STAGES.map((stage, i) => (
            <div key={stage.label} className="flex flex-1 items-center gap-2 sm:flex-col sm:gap-3">
              <motion.div
                variants={{
                  hidden: { opacity: 0, y: 16, scale: 0.95 },
                  show: {
                    opacity: 1,
                    y: 0,
                    scale: 1,
                    transition: { duration: 0.5, ease: EASE, delay: i * 0.12 },
                  },
                }}
                className="group relative w-full flex-1 rounded-xl border border-white/10 bg-white/[0.04] p-4 text-center transition-colors hover:border-white/20 hover:bg-white/[0.07]"
              >
                <div
                  className={`mx-auto mb-2.5 h-1 w-8 rounded-full bg-gradient-to-r ${stage.tone}`}
                />
                <p className="text-sm font-semibold text-white">{stage.label}</p>
                <p className="mt-0.5 text-[11px] font-medium tracking-wide text-slate-400">
                  {stage.sub}
                </p>

                {/* Pulse that fires in stage order */}
                {!reduceMotion && (
                  <motion.span
                    aria-hidden
                    className="absolute inset-0 rounded-xl ring-1 ring-inset ring-indigo-400/50"
                    initial={{ opacity: 0 }}
                    animate={{ opacity: [0, 0.9, 0] }}
                    transition={{
                      duration: 2.4,
                      repeat: Infinity,
                      delay: i * 0.42,
                      ease: 'easeInOut',
                    }}
                  />
                )}
              </motion.div>

              {/* Connector (horizontal on desktop, vertical on mobile) */}
              {i < STAGES.length - 1 && (
                <div className="relative hidden h-px w-full sm:block sm:h-px">
                  <div className="absolute inset-0 bg-gradient-to-r from-white/5 via-white/20 to-white/5" />
                </div>
              )}
            </div>
          ))}
        </div>

        {/* Travelling packet along the rail */}
        {!reduceMotion && (
          <motion.div
            aria-hidden
            className="pointer-events-none absolute left-8 right-8 top-1/2 hidden h-px sm:block"
          >
            <motion.span
              className="absolute -top-[3px] h-[7px] w-[7px] rounded-full bg-indigo-300 shadow-[0_0_12px_3px_rgba(129,140,248,0.8)]"
              animate={{ left: ['0%', '100%'] }}
              transition={{ duration: 2.6, repeat: Infinity, ease: 'easeInOut' }}
            />
          </motion.div>
        )}
      </div>

      <motion.p
        variants={{
          hidden: { opacity: 0 },
          show: { opacity: 1, transition: { delay: 0.7, duration: 0.6 } },
        }}
        className="mt-4 text-center text-xs text-slate-500"
      >
        Severity scoring and policy retrieval run concurrently — one fewer round trip per report
      </motion.p>
    </motion.div>
  )
}
