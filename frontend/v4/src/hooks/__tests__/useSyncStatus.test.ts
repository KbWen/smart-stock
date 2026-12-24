/**
 * The dashboard and the background sync (docs/specs/data-freshness-and-failures.md rules 4 and 5).
 * The first test guards against the idle request loop: hundreds of status requests in seconds.
 */
import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

type Reply = Record<string, unknown>
const IDLE: Reply = { is_syncing: false, total: 0, current: 0, failed_count: 0, current_ticker: '', sync_epoch: 0, last_result: null }
const RUNNING: Reply = { ...IDLE, is_syncing: true, total: 10, current: 4, failed_count: 1, current_ticker: '2330 台積電' }

let status: Reply | number  // a number is an HTTP error
let postStatus: number
let calls: string[]
let post: RequestInit | undefined

const count = (url: string) => calls.filter((c) => c === url).length
const advance = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms))

/** A fresh module per test: the last seen sync is remembered outside the component. */
const mount = async () => {
    const { useDashboardData } = await import('../useDashboardData')
    const hook = renderHook(() => useDashboardData())
    await advance(0)
    return hook
}

describe('useDashboardData — sync', () => {
    beforeEach(() => {
        vi.resetModules()
        vi.useFakeTimers()
        vi.spyOn(console, 'error').mockImplementation(() => {})
        status = IDLE
        postStatus = 200
        calls = []
        post = undefined
        vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
            calls.push(url)
            const answer = (body: unknown, code = 200) =>
                ({ ok: code < 300, status: code, json: async () => body, text: async () => JSON.stringify(body) }) as Response
            if (url === '/api/sync/status') return typeof status === 'number' ? answer({}, status) : answer(status)
            if (url === '/api/sync') {
                post = init
                return answer({ error: 'Rate limit exceeded: 5 per 1 minute' }, postStatus)
            }
            if (url === '/api/market_status') return answer({ total_stocks: 1, price_date: '2026-12-23' })
            return answer([{ updated_at: '2026-12-24 07:27:33.123456' }])
        }))
    })
    afterEach(() => {
        vi.unstubAllGlobals()
        vi.restoreAllMocks()
        vi.useRealTimers()
    })

    it('asks for the status once while idle', async () => {
        await mount()
        await advance(60_000)
        expect(count('/api/sync/status')).toBe(1)
        expect(count('/api/market_status')).toBe(1)
        expect(calls).toHaveLength(3)
    })

    it('polls while a sync runs, then stops, keeps the result and loads all views again', async () => {
        status = RUNNING
        const { result } = await mount()
        expect(result.current.syncStatus).toMatchObject({ isSyncing: true, current: 4, total: 10, failedCount: 1 })
        await advance(6_000)
        expect(count('/api/sync/status')).toBe(4)
        expect(count('/api/market_status')).toBe(1)

        status = { ...IDLE, total: 10, current: 10, failed_count: 2, sync_epoch: 1, last_result: 'partial' }
        await advance(2_000)
        expect(result.current.syncStatus).toMatchObject({ isSyncing: false, lastResult: 'partial', failedCount: 2, total: 10 })
        expect(count('/api/market_status')).toBe(2)
        expect(count('/api/v4/sniper/candidates?limit=1')).toBe(2)

        await advance(60_000)
        expect(count('/api/sync/status')).toBe(5)
        expect(result.current.syncStatus.lastResult).toBe('partial')
    })

    it('shows the result of a sync that ended before the page was opened', async () => {
        status = { ...IDLE, total: 10, failed_count: 10, last_result: 'failed' }
        const { result } = await mount()
        expect(result.current.syncStatus).toMatchObject({ lastResult: 'failed', failedCount: 10 })
    })

    it('starts a sync with the header the server requires', async () => {
        const { result } = await mount()
        await act(() => result.current.triggerSync())
        expect(post?.method).toBe('POST')
        expect(post?.headers).toMatchObject({ 'X-Requested-With': 'XMLHttpRequest' })
    })

    it('does not take an idle answer right after the start for the end of the sync', async () => {
        status = { ...IDLE, last_result: 'ok' }
        const { result } = await mount()
        await act(() => result.current.triggerSync())
        expect(result.current.syncStatus).toMatchObject({ isSyncing: true, lastResult: null })
        await advance(2_000)  // the server has not begun yet
        expect(result.current.syncStatus.isSyncing).toBe(true)
        status = RUNNING
        await advance(2_000)
        status = { ...IDLE, last_result: 'failed', failed_count: 10, total: 10 }
        await advance(2_000)
        expect(result.current.syncStatus).toMatchObject({ isSyncing: false, lastResult: 'failed' })
    })

    it('ends for a sync that was over before the first look', async () => {
        const { result } = await mount()
        await act(() => result.current.triggerSync())
        status = { ...IDLE, last_result: 'failed' }  // no stock list: over at once, nothing saved
        await advance(4_000)
        expect(result.current.syncStatus).toMatchObject({ isSyncing: false, lastResult: 'failed' })
        const asked = count('/api/sync/status')
        await advance(60_000)
        expect(count('/api/sync/status')).toBe(asked)
    })

    it.each([
        [429, /太頻繁/],
        [403, /403/],
        [500, /500/],
    ])('shows a start refused with %i and does not poll', async (code, text) => {
        status = { ...IDLE, last_result: 'ok', total: 10 }
        postStatus = code
        const { result } = await mount()
        await act(() => result.current.triggerSync())
        expect(result.current.syncStatus.isSyncing).toBe(false)
        expect(result.current.syncStatus.startError).toMatch(text)
        expect(result.current.syncStatus.lastResult).toBe('ok')  // the last sync has not changed
        await advance(60_000)
        expect(count('/api/sync/status')).toBe(1)

        postStatus = 200
        await act(() => result.current.triggerSync())
        expect(result.current.syncStatus.startError).toBeNull()
    })

    it('goes on asking when the progress cannot be read during a sync', async () => {
        status = RUNNING
        const { result } = await mount()
        status = 500
        await advance(2_000)
        expect(result.current.syncStatus).toMatchObject({ isSyncing: true, progressUnreadable: true })
        status = RUNNING
        await advance(2_000)
        expect(result.current.syncStatus.progressUnreadable).toBe(false)
    })

    it('says that the result is unknown when an old server does not report one', async () => {
        const old: Reply = { is_syncing: true, total: 10, current: 1, failed_count: 0, current_ticker: '', sync_epoch: 0 }
        status = old
        const { result } = await mount()
        status = { ...old, is_syncing: false, sync_epoch: 1 }
        await advance(2_000)
        expect(result.current.syncStatus.lastResult).toBe('unknown')
    })

    it('loads again when a sync ended while the user was on another page', async () => {
        status = RUNNING
        const first = await mount()
        first.unmount()
        status = { ...IDLE, sync_epoch: 1, last_result: 'ok' }
        await advance(5_000)
        const before = count('/api/market_status')
        await mount()  // within the cache time: without a reload the old answer would stay
        expect(count('/api/market_status')).toBe(before + 1)
    })
})
