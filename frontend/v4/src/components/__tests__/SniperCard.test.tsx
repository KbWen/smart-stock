/** The detail card shows only numbers of the selected stock, also when its requests fail. */
import { render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { invalidateApiCache } from '../../lib/apiClient'
import type { KeyLevelsData } from '../../lib/keyLevels'
import SniperCard from '../SniperCard'

vi.mock('../charts/PriceSignalChart', async (original) => {
    const Real = (await original<typeof import('../charts/PriceSignalChart')>()).default
    // recharts draws nothing in jsdom, so list the closes that the chart got.
    return {
        default: (props: React.ComponentProps<typeof Real>) => (
            <div>
                <Real {...props} />
                closes: {props.history.data?.map((d) => d.close).join(',')}
            </div>
        ),
    }
})

const DETAIL = {
    ticker: '2330', name: '台積電', price: 1234.5, ai_probability: null, analyst_summary: '台積電摘要',
    rise_score_breakdown: { total: 77.7, trend: 33.3, momentum: 22.2, volatility: 11.1 },
    signals: { squeeze: true, golden_cross: false, volume_spike: false }, updated_at: '2026-12-24 07:27:33',
}
const BARS = [{ date: '2026-12-23', close: 1230, is_squeeze: false, golden_cross: false, volume_spike: false }]
const LEVELS: KeyLevelsData = {
    ticker: '2330', as_of: '2026-12-23', close: 1230, bars: 300,
    moving_averages: [20, 60, 240].map((window) => ({ window, value: 1111.25, distance_pct: 10.7 })),
    ranges: [20, 60, 240].map((window) => ({
        window, high: 1300, high_date: '2026-12-01', low: 1000, low_date: '2026-02-02', position_pct: 76.7,
    })),
    nearest_above: { kind: 'high', window: 240, price: 1300, distance_pct: 5.7 },
    nearest_below: { kind: 'ma', window: 20, price: 1111.25, distance_pct: -9.7 },
    daily_move: { window: 14, atr: 21.5, atr_pct: 1.7 },
    returns: [5, 20, 60].map((days) => ({ days, pct: 1.2 })),
    volume: { last: 100, avg_20: 100, ratio: 1 },
}
const OLD_VALUES = /1,111\.25|1,300|1234\.5|77\.7|33\.3|22\.2|11\.1|1230|2026-12-2|台積電|低波壓縮/

describe('SniperCard — another stock is selected', () => {
    let failing: string
    beforeEach(() => {
        failing = '/2317'
        vi.stubGlobal('fetch', vi.fn(async (url: string) => {
            const ok = !url.includes(failing)
            const body = url.endsWith('/history') ? BARS : url.endsWith('/key-levels') ? LEVELS : DETAIL
            return { ok, status: ok ? 200 : 500, json: async () => body } as Response
        }))
    })
    afterEach(() => {
        vi.unstubAllGlobals()
        invalidateApiCache('/api')
    })

    it('shows no number of the former stock while loading and after the requests failed', async () => {
        const { container, rerender } = render(<SniperCard ticker="2330" />)
        expect(await screen.findByText('台積電摘要')).toBeInTheDocument()
        expect(container).toHaveTextContent('closes: 1230')
        expect(await screen.findAllByText('1,111.25')).not.toHaveLength(0)

        rerender(<SniperCard ticker="2317" />)
        expect(container).toHaveTextContent('正在載入 2317 的資料')
        expect(container.textContent).not.toMatch(OLD_VALUES)

        expect(await screen.findByText('資料載入失敗')).toBeInTheDocument()
        expect(container.textContent).not.toMatch(OLD_VALUES)
    })

    it('shows no chart and no price date of the former stock when only the history fails', async () => {
        const { container, rerender } = render(<SniperCard ticker="2330" />)
        await screen.findByText('台積電摘要')
        failing = '/2317/history'
        rerender(<SniperCard ticker="2317" />)
        expect(await screen.findByText(/歷史走勢載入失敗/)).toBeInTheDocument()
        expect(container).not.toHaveTextContent('1230')
        expect(screen.getByText('股價日期 —')).toBeInTheDocument()
    })
})
