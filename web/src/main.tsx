import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import './index.css'
import App from './App.tsx'
import { API_MODE, shouldRetry } from './api/client'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 60_000, retry: shouldRetry, refetchOnWindowFocus: false },
  },
})

async function boot() {
  if (API_MODE === 'mock') {
    // Dynamic import: the mock and its fixtures are not part of a real-mode bundle.
    const { startMock } = await import('../mock/browser')
    await startMock()
  }
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <QueryClientProvider client={queryClient}>
        <App />
      </QueryClientProvider>
    </StrictMode>,
  )
}

void boot()
