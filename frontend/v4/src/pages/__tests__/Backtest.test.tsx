/** Backtest page (docs/specs/data-freshness-and-failures.md rules 16 and 19). */
import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { invalidateApiCache } from '../../lib/apiClient'
import Backtest from '../Backtest'

vi.mock('../../components/strategy/StrategyLab', () => ({ default: () => <div>strategy-lab</div> }))
vi.mock('../../components/charts/BacktestEquityChart', () => ({ default: () => <div>equity-chart</div> }))

const pick = {
    ticker: '2330', name: '台積電', entry_date: '2026-05-08T00:00:00', entry_price: 100, current_price: 110,
    ai_prob_at_entry: 0.6, actual_return: 0.1, net_return: 0.09, sniper_result: 'HOLD', max_gain: 12, max_drawdown: -3,
    exit_date: '2026-06-01',
}
const RESULT = {
    simulated_date: '2026-05-08',
    model_temporal_scope: 'as_of_model',
    top_picks: [pick],
    summary: {
        avg_return: 0.1, avg_net_return: 0.0912, win_rate: 1, net_win_rate: 1, sniper_hit_rate: 0, sniper_hits: 0,
        sniper_stops: 0, profit_factor: null, net_profit_factor: null, sharpe_ratio: null, worst_drawdown: -3, avg_max_drawdown: -3,
    },
}

let backtest: (url: string) => [body: unknown, status?: number]
let models: [body: unknown, status?: number]
let runs: string[]

const advance = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms))
const settle = () => advance(1)
const open = async () => {
    const view = render(<Backtest />)
    await settle()
    return view
}
// Not by role: that walk over the whole page takes about a second per call on a busy machine.
const holdingSlider = () => document.querySelectorAll('input[type="range"]')[5]

describe('Backtest', () => {
    beforeEach(() => {
        vi.useFakeTimers()
        invalidateApiCache('/api')
        runs = []
        models = [[]]
        backtest = () => [RESULT]
        vi.stubGlobal('fetch', vi.fn(async (url: string) => {
            if (url.startsWith('/api/backtest')) runs.push(url)
            const [body, status = 200] = url.startsWith('/api/backtest') ? backtest(url) : url === '/api/models' ? models : [{}]
            return { ok: status < 300, status, json: async () => body } as Response
        }))
    })
    afterEach(() => {
        vi.unstubAllGlobals()
        vi.useRealTimers()
    })

    it('shows the result, with dates without a time and a dash for what is undefined', async () => {
        await open()
        expect(screen.getAllByText('9.12%')).toHaveLength(1)
        expect(screen.getByText('2026-05-08')).toBeInTheDocument()
        // No HIT and no STOP: a hit rate does not exist.
        expect(screen.getByText(/狙擊命中率/).closest('.rounded-xl')).toHaveTextContent('—HIT 0 / STOP 0')
        expect(screen.queryByText('0.0%')).not.toBeInTheDocument()
    })

    it('starts one run about 600 ms after the last step of a slider', async () => {
        await open()
        fireEvent.click(screen.getByText('展開變更'))
        for (const days of [19, 18, 17, 16, 15]) {
            fireEvent.change(holdingSlider(), { target: { value: String(days) } })
            await advance(100)
        }
        expect(runs).toHaveLength(1)
        await advance(400)
        expect(runs).toHaveLength(1)
        await advance(200)
        expect(runs).toHaveLength(2)
        expect(runs[1]).toContain('holding_days=15')
    })

    it('mutes a result of other parameters and says so, until the new one is there', async () => {
        await open()
        expect(screen.queryByText(/參數已變更/)).not.toBeInTheDocument()
        fireEvent.click(screen.getByText('展開變更'))
        fireEvent.change(holdingSlider(), { target: { value: '5' } })
        expect(screen.getByText(/參數已變更/)).toHaveTextContent('以下仍是先前參數的結果')
        expect(screen.getByText('9.12%').closest('[aria-busy="true"]')).toHaveClass('opacity-40')
        await advance(700)
        expect(screen.queryByText(/參數已變更/)).not.toBeInTheDocument()
        expect(screen.getByText('9.12%').closest('[aria-busy="true"]')).toBeNull()
    })

    it('keeps the former result, muted, while the server calculates the new one', async () => {
        await open()
        let answer!: () => void
        const other = { ...RESULT, summary: { ...RESULT.summary, avg_net_return: 0.0123 } }
        vi.mocked(fetch).mockImplementation(() => new Promise((resolve) => {
            answer = () => resolve({ ok: true, status: 200, json: async () => other } as Response)
        }))
        fireEvent.click(screen.getByText('展開變更'))
        fireEvent.change(holdingSlider(), { target: { value: '5' } })
        await advance(700)  // the run has started
        expect(screen.getByText('執行中…')).toBeInTheDocument()
        expect(screen.getByText('9.12%').closest('[aria-busy="true"]')).toHaveClass('opacity-40')
        expect(screen.getByText(/參數已變更/)).toBeInTheDocument()

        answer()
        await settle()
        expect(screen.queryByText('9.12%')).not.toBeInTheDocument()
        expect(screen.getByText('1.23%').closest('[aria-busy="true"]')).toBeNull()
    })

    it('needs no new run when the parameters return to those of the result', async () => {
        await open()
        fireEvent.click(screen.getByText('展開變更'))
        fireEvent.change(holdingSlider(), { target: { value: '5' } })
        fireEvent.change(holdingSlider(), { target: { value: '20' } })
        expect(screen.queryByText(/參數已變更/)).not.toBeInTheDocument()
        await advance(2_000)
        expect(runs).toHaveLength(1)
    })

    it('runs at once when the button is pressed during the wait', async () => {
        await open()
        fireEvent.click(screen.getByText('展開變更'))
        fireEvent.change(holdingSlider(), { target: { value: '5' } })
        fireEvent.click(screen.getByText('執行回測'))
        await settle()
        expect(runs).toHaveLength(2)
        await advance(2_000)
        expect(runs).toHaveLength(2)
    })

    it('shows the reason instead of numbers, also when numbers were on screen before', async () => {
        await open()
        expect(screen.getByText('9.12%')).toBeInTheDocument()
        backtest = () => [{ error: '沒有訓練好的 AI 模型，無法回測。', error_code: 'no_model', summary: { avg_return: 0, win_rate: 0 } }]
        fireEvent.click(screen.getByText('展開變更'))
        fireEvent.change(holdingSlider(), { target: { value: '5' } })
        await advance(700)
        expect(screen.getByText('沒有訓練好的 AI 模型，無法回測。')).toBeInTheDocument()
        expect(screen.queryByText('9.12%')).not.toBeInTheDocument()
        expect(screen.queryByText('0.00%')).not.toBeInTheDocument()
        expect(screen.queryByText(/平均淨報酬/)).not.toBeInTheDocument()
    })

    it.each([[429, /太頻繁/], [500, /伺服器發生錯誤（500）/]])(
        'shows a message and a retry for a %i, and no numbers of other parameters',
        async (code, text) => {
            await open()
            backtest = () => [{}, code]
            fireEvent.click(screen.getByText('展開變更'))
            fireEvent.change(holdingSlider(), { target: { value: '5' } })
            await advance(700)
            expect(document.querySelector('[role="alert"]')).toHaveTextContent(text)
            expect(screen.queryByText('9.12%')).not.toBeInTheDocument()

            backtest = () => [RESULT]
            fireEvent.click(screen.getByText('重試'))
            await settle()
            expect(document.querySelector('[role="alert"]')).toBeNull()
            expect(screen.getByText('9.12%')).toBeInTheDocument()
        },
    )

    it('invents no model version when the list cannot be loaded', async () => {
        models = [{}, 500]
        await open()
        expect(screen.queryByText(/lite/)).not.toBeInTheDocument()
        expect(document.querySelector('select')).toHaveTextContent(/^最新模型$/)
        expect(screen.getByText(/模型清單載入失敗/)).toBeInTheDocument()
    })
})
