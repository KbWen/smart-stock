/**
 * PriceSignalChart — unit tests for rendering, empty state, and loading state.
 * Spec: .agentcortex/specs/visual-upgrade-phase1.md — AC3, AC5
 *
 * Mock strategy: mock recharts (avoids ResizeObserver/canvas jsdom issues)
 *                + a history object as useStockHistory returns it.
 */
import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import PriceSignalChart from '../charts/PriceSignalChart'

// ─── Mock recharts ────────────────────────────────────────────────────────────
vi.mock('recharts', () => {
    const MockResponsiveContainer = ({ children }: { children: React.ReactNode }) =>
        <div data-testid="responsive-container">{children}</div>
    const MockComposedChart = ({ children }: { children: React.ReactNode }) =>
        <div data-testid="composed-chart">{children}</div>
    const noop = () => null
    return {
        ResponsiveContainer: MockResponsiveContainer,
        ComposedChart: MockComposedChart,
        Line: noop,
        ReferenceDot: noop,
        XAxis: noop,
        YAxis: noop,
        CartesianGrid: noop,
        Tooltip: noop,
    }
})

import React from 'react'
import type { StockHistory } from '../../hooks/useStockHistory'
import type { ApiError } from '../../lib/apiClient'

// ─── Fixtures ────────────────────────────────────────────────────────────────
const MOCK_HISTORY = [
    { date: '2026-01-01', close: 100.0, is_squeeze: false, golden_cross: false, volume_spike: false },
    { date: '2026-01-02', close: 101.0, is_squeeze: true,  golden_cross: false, volume_spike: false },
    { date: '2026-01-03', close: 102.0, is_squeeze: false, golden_cross: true,  volume_spike: false },
    { date: '2026-01-04', close: 103.0, is_squeeze: false, golden_cross: false, volume_spike: true  },
]

const history = (overrides: Partial<StockHistory> = {}): StockHistory => ({
    data: [],
    loading: false,
    isPlaceholder: false,
    error: null,
    refetch: vi.fn(() => Promise.resolve()),
    ...overrides,
})

const httpError = (status?: number): ApiError => Object.assign(new Error('x'), { status })

describe('PriceSignalChart', () => {
    it('renders chart with data', () => {
        render(<PriceSignalChart ticker="2330" history={history({ data: MOCK_HISTORY })} />)
        expect(screen.getByText('收盤走勢（近 4 個交易日）')).toBeDefined()
        expect(screen.getByText('⚡ 低波壓縮')).toBeDefined()
        expect(screen.getByText('✦ KD 偏多')).toBeDefined()
        expect(screen.getByText('▲ 爆量')).toBeDefined()
    })

    it('renders empty state when data is empty', () => {
        render(<PriceSignalChart ticker="2330" history={history()} />)
        expect(screen.getByText('目前無歷史資料')).toBeDefined()
    })

    it('renders skeleton when loading', () => {
        const { container } = render(
            <PriceSignalChart ticker="2330" history={history({ loading: true, isPlaceholder: true })} />,
        )
        const skeleton = container.querySelector('.animate-pulse')
        expect(skeleton).not.toBeNull()
    })

    it('renders nothing when ticker is null', () => {
        const { container } = render(<PriceSignalChart ticker={null} history={history()} />)
        expect(container.firstChild).toBeNull()
    })

    it.each([[500], [undefined]])('calls a failed request (%s) a failure, and retries it', (status) => {
        const failed = history({ error: httpError(status), isPlaceholder: true })
        render(<PriceSignalChart ticker="2330" history={failed} />)
        expect(screen.getByRole('alert')).toHaveTextContent('歷史走勢載入失敗')
        expect(screen.queryByText('目前無歷史資料')).toBeNull()
        fireEvent.click(screen.getByText('重試'))
        expect(failed.refetch).toHaveBeenCalledTimes(1)
    })

    it('calls a 404 an absence: the server has no prices for this stock', () => {
        render(<PriceSignalChart ticker="2330" history={history({ error: httpError(404), isPlaceholder: true })} />)
        expect(screen.getByText('目前無歷史資料')).toBeDefined()
        expect(screen.queryByRole('alert')).toBeNull()
    })

    it('keeps the earlier chart when a reload fails, and says so', () => {
        render(<PriceSignalChart ticker="2330" history={history({ data: MOCK_HISTORY, error: httpError(500) })} />)
        expect(screen.getByTestId('composed-chart')).toBeDefined()
        expect(screen.getByRole('alert')).toHaveTextContent('圖上是先前的資料')
    })
})
