/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Optional absolute API origin. Empty in production (same-origin on Vercel). */
  readonly VITE_API_BASE_URL?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
