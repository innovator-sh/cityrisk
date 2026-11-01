import { expect, test, type Page } from '@playwright/test'

/** E2E_API=real runs the same specs against `make run` (the real API) instead of the mock. */
const REAL = process.env.E2E_API === 'real'

const bareNumbers = (page: Page) =>
  page.evaluate(() =>
    Array.from(document.querySelectorAll('[data-number]'))
      .filter((el) => !el.parentElement?.querySelector(':scope > [data-badge]'))
      .map((el) => el.textContent),
  )

const mapReady = async (page: Page) => {
  await expect(page.getByTestId('city-map').locator('g[data-asset]')).toHaveCount(90)
}

test.describe('city', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/')
    await mapReady(page)
  })

  test('shows every asset, a GRAPH mark on city risk and flags the mock data', async ({ page }) => {
    const headline = page.getByText('City risk', { exact: true }).locator('..')
    await expect(headline.locator('[data-badge="GRAPH"]').first()).toBeVisible()
    if (!REAL) await expect(page.getByTestId('mock-flag')).toBeVisible()
    else await expect(page.getByTestId('mock-flag')).toHaveCount(0)
    expect(await bareNumbers(page)).toEqual([])
  })

  test('the attack simulation plays the break-in, the 24 h outage and a defence', async ({
    page,
  }) => {
    await page.getByRole('button', { name: 'Run the attack' }).click()
    const story = page.getByTestId('sim-story')
    await expect(story.getByText(/Valid Accounts/)).toBeVisible({ timeout: 5000 })
    await expect(page.locator('g[data-state="compromised"]').first()).toBeVisible()
    await expect(page.getByTestId('time-bar')).toBeVisible({ timeout: 8000 })
    await expect(page.locator('g[data-state="down"]').first()).toBeVisible()
    await expect(story.getByRole('button', { name: 'Apply this fix' })).toBeVisible({
      timeout: 20000,
    })
    expect(await bareNumbers(page)).toEqual([])
    await story.getByRole('button', { name: 'Apply this fix' }).click()
    const result = page.getByTestId('defence-result')
    await expect(result).toContainText('City risk falls by')
    await expect(result.locator('[data-badge="GRAPH"]').first()).toBeVisible()
    await expect(page.locator('g[data-state="protected"]')).toHaveCount(1)
  })

  test('map layers: supply lines and network links', async ({ page }) => {
    const map = page.getByTestId('city-map')
    const paths = () => map.locator('svg path').count()
    const before = await paths()
    await page.getByRole('tab', { name: 'Supply lines' }).click()
    expect(await paths()).toBeGreaterThan(before + 100)
    await page.getByRole('tab', { name: 'Network' }).click()
    await expect(map.locator('svg line')).not.toHaveCount(0)
  })

  test('the Sources switch shows the word next to each mark', async ({ page }) => {
    const mark = page.locator('.mark-label').first()
    await expect(mark).toBeHidden()
    await page.getByRole('button', { name: 'Sources' }).click()
    await expect(mark).toBeVisible()
  })

  test('switching scenario reloads the city risk', async ({ page }) => {
    const value = page
      .getByText('City risk', { exact: true })
      .locator('..')
      .locator('[data-number]')
      .first()
    const before = await value.textContent()
    await page.getByLabel('Scenario').selectOption('vendor_compromise')
    await expect(value).not.toHaveText(before ?? '')
  })
})

test.describe('priorities', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/#/priorities')
    await expect(page.locator('tr[data-asset]')).toHaveCount(9)
  })

  test('ranks by risk removed, shows the decoy, and draws both plan curves', async ({ page }) => {
    await expect(page.locator('tr[data-asset]').last()).toContainText('Corporate Mail Server 1')
    await expect(page.locator('path.recharts-line-curve')).toHaveCount(2)
    await expect(page.getByTestId('plan-outcome')).toContainText('CityRisk plan')
    await expect(page.getByTestId('work-plan').locator('li')).toHaveCount(6)
    expect(await bareNumbers(page)).toEqual([])
  })

  test('applying the narrative segment fix gives a negative delta', async ({ page }) => {
    await page.getByLabel('Action', { exact: true }).selectOption('segment')
    await page.getByLabel('Link', { exact: true }).selectOption('PWR-002->WTR-002')
    await page.getByRole('button', { name: 'Apply' }).click()
    const result = page.getByTestId('whatif-result')
    await expect(result).toBeVisible()
    await expect(result).toContainText('−')
    await expect(result.locator('[data-badge]').first()).toBeVisible()
  })

  test('the asset drawer: FEED mark on a CVE, compliance, and every tab marked', async ({
    page,
  }) => {
    await page.locator('tr[data-asset]').first().click()
    const dialog = page.getByRole('dialog')
    await expect(dialog).toContainText('Vendor Remote Access Gateway 1')
    await expect(dialog.getByTestId('brief')).toBeVisible()
    for (const tab of ['Overview', 'Flaws', 'Paths', 'Impact', 'Why', 'Fixes', 'Compliance']) {
      await dialog.getByRole('tab', { name: tab }).click()
      await page.waitForTimeout(200)
      expect(await bareNumbers(page), `tab ${tab}`).toEqual([])
    }
    await expect(dialog.getByTestId('incident-draft')).toContainText('Not legal advice.')
    await dialog.getByRole('tab', { name: 'Flaws' }).click()
    const cveRow = dialog.locator('tr', { hasText: 'CVE-2018-13379' })
    await expect(cveRow.locator('[data-badge="FEED"]').first()).toBeVisible()
  })
})

test('live detection streams readings with their provenance', async ({ page }) => {
  await page.goto('/#/live')
  await page.getByRole('button', { name: 'Start the replay' }).click()
  const banner = page.getByTestId('live-banner')
  // MODEL against the real API; the mock's recorded series is the synthetic stream (SYNTHETIC).
  await expect(banner.locator(REAL ? '[data-badge="MODEL"]' : '[data-badge]').first()).toBeVisible({
    timeout: 5000,
  })
  if (!REAL) {
    const first = await banner.textContent()
    await expect(banner).not.toHaveText(first ?? '', { timeout: 8000 })
  }
  await expect(page.locator('path.recharts-line-curve:not(#lab *)')).toHaveCount(2) // the lab card draws its own
  expect(await bareNumbers(page)).toEqual([])
  // Leave no replay running: a second one on the same asset is refused with a 409.
  await page.getByRole('button', { name: 'Stop' }).click()
  await expect(page.getByRole('button', { name: /Start the replay|Replay again/ })).toBeVisible()
})

test('a role shortcut on the Start screen launches the attack simulation', async ({ page }) => {
  await page.goto('/#/start')
  await page.getByRole('radio', { name: /City CISO/ }).click()
  await expect(page.getByRole('link', { name: /City CISO/ })).toBeVisible()
  await page
    .getByTestId('role-shortcuts')
    .getByRole('button', { name: /Run an attack on the riskiest asset/ })
    .click()
  await expect(page.getByTestId('sim-story').getByText(/Valid Accounts/)).toBeVisible({
    timeout: 8000,
  })
  await expect(page).toHaveURL(/#\/$/)
})

test('the model screen shows the marks, the model gates and the settings', async ({ page }) => {
  await page.goto('/#/model')
  await expect(page.getByText('Exploit likelihood')).toBeVisible()
  await expect(page.getByText('Gate passed').first()).toBeVisible()
  await expect(page.getByText('Flaw on the CISA exploited list')).toBeVisible()
  expect(await bareNumbers(page)).toEqual([])
})

test('the light theme changes the colours, keeps every number marked and is remembered', async ({
  page,
}) => {
  await page.goto('/')
  await mapReady(page)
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

test('activity lists session events and opens one', async ({ page }) => {
  await page.goto('/')
  await mapReady(page)
  await page.getByRole('link', { name: /Activity/ }).click()
  await expect(
    page.getByRole('heading', { name: 'What happened in this session', level: 1 }),
  ).toBeVisible()
  await expect(page.getByTestId('activity-row').first()).toBeVisible()
  await page.getByTestId('activity-row').first().click()
  await expect(page.getByRole('dialog', { name: 'Event details' })).toBeVisible()
  expect(await bareNumbers(page)).toEqual([])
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
  await mapReady(page)
  for (const screen of ['#/priorities', '#/live', '#/model']) {
    await page.goto(`/${screen}`)
    await page.waitForTimeout(400)
  }
  expect(external).toEqual([])
})
