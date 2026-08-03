import { motion, useReducedMotion } from 'framer-motion'

/**
 * Ambient background: drifting aurora blobs over a fine grid.
 *
 * Purely decorative and pointer-events-none, so it never intercepts clicks.
 * Animation is skipped entirely when the visitor prefers reduced motion.
 */
export default function Backdrop() {
  const reduceMotion = useReducedMotion()

  const blobs = [
    {
      className: 'bg-indigo-500/25 w-[38rem] h-[38rem] -top-40 -left-32',
      drift: { x: [0, 60, 0], y: [0, 40, 0] },
      duration: 22,
    },
    {
      className: 'bg-violet-500/20 w-[32rem] h-[32rem] top-1/3 -right-32',
      drift: { x: [0, -50, 0], y: [0, 60, 0] },
      duration: 26,
    },
    {
      className: 'bg-sky-500/15 w-[30rem] h-[30rem] bottom-0 left-1/4',
      drift: { x: [0, 40, 0], y: [0, -40, 0] },
      duration: 30,
    },
  ]

  return (
    <div aria-hidden className="pointer-events-none fixed inset-0 overflow-hidden">
      {/* Grid */}
      <div
        className="absolute inset-0 opacity-[0.18]"
        style={{
          backgroundImage:
            'linear-gradient(to right, rgb(148 163 184 / 0.25) 1px, transparent 1px),' +
            'linear-gradient(to bottom, rgb(148 163 184 / 0.25) 1px, transparent 1px)',
          backgroundSize: '64px 64px',
          maskImage: 'radial-gradient(ellipse 80% 60% at 50% 0%, #000 40%, transparent 100%)',
          WebkitMaskImage:
            'radial-gradient(ellipse 80% 60% at 50% 0%, #000 40%, transparent 100%)',
        }}
      />

      {/* Aurora */}
      {blobs.map((blob, i) => (
        <motion.div
          key={i}
          className={`absolute rounded-full blur-[110px] ${blob.className}`}
          animate={reduceMotion ? undefined : blob.drift}
          transition={{
            duration: blob.duration,
            repeat: Infinity,
            ease: 'easeInOut',
          }}
        />
      ))}
    </div>
  )
}
