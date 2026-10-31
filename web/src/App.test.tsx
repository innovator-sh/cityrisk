import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { describe, expect, it, vi } from 'vitest'
import App from './App'

// Canvas and map libraries need a real browser; they are covered by the Playwright suite.
vi.mock('react-cytoscapejs', () => ({ default: () => <div data-testid="cytoscape" /> }))
vi.mock('./graph/MapView', () => ({ MapView: () => <div data-testid="map" /> }))

function renderApp() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <App />
    </QueryClientProvider>,
  )
}

describe('dashboard against the recorded engine snapshot', () => {
  it('opens with the finding built from the API, not hard-coded', async () => {
    renderApp()
    expect(
      await screen.findByRole('heading', {
        level: 1,
        name: 'Vendor Remote Access Gateway 1 is the biggest risk to the city',
      }),
    ).toBeInTheDocument()
    expect(screen.getByTestId('mock-flag')).toHaveTextContent('Mock data')
  })

  it('ranks by city risk removed and shows the CVSS-10 decoy far down', async () => {
    renderApp()
    const rows = await waitFor(() => {
      const r = document.querySelectorAll('tr[data-asset]')
      expect(r.length).toBe(6)
      return Array.from(r)
    })
    expect(rows[0]).toHaveTextContent('Vendor Remote Access Gateway 1')
    expect(rows[1]).toHaveTextContent('Power SCADA Server 1')
    const decoy = rows[5]
    expect(decoy).toHaveTextContent('Corporate Mail Server 1')
    expect(decoy).toHaveTextContent('10.0')
    expect(decoy).toHaveTextContent('0.0%')
  })

  it('puts a provenance mark beside every number on the page', async () => {
    renderApp()
    await screen.findByRole('heading', { level: 1, name: /biggest risk/ })
    await waitFor(() => expect(document.querySelectorAll('tr[data-asset]').length).toBe(6))
    const numbers = document.querySelectorAll('[data-number]')
    expect(numbers.length).toBeGreaterThan(10)
    for (const el of numbers) {
      expect(el.parentElement?.querySelector('[data-badge]')).not.toBeNull()
    }
  })

  it('opens the asset sheet from a table row and shows the why waterfall', async () => {
    renderApp()
    const row = await waitFor(() => {
      const r = document.querySelector('tr[data-asset="PWR-001"]')
      expect(r).not.toBeNull()
      return r as HTMLElement
    })
    fireEvent.click(row)
    const dialog = await screen.findByRole('dialog')
    expect(await within(dialog).findByText('PWR-001, Power, Perimeter')).toBeInTheDocument()
    fireEvent.click(within(dialog).getByRole('tab', { name: 'Why' }))
    expect(await within(dialog).findByText('Local chance')).toBeInTheDocument()
    expect(within(dialog).getByText('Chance it is compromised')).toBeInTheDocument()
    expect(within(dialog).getByText('Reach through other assets')).toBeInTheDocument()
    expect(within(dialog).getByText('Entry weight')).toBeInTheDocument()
    fireEvent.click(within(dialog).getByRole('tab', { name: 'Fixes' }))
    fireEvent.click(await within(dialog).findByRole('button', { name: 'Compare fixes' }))
    await waitFor(() => expect(dialog.querySelectorAll('[data-number]').length).toBeGreaterThan(3))
    fireEvent.click(within(dialog).getByRole('tab', { name: 'Flaws' }))
    expect(await within(dialog).findByText('CVE-2018-13379')).toBeInTheDocument()
    expect(dialog.querySelector('[data-badge="FEED"]')).not.toBeNull()
  })

  it('applies the segment fix, shows a negative delta, logs it, and resets', async () => {
    renderApp()
    const action = (await screen.findByLabelText('Action')) as HTMLSelectElement
    await waitFor(() => expect(action.options.length).toBeGreaterThan(5))
    fireEvent.change(action, { target: { value: 'segment' } })
    const target = screen.getByLabelText('Link') as HTMLSelectElement
    await waitFor(() => expect(target.options.length).toBeGreaterThan(100))
    fireEvent.change(target, { target: { value: 'PWR-002->WTR-002' } })
    fireEvent.click(screen.getByRole('button', { name: 'Apply' }))
    const result = await screen.findByTestId('whatif-result')
    expect(result).toHaveTextContent('−20.4%')
    expect(result.querySelector('[data-badge="GRAPH"]')).not.toBeNull()
    // the session log shows what was done
    expect((await screen.findAllByText('What-if: Segment the link')).length).toBeGreaterThan(0)
    fireEvent.click(screen.getByRole('button', { name: 'Reset' }))
    await waitFor(() => expect(screen.queryByTestId('whatif-result')).toBeNull())
  })

  it('refuses to patch an OT device and offers alternatives that can be applied', async () => {
    renderApp()
    const action = (await screen.findByLabelText('Action')) as HTMLSelectElement
    await waitFor(() => expect(action.options.length).toBeGreaterThan(5))
    fireEvent.change(action, { target: { value: 'patch_cve' } })
    const asset = screen.getByLabelText('Asset') as HTMLSelectElement
    await waitFor(() => expect(asset.options.length).toBeGreaterThan(5))
    fireEvent.change(asset, { target: { value: 'WTR-004' } })
    const target = screen.getByLabelText('Flaw') as HTMLSelectElement
    await waitFor(() => expect(target.options.length).toBeGreaterThan(1))
    fireEvent.change(target, { target: { value: 'WTR-004:CVE-2023-6448' } })
    fireEvent.click(screen.getByRole('button', { name: 'Apply' }))
    expect(await screen.findByText('OT rule: WTR-004 is not patchable')).toBeInTheDocument()
    fireEvent.click(
      await screen.findByRole('button', { name: /Segment the link: Water HMI 1 → Water PLC 1/ }),
    )
    await waitFor(() => expect(screen.queryByText('OT rule: WTR-004 is not patchable')).toBeNull())
  })

  it('shows the activity table with the signals seeded from the API', async () => {
    window.location.hash = '#/activity'
    renderApp()
    expect(
      await screen.findByRole('heading', { name: 'Recent activity', level: 1 }),
    ).toBeInTheDocument()
    await waitFor(() =>
      expect(screen.getAllByTestId('activity-row').length).toBeGreaterThanOrEqual(2),
    )
    expect(screen.getByText('Feed cache verified')).toBeInTheDocument()
    window.location.hash = ''
  })
})
