import { defineConfig, devices } from '@playwright/test'

/**
 * End-to-end suite (phase_6 P6-8). By default it runs against the msw mock (`vite --mode mock`),
 * which serves the recorded engine snapshot. Set E2E_BASE_URL to point it at a running real stack
 * (`make run` plus `npm run dev:real`) once Phase 4 is merged; the same specs apply.
 */
const external = process.env.E2E_BASE_URL

export default defineConfig({
  testDir: 'e2e',
  reporter: 'list',
  retries: 0,
  workers: 1,
  timeout: 30_000,
  use: {
    ...devices['Desktop Chrome'],
    baseURL: external ?? 'http://localhost:5173',
    viewport: { width: 1440, height: 900 },
    trace: 'retain-on-failure',
  },
  webServer: external
    ? undefined
    : {
        command: 'npm run dev:mock -- --port 5173 --strictPort',
        url: 'http://localhost:5173',
        reuseExistingServer: true,
        timeout: 60_000,
      },
})
