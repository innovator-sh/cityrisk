import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  test: {
    environment: 'jsdom',
    env: { VITE_API_MODE: 'mock' },
    setupFiles: ['./src/test/setup.ts'],
    // Playwright specs live in e2e/ and run with `npm run e2e`, never under vitest.
    include: ['src/**/*.test.{ts,tsx}', 'mock/**/*.test.ts'],
    css: false,
  },
})
