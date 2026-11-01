import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { afterEach, describe, expect, it } from 'vitest'
import App from './App'
import { setRole } from './state/role'

function renderApp(hash = '') {
  window.location.hash = hash
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <App />
    </QueryClientProvider>,
  )
}

function go(hash: string) {
  act(() => {
    window.location.hash = hash
    window.dispatchEvent(new HashChangeEvent('hashchange'))
  })
}

const everyNumberMarked = (root: ParentNode = document) => {
  const numbers = root.querySelectorAll('[data-number]')
  for (const el of numbers) expect(el.parentElement?.querySelector('[data-badge]')).not.toBeNull()
  return numbers.length
}

afterEach(() => {
  window.location.hash = ''
  setRole(null)
})

describe('dashboard against the recorded engine snapshot', () => {
  it('opens on the city map with every asset and the riskiest ones from the API', async () => {
    renderApp()
    const map = await screen.findByTestId('city-map')
    await waitFor(() => expect(map.querySelectorAll('g[data-asset]').length).toBe(90))
    const panel = screen.getByRole('complementary', { name: 'Simulation and details' })
    expect(await within(panel).findByText('Vendor Remote Access Gateway 1')).toBeInTheDocument()
    expect(within(panel).getByText('47.9%')).toBeInTheDocument()
    expect(screen.getByTestId('mock-flag')).toHaveTextContent('Mock data')
    // no engine internals in the chrome: the seed lives on the Model screen only
    expect(screen.queryByText(/seed/i)).toBeNull()
    expect(everyNumberMarked()).toBeGreaterThan(5)
  })

  it('runs the attack: break-in hop by hop, the outage over 24 h, then a defence', async () => {
    renderApp()
    const run = await screen.findByRole('button', { name: 'Run the attack' })
    await waitFor(() => expect(run).toBeEnabled())
    fireEvent.click(run)
    const story = await screen.findByTestId('sim-story')
    expect(
      await within(story).findByText(/Valid Accounts/, {}, { timeout: 4000 }),
    ).toBeInTheDocument()
    expect(
      await within(story).findByText('Assets out of service', {}, { timeout: 8000 }),
    ).toBeInTheDocument()
    expect(document.querySelectorAll('g[data-state="compromised"]').length).toBeGreaterThan(0)
    // jump to the end of the 24 h with the time bar
    const clock = screen.getByLabelText('Time after the break-in') as HTMLInputElement
    fireEvent.change(clock, { target: { value: clock.max } })
    expect(
      await within(story).findByText(/Expected loss if this attack succeeds/),
    ).toBeInTheDocument()
    expect(document.querySelectorAll('g[data-state="down"]').length).toBeGreaterThan(10)
    fireEvent.click(await within(story).findByRole('button', { name: 'Apply this fix' }))
    const result = await screen.findByTestId('defence-result')
    expect(result).toHaveTextContent(/City risk falls by/)
    expect(result.querySelector('[data-badge="GRAPH"]')).not.toBeNull()
    expect(document.querySelectorAll('g[data-state="protected"]').length).toBe(1)
    everyNumberMarked(story)
  }, 20000)

  it('ranks by city risk removed and shows the CVSS-10 decoy far down', async () => {
    renderApp('#/priorities')
    const rows = await waitFor(() => {
      const r = document.querySelectorAll('tr[data-asset]')
      expect(r.length).toBe(9)
      return Array.from(r)
    })
    expect(rows[0]).toHaveTextContent('Vendor Remote Access Gateway 1')
    expect(rows[1]).toHaveTextContent('Power SCADA Server 1')
    const decoy = rows[8]
    expect(decoy).toHaveTextContent('Corporate Mail Server 1')
    expect(decoy).toHaveTextContent('10.0')
    expect(decoy).toHaveTextContent('0.0%')
    expect(await screen.findByTestId('plan-outcome')).toHaveTextContent('CityRisk plan')
    expect(everyNumberMarked()).toBeGreaterThan(10)
  })

  it('opens the asset drawer: brief, why chain, fixes, flaws and the compliance tab', async () => {
    renderApp('#/priorities')
    const row = await waitFor(() => {
      const r = document.querySelector('tr[data-asset="PWR-001"]')
      expect(r).not.toBeNull()
      return r as HTMLElement
    })
    fireEvent.click(row)
    const dialog = await screen.findByRole('dialog')
    expect(await within(dialog).findByText('Power · Perimeter')).toBeInTheDocument()
    expect(await within(dialog).findByTestId('brief')).toHaveTextContent(
      /chance of being compromised/,
    )
    fireEvent.click(within(dialog).getByRole('tab', { name: 'Why' }))
    expect(await within(dialog).findByText('Local chance')).toBeInTheDocument()
    expect(within(dialog).getByText('Reach through other assets')).toBeInTheDocument()
    fireEvent.click(within(dialog).getByRole('tab', { name: 'Fixes' }))
    fireEvent.click(await within(dialog).findByRole('button', { name: 'Compare fixes' }))
    await waitFor(() => expect(dialog.querySelectorAll('[data-number]').length).toBeGreaterThan(3))
    fireEvent.click(within(dialog).getByRole('tab', { name: 'Flaws' }))
    expect(await within(dialog).findByText('CVE-2018-13379')).toBeInTheDocument()
    expect(dialog.querySelector('[data-badge="FEED"]')).not.toBeNull()
    fireEvent.click(within(dialog).getByRole('tab', { name: 'Compliance' }))
    const draft = await within(dialog).findByTestId('incident-draft')
    await waitFor(() => expect(draft).toHaveTextContent('Not legal advice.'))
    expect(draft).toHaveTextContent(/Report to CERT-In within 6 h/)
    expect(await within(dialog).findByText(/CEA Regulations 2026/)).toBeInTheDocument()
  })

  it('applies the segment fix, shows a negative delta, logs it, and resets', async () => {
    renderApp('#/priorities')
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
    fireEvent.click(screen.getByRole('button', { name: 'Reset' }))
    await waitFor(() => expect(screen.queryByTestId('whatif-result')).toBeNull())
    go('#/activity')
    expect((await screen.findAllByText('What-if: Segment the link')).length).toBeGreaterThan(0)
  })

  it('refuses to patch an OT device and offers alternatives that can be applied', async () => {
    renderApp('#/priorities')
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

  it('lays the plan out as ordered work with hours and risk removed', async () => {
    renderApp('#/priorities')
    const plan = await screen.findByTestId('work-plan')
    await waitFor(() => expect(plan.querySelectorAll('li').length).toBe(6))
    expect(plan).toHaveTextContent(/Do this/)
    expect(everyNumberMarked(plan)).toBeGreaterThan(10)
    fireEvent.click(within(plan).getByRole('button', { name: /Show all \d+ steps/ }))
    await waitFor(() => expect(plan.querySelectorAll('li').length).toBeGreaterThan(6))
  })

  it('lets a user pick a role and launch its shortcut straight into the simulation', async () => {
    renderApp('#/start')
    fireEvent.click(await screen.findByRole('radio', { name: /ICCC operator/ }))
    const shortcuts = await screen.findByTestId('role-shortcuts')
    expect(screen.getByRole('link', { name: /ICCC operator/ })).toBeInTheDocument()
    fireEvent.click(
      within(shortcuts).getByRole('button', {
        name: /See what fails if the control centre is hit/,
      }),
    )
    act(() => window.dispatchEvent(new HashChangeEvent('hashchange')))
    expect(await screen.findByTestId('sim-story', {}, { timeout: 5000 })).toBeInTheDocument()
    expect(window.location.hash).toBe('#/')
  }, 15000)

  it('names the asset each live dataset feeds before anything starts', async () => {
    renderApp('#/live')
    expect(
      await screen.findByRole('heading', { name: 'Watch the city react to a real attack' }),
    ).toBeInTheDocument()
    const radios = await screen.findAllByRole('radio')
    expect(radios).toHaveLength(2)
    expect((await screen.findAllByText('Water Pump Stn-2')).length).toBeGreaterThan(0)
    expect(screen.getByRole('button', { name: 'Start the replay' })).toBeInTheDocument()
  })

  it('shows the models and settings in plain words, engine keys only on demand', async () => {
    renderApp('#/model')
    expect(await screen.findByText('Exploit likelihood')).toBeInTheDocument()
    expect(await screen.findByText('Flaw on the CISA exploited list')).toBeInTheDocument()
    expect(screen.queryByText('seed')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Show engine settings' }))
    expect(await screen.findByText('seed')).toBeInTheDocument()
  })

  it('shows the activity table with the signals seeded from the API', async () => {
    renderApp('#/activity')
    expect(
      await screen.findByRole('heading', { name: 'What happened in this session', level: 1 }),
    ).toBeInTheDocument()
    await waitFor(() =>
      expect(screen.getAllByTestId('activity-row').length).toBeGreaterThanOrEqual(2),
    )
    expect(screen.getByText('Feed cache verified')).toBeInTheDocument()
  })
})
