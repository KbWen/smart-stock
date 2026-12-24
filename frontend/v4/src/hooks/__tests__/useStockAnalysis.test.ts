/**
 * useStockAnalysis — unit tests for recommendation badge and stale detection.
 *
 * Spec: docs/specs/frontend-testing.md — AC#4 (Data Mocking), AC#6 (coverage)
 *
 * Mock strategy: vi.mock the useCachedApi module so tests run in jsdom without
 * a network or React component tree.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { renderHook } from '@testing-library/react'
import { useStockAnalysis } from '../useStockAnalysis'

// ─── Mock useCachedApi ───────────────────────────────────────────────────────

const mockUseCachedApi = vi.fn()

vi.mock('../useCachedApi', () => ({
    useCachedApi: (...args: unknown[]) => mockUseCachedApi(...args),
}))

vi.mock('../../lib/apiClient', () => ({
    invalidateApiCache: vi.fn(),
}))

// ─── Helpers ─────────────────────────────────────────────────────────────────

const makeStockDetail = (overrides = {}) => ({
    ticker: '2330.TW',
    name: 'TSMC',
    price: 1000,
    rise_score_breakdown: { total: 85, trend: 0.9, momentum: 0.7, volatility: 0.5 },
    ai_probability: 75,
    analyst_summary: 'Bullish',
    updated_at: '2026-12-24 12:00:00',
    signals: { squeeze: false, golden_cross: true, volume_spike: false },
    ...overrides,
})

const setupMock = (detailOverrides = {}, history: Record<string, unknown> = {}) => {
    mockUseCachedApi.mockImplementation((endpoint: unknown) => {
        const isHistory = String(endpoint).endsWith('/history')
        return {
            data: isHistory ? [] : makeStockDetail(detailOverrides),
            loading: false,
            error: null,
            isPlaceholder: false,
            refetch: vi.fn(),
            ...(isHistory ? history : {}),
        }
    })
}

// ─── Tests ───────────────────────────────────────────────────────────────────

describe('useStockAnalysis — recommendationBadge', () => {
    beforeEach(() => mockUseCachedApi.mockReset())

    it('returns AI 機率偏高 when ai_probability >= 70', () => {
        setupMock({ ai_probability: 75 })
        const { result } = renderHook(() => useStockAnalysis('2330.TW'))
        expect(result.current.recommendationBadge!.text).toBe('AI 機率偏高')
        expect(result.current.recommendationBadge!.color).toContain('sniper-green')
    })

    it('returns AI 機率中等 when ai_probability is 50–69', () => {
        setupMock({ ai_probability: 60 })
        const { result } = renderHook(() => useStockAnalysis('2330.TW'))
        expect(result.current.recommendationBadge!.text).toBe('AI 機率中等')
        expect(result.current.recommendationBadge!.color).toContain('yellow')
    })

    it('returns AI 機率偏低 when ai_probability < 50', () => {
        setupMock({ ai_probability: 30 })
        const { result } = renderHook(() => useStockAnalysis('2330.TW'))
        expect(result.current.recommendationBadge!.text).toBe('AI 機率偏低')
        expect(result.current.recommendationBadge!.color).toContain('red')
    })

    it('returns 資料不足 (not AI 機率偏低) when ai_probability is unavailable (null)', () => {
        setupMock({ ai_probability: null })
        const { result } = renderHook(() => useStockAnalysis('2330.TW'))
        expect(result.current.recommendationBadge!.text).toBe('資料不足')
    })

    it('shows the grade WITH a caption when model_health is degraded (never hide a true number)', () => {
        setupMock({ ai_probability: 75, model_health: { status: 'degraded' } })
        const { result } = renderHook(() => useStockAnalysis('2330.TW'))
        expect(result.current.recommendationBadge!.text).toBe('AI 機率偏高')
        expect(result.current.recommendationBadge!.caption).toBeTruthy()
    })

    it('suppresses the grade when model_health is unavailable, even with a probability, without blaming the stock', () => {
        setupMock({ ai_probability: 75, model_health: { status: 'unavailable' } })
        const { result } = renderHook(() => useStockAnalysis('2330.TW'))
        expect(result.current.recommendationBadge!.text).toBe('AI 尚未訓練')
    })

    it('keeps 資料不足 for a stock that a working model cannot score', () => {
        setupMock({ ai_probability: null, model_health: { status: 'ok' } })
        const { result } = renderHook(() => useStockAnalysis('2330.TW'))
        expect(result.current.recommendationBadge!.text).toBe('資料不足')
    })

    it('does not call a loaded model without metrics untrained', () => {
        setupMock({ ai_probability: 75, model_health: { status: 'unavailable', reason: 'no_metrics' } })
        const { result } = renderHook(() => useStockAnalysis('2330.TW'))
        expect(result.current.recommendationBadge!.text).toBe('AI 未經評估')
    })
})

// docs/specs/data-freshness-and-failures.md rule 6: the last bar decides, not the calculation time.
describe('useStockAnalysis — price date', () => {
    beforeEach(() => {
        mockUseCachedApi.mockReset()
        vi.useFakeTimers({ now: new Date('2026-12-24T15:00:00+08:00') })  // a Thursday, after the close
    })
    afterEach(() => vi.useRealTimers())

    const bars = (...dates: string[]) => ({ data: dates.map((date) => ({ date, close: 1 })) })

    it('takes the price date from the last stored bar of this stock', () => {
        setupMock({}, bars('2026-12-23', '2026-12-24'))
        const { result } = renderHook(() => useStockAnalysis('2330.TW'))
        expect(result.current.priceDate).toBe('2026-12-24')
        expect(result.current.isPriceOld).toBe(false)
    })

    it('is old when a newer session has closed, although the scores were calculated today', () => {
        setupMock({ updated_at: '2026-12-24 14:30:00' }, bars('2026-12-23'))
        const { result } = renderHook(() => useStockAnalysis('2330.TW'))
        expect(result.current.isPriceOld).toBe(true)
    })

    it('is not old because of an old calculation time', () => {
        setupMock({ updated_at: '2026-12-20 09:30:00' }, bars('2026-12-24'))
        const { result } = renderHook(() => useStockAnalysis('2330.TW'))
        expect(result.current.isPriceOld).toBe(false)
    })

    it('does not judge without a price date', () => {
        setupMock({ updated_at: '2026-01-01 09:30:00' }, bars())
        const { result } = renderHook(() => useStockAnalysis('2330.TW'))
        expect(result.current.priceDate).toBeUndefined()
        expect(result.current.isPriceOld).toBe(false)
    })

    it('does not show the bars of the stock selected before', () => {
        setupMock({}, { ...bars('2026-12-22'), isPlaceholder: true, loading: true })
        const { result } = renderHook(() => useStockAnalysis('2330.TW'))
        expect(result.current.priceDate).toBeUndefined()
    })
})

describe('useStockAnalysis — disabled when ticker is null', () => {
    beforeEach(() => {
        mockUseCachedApi.mockReturnValue({
            data: makeStockDetail(),
            loading: false,
            error: null,
            refetch: vi.fn(),
        })
    })

    it('passes enabled=false to useCachedApi when ticker is null', () => {
        renderHook(() => useStockAnalysis(null))
        expect(mockUseCachedApi).toHaveBeenCalledWith(
            '',
            expect.objectContaining({ enabled: false }),
        )
    })
})
