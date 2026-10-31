/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** `mock` serves the recorded snapshot through msw; `real` calls the FastAPI app. */
  readonly VITE_API_MODE?: 'mock' | 'real'
  /** Base URL of the FastAPI app (real mode). */
  readonly VITE_API_URL?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
