import { expect, test, type Page } from '@playwright/test'

/** E2E_API=real runs the same specs against `make run` (the Phase 4 API); the explain route (P7) answers 404 there. */
const REAL = process.env.E2E_API === 'real'

const bareNumbers = (page: Page) =>
  page.evaluate(() =>
    Array.from(document.querySelectorAll('[data-number]'))
      .filter((el) => !el.parentElement?.querySelector(':scope > [data-badge]'))
      .map((el) => el.textContent),
  )

test.describe('overview', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/')
    await expect(page.getByRole('heading', { level: 1 })).toContainText(
      'is the biggest risk to the city',
    )
  })

  test('shows a GRAPH mark on city risk and flags the mock data', async ({ page }) => {
    const status = page.locator('dl[aria-label="City status"]')
    await expect(status.locator('[data-badge="GRAPH"]').first()).toBeVisible()
    if (!REAL) await expect(page.getByTestId('mock-flag')).toBeVisible()
    else await expect(page.getByTestId('mock-flag')).toHaveCount(0)
  })

  test('opens the top asset with a FEED mark on a CVE row', async ({ page }) => {
    await page.locator('tr[data-asset]').first().click()
    const dialog = page.getByRole('dialog')
    await expect(dialog).toContainText('Vendor Remote Access Gateway 1')
    await dialog.getByRole('tab', { name: 'Flaws' }).click()
    const cveRow = dialog.locator('tr', { hasText: 'CVE-2018-13379' })
    await expect(cveRow.locator('[data-badge="FEED"]').first()).toBeVisible()
  })

  test('applying the narrative segment fix gives a negative delta', async ({ page }) => {
    await page.getByLabel('Action').selectOption('segment')
    await page.getByLabel('Link').selectOption('PWR-002->WTR-002')
    await page.getByRole('button', { name: 'Apply' }).click()
    const result = page.getByTestId('whatif-result')
    await expect(result).toBeVisible()
    await expect(result).toContainText('−')
    await expect(result.locator('[data-badge]').first()).toBeVisible()
  })

  test('starting a replay shows the replayed asset within 5 seconds', async ({ page }) => {
    await page.getByRole('button', { name: 'Replay', exact: true }).click()
    const readout = page.getByTestId('replay-asset')
    await expect(readout).toBeVisible({ timeout: 5000 })
    await expect(readout.locator('[data-badge]').first()).toBeVisible()
    await expect(page.getByRole('button', { name: 'Stop' })).toBeVisible()
    // The mock replays a series with an attack burst. Against the real API the machine may only
    // have the synthetic fallback (D-524), which stays flat until its burst, so only the mock is
    // asked to change within seconds.
    if (!REAL) {
      const first = await readout.textContent()
      await expect(readout).not.toHaveText(first ?? '', { timeout: 8000 })
    }
    expect(await bareNumbers(page)).toEqual([])
    // Leave no replay running: a second one on the same asset is refused with a 409.
    await page.getByRole('button', { name: 'Stop' }).click()
    await expect(page.getByRole('button', { name: 'Replay', exact: true })).toBeVisible()
  })

  test('shows the P10 to P90 range and the plan with both curves', async ({ page }) => {
    await expect(page.locator('[data-term="likelyRange"]')).toBeVisible()
    // Jargon has a plain definition on hover or focus.
    await expect(page.locator('[data-term="phe"]').first()).toHaveAttribute(
      'data-tip',
      /Person-hour equivalents/,
    )
    await expect(page.locator('#plan path.recharts-line-curve')).toHaveCount(2)
    await expect(page.locator('#plan [data-number]').first()).toBeVisible()
  })

  test('every number has a sibling provenance mark', async ({ page }) => {
    await expect(page.locator('tr[data-asset]')).toHaveCount(6)
    expect(await bareNumbers(page)).toEqual([])
    await page.locator('tr[data-asset]').first().click()
    for (const tab of ['Overview', 'Flaws', 'Paths', 'Cascade', 'Why', 'Fixes', 'Explain']) {
      await page.getByRole('dialog').getByRole('tab', { name: tab }).click()
      await page.waitForTimeout(150)
      expect(await bareNumbers(page), `tab ${tab}`).toEqual([])
    }
  })

  test('the light theme changes the colours, keeps every number marked and is remembered', async ({
    page,
  }) => {
    const background = () => page.evaluate(() => getComputedStyle(document.body).backgroundColor)
    const dark = await background()
    await page.getByRole('button', { name: 'Switch to the light theme' }).click()
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
    expect(await background()).not.toBe(dark)
    expect(await bareNumbers(page)).toEqual([])
    await page.reload()
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
    await page.getByRole('button', { name: 'Switch to the dark theme' }).click()
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
    expect(await background()).toBe(dark)
  })

  test('the Sources switch shows the word next to each mark', async ({ page }) => {
    const mark = page.locator('#path .mark-label').first()
    await expect(mark).toBeHidden()
    await page.getByRole('button', { name: 'Sources' }).click()
    await expect(mark).toBeVisible()
  })

  test('attack path: every step is labelled and every other asset is a named group', async ({
    page,
  }) => {
    const panel = page.locator('#path')
    await expect(panel.getByText('How an attacker could get from the internet')).toBeVisible()
    // The step label says how the attacker moves and how likely it is, with a provenance mark.
    await expect(panel.getByText(/chance/).first()).toBeVisible()
    // Assets off the route are counted in a group per column, never drawn as anonymous dots.
    const group = panel.getByRole('button', { name: /other assets?/ }).first()
    await expect(group).toBeVisible()
    await group.click()
    await expect(panel.getByRole('list', { name: /Other assets/ })).toBeVisible()
    await expect(panel.locator('canvas')).toHaveCount(0)
  })

  test('service impact: backup hours, named groups and a status word on every service', async ({
    page,
  }) => {
    await page.getByRole('tab', { name: 'Service impact' }).click()
    const panel = page.locator('#path')
    await expect(panel.getByText(/dependent assets are down/)).toBeVisible()
    await expect(panel.getByText(/backup/).first()).toBeVisible()
    await expect(panel.getByText(/substations?/).first()).toBeVisible()
    // Colour is never the only signal: each listed service says Down or Holding.
    const states = panel.getByText(/^(Down|Holding)$/)
    expect(await states.count()).toBeGreaterThan(1)
    await panel.getByRole('button', { name: /Show all \d+ named services/ }).click()
    expect(await states.count()).toBeGreaterThan(6)
    expect(await bareNumbers(page)).toEqual([])
  })

  test('the offline map', async ({ page }) => {
    await page.getByRole('tab', { name: 'Map' }).click()
    await expect(page.locator('.leaflet-container')).toBeVisible()
    await expect(page.locator('.leaflet-interactive')).not.toHaveCount(0)
  })

  test('switching scenario reloads the ranking', async ({ page }) => {
    const risk = page.locator('dl[aria-label="City status"] dd').first()
    const before = await risk.textContent()
    await page.getByLabel('Scenario').selectOption('vendor_compromise')
    await expect(risk).not.toHaveText(before ?? '')
  })
})

test.describe('activity', () => {
  test('lists session events and opens one', async ({ page }) => {
    await page.goto('/')
    await expect(page.getByRole('heading', { level: 1 })).toContainText('biggest risk')
    await page.getByRole('link', { name: 'Open all' }).click()
    await expect(page.getByRole('heading', { name: 'Recent activity', level: 1 })).toBeVisible()
    await expect(page.getByTestId('activity-row').first()).toBeVisible()
    await page.getByTestId('activity-row').first().click()
    await expect(page.getByRole('dialog', { name: 'Event details' })).toBeVisible()
    expect(await bareNumbers(page)).toEqual([])
  })
})

test('works offline: no request leaves localhost (no tiles, fonts or CDN)', async ({ page }) => {
  const external: string[] = []
  page.on('request', (r) => {
    const u = new URL(r.url())
    if (!['localhost', '127.0.0.1'].includes(u.hostname) && u.protocol.startsWith('http')) {
      external.push(r.url())
    }
  })
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1 })).toContainText('biggest risk')
  await page.getByRole('tab', { name: 'Map' }).click()
  await expect(page.locator('.leaflet-container')).toBeVisible()
  await page.waitForTimeout(500)
  expect(external).toEqual([])
})
