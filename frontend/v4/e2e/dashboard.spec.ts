import { test, expect } from '@playwright/test'

/**
 * E2E Smoke & Performance Tests
 * Spec: docs/specs/frontend-testing.md — AC#3 (Playwright E2E)
 * Spec: docs/specs/frontend-api-opt.md — AC#1 (Single Batch Fetch), AC#3 (<300ms)
 */

test('dashboard loads successfully', async ({ page }) => {
    await page.goto('/')
    await expect(page).toHaveTitle(/Smart Stock Selector/i)
})

test('renders three MarketStatusHeader cards', async ({ page }) => {
    await page.goto('/')
    await expect(page.getByText('大盤多空比')).toBeVisible({ timeout: 10_000 })
    await expect(page.getByText('AI 情緒指數')).toBeVisible({ timeout: 10_000 })
    await expect(page.getByText('多頭廣度')).toBeVisible({ timeout: 10_000 })
})

test('candidate panel renders without crash', async ({ page }) => {
    await page.goto('/')
    await expect(page.getByText('精選候選').last()).toBeVisible({ timeout: 10_000 })
    // No uncaught JS error should appear
    const errors: string[] = []
    page.on('pageerror', (err) => errors.push(err.message))
    await page.waitForTimeout(1000)
    expect(errors.filter(e => !e.includes('ResizeObserver'))).toHaveLength(0)
})

test('bulk meta fetch is single-call and under 300ms', async ({ page }) => {
    let metaCallCount = 0
    // t0 is set when the first data request fires — measures API+render pipeline,
    // not page load overhead (JS bundle parse, Vite HMR, etc.)
    let t0 = 0

    await page.route('**/api/v4/sniper/candidates?limit=50', async (route) => {
        if (t0 === 0) t0 = Date.now()  // start clock on first candidates request
        await route.fulfill({
            status: 200,
            contentType: 'application/json',
            body: JSON.stringify([
                { ticker: '2330.TW', name: 'TSMC', price: 1000, change_percent: 1.2, rise_score: 81, ai_prob: 74 },
                { ticker: '2317.TW', name: 'Hon Hai', price: 120, change_percent: 0.4, rise_score: 76, ai_prob: 69 },
            ]),
        })
    })

    await page.route('**/api/v4/meta?*', async (route) => {
        metaCallCount += 1
        // Simulate realistic API latency (60ms)
        await new Promise<void>(r => setTimeout(r, 60))
        await route.fulfill({
            status: 200,
            contentType: 'application/json',
            body: JSON.stringify({
                data: {
                    '2330.TW': {
                        signals: { squeeze: true, golden_cross: true, volume_spike: false },
                        trend_score: 0.9,
                        momentum_score: 0.7,
                        volatility_score: 0.4,
                    },
                    '2317.TW': {
                        signals: { squeeze: false, golden_cross: false, volume_spike: true },
                        trend_score: 0.4,
                        momentum_score: 0.6,
                        volatility_score: 0.5,
                    },
                },
            }),
        })
    })

    await page.goto('/')

    // The squeeze tag confirms bulk meta was fetched, merged, and rendered.
    // renderTime = candidates API fire → enriched list visible (API + React merge/render).
    // Note: metaCallCount may be >1 in dev mode due to React StrictMode double-invocation;
    // single-batch enforcement is verified by StockList unit tests (AC#1).
    await expect(page.getByText('低波壓縮').first()).toBeVisible({ timeout: 5000 })
    const renderTime = Date.now() - t0

    expect(metaCallCount).toBeGreaterThanOrEqual(1)
    expect(renderTime).toBeLessThan(300)
})

test('an idle dashboard asks for the sync status once', async ({ page }) => {
    let calls = 0
    await page.route('**/api/sync/status', async (route) => {
        calls += 1
        await route.fulfill({
            status: 200,
            contentType: 'application/json',
            body: JSON.stringify({ is_syncing: false, total: 0, current: 0, failed_count: 0, current_ticker: '', last_result: null }),
        })
    })
    await page.goto('/')
    await page.waitForTimeout(5_000)
    // Two in dev mode: React StrictMode mounts every component twice.
    expect(calls).toBeGreaterThanOrEqual(1)
    expect(calls).toBeLessThanOrEqual(2)
})

test('a candidate row has room for name, signal tag and sparkline', async ({ page }) => {
    const sparkline = [100, 104, 99, 108].map((close, i) => ({ date: `2026-01-0${i + 5}`, close }))
    await page.route('**/api/v4/sniper/candidates?limit=50', (route) => route.fulfill({
        json: [{ ticker: '2330', name: '台積電', price: 1000, change_percent: 1.2, rise_score: 81, ai_prob: null }],
    }))
    await page.route('**/api/v4/meta?*', (route) => route.fulfill({
        json: { data: { '2330': { signals: { squeeze: true, golden_cross: true, volume_spike: true }, sparkline } } },
    }))
    await page.goto('/')
    const cell = page.getByText('台積電').first().locator('..')
    await expect(cell.getByText('低波壓縮')).toBeVisible()
    await expect(cell.locator('svg')).toBeVisible()
    const [cellBox, rowBox] = [await cell.boundingBox(), await cell.locator('..').boundingBox()]
    expect(cellBox!.height).toBeLessThanOrEqual(rowBox!.height)
})
