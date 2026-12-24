/** Radar page (docs/specs/data-freshness-and-failures.md rules 10 and 15): signals, dashes, empty filters. */
import { fireEvent, render, screen, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import Indicators from '../Indicators'

const mockUseCachedApi = vi.hoisted(() => vi.fn())
vi.mock('../../hooks/useCachedApi', () => ({ useCachedApi: mockUseCachedApi }))

const STOCK = {
    ticker: '2330', name: '台積電', price: 1000, change_percent: 1.2, rise_score: 75, ai_prob: null,
    trend: 30, momentum: 25, volatility: 20, signals: { squeeze: false, golden_cross: false, volume_spike: false },
}

const show = (stocks: unknown[]) => {
    mockUseCachedApi.mockImplementation((endpoint: unknown) => ({
        data: String(endpoint).includes('candidates') ? stocks : null,
        loading: false,
        error: null,
        isPlaceholder: false,
        refetch: vi.fn(),
    }))
    render(<Indicators />)
}
const row = (ticker: string) => within(screen.getByText(ticker, { exact: false, selector: 'td' }).closest('tr')!)

describe('Indicators', () => {
    beforeEach(() => mockUseCachedApi.mockReset())

    it('shows all stored signals with the shared labels', () => {
        show([{ ...STOCK, signals: { squeeze: true, golden_cross: true, volume_spike: true } }])
        for (const label of ['低波壓縮', 'KD 偏多', '爆量']) expect(row('2330').getByText(label)).toBeInTheDocument()
    })

    it('tells "no signal", "no indicators" and "not reported" apart', () => {
        show([
            STOCK,
            { ...STOCK, ticker: '1101', signals: null },
            { ...STOCK, ticker: '1301', signals: undefined },
        ])
        expect(row('2330').getByText('無訊號')).toBeInTheDocument()
        expect(row('1101').getByText('資料不足')).toBeInTheDocument()
        expect(row('1301').getByText('—')).toBeInTheDocument()
    })

    it('shows dashes for unknown numbers, never 0', () => {
        show([{ ...STOCK, price: null, change_percent: null, rise_score: null, trend: null, momentum: null, volatility: null }])
        expect(row('2330').getAllByText('—')).toHaveLength(6)
        expect(screen.queryByText(/0\.0/)).not.toBeInTheDocument()
    })

    it('explains an empty filter result', () => {
        show([STOCK])
        fireEvent.click(screen.getByText('高評分'))
        expect(screen.getByText('目前沒有評分高於 80 的股票。')).toBeInTheDocument()
        expect(screen.queryByRole('table')).not.toBeInTheDocument()
        fireEvent.click(screen.getByText('高AI機率'))
        expect(screen.getByText('目前沒有任何股票有 AI 機率，所以無法用它篩選。')).toBeInTheDocument()
    })

    it('names the AI limit when there are AI numbers, but none is high enough', () => {
        show([{ ...STOCK, ai_prob: 41 }])
        fireEvent.click(screen.getByText('高AI機率'))
        expect(screen.getByText('目前沒有 AI 機率達 60% 的股票。')).toBeInTheDocument()
    })

    it('explains an empty list', () => {
        show([])
        expect(screen.getByText(/目前沒有候選標的/)).toBeInTheDocument()
    })
})
