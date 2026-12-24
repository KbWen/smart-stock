/**
 * Key levels panel: its states and its wording. Spec: docs/specs/key-levels.md.
 * Only fetch is replaced, so the shared hook and cache take part.
 */
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import KeyLevels from '../KeyLevels'
import SniperCard from '../../SniperCard'
import { invalidateApiCache } from '../../../lib/apiClient'
import { describeArrangement } from '../../../lib/keyLevels'
import type { KeyLevelsData } from '../../../lib/keyLevels'

vi.mock('../../charts/PriceSignalChart', () => ({ default: () => <div data-testid="price-chart" /> }))

const FULL: KeyLevelsData = {
    ticker: '2330',
    as_of: '2026-06-18',
    close: 1008,
    bars: 360,
    moving_averages: [
        { window: 20, value: 985.25, distance_pct: 2.3091 },
        { window: 60, value: 941.2, distance_pct: 7.0973 },
        { window: 240, value: 1008, distance_pct: 0 },
    ],
    ranges: [
        { window: 20, high: 1050, high_date: '2026-05-28', low: 940, low_date: '2026-06-01', position_pct: 61.8182 },
        { window: 60, high: 1050, high_date: '2026-05-28', low: 902, low_date: '2026-04-09', position_pct: 71.6216 },
        { window: 240, high: 1100, high_date: '2025-11-03', low: 780, low_date: '2025-08-12', position_pct: 71.25 },
    ],
    nearest_above: { kind: 'high', window: 60, price: 1050, distance_pct: 4.1667 },
    nearest_below: { kind: 'ma', window: 20, price: 985.25, distance_pct: -2.2569 },
    daily_move: { window: 14, atr: 21.5, atr_pct: 2.1329 },
    returns: [{ days: 5, pct: 1.2 }, { days: 20, pct: -3.4 }, { days: 60, pct: 0 }],
    volume: { last: 31250000, avg_20: 24100000, ratio: 1.2966804979253113 },
}

const missingAverage = (window: number) => ({ window, value: null, distance_pct: null })
const missingRange = (window: number) => ({
    window, high: null, high_date: null, low: null, low_date: null, position_pct: null,
})

const SHORT: KeyLevelsData = {
    ...FULL,
    bars: 12,
    moving_averages: [20, 60, 240].map(missingAverage),
    ranges: [20, 60, 240].map(missingRange),
    nearest_above: null,
    nearest_below: null,
    daily_move: null,
    returns: [{ days: 5, pct: 1.2 }, { days: 20, pct: null }, { days: 60, pct: null }],
    volume: null,
}

const YEAR_HIGH: KeyLevelsData = {
    ...FULL,
    close: 1100,
    ranges: FULL.ranges.map((r) => ({ ...r, high: 1100, high_date: '2026-06-18', position_pct: 100 })),
    nearest_above: null,
}

const YEAR_LOW: KeyLevelsData = {
    ...FULL,
    close: 780,
    ranges: FULL.ranges.map((r) => ({ ...r, low: 780, low_date: '2026-06-18', position_pct: 0 })),
    nearest_below: null,
    volume: { last: 0, avg_20: 24100000, ratio: 0 },
}

const FLAT: KeyLevelsData = {
    ...FULL,
    moving_averages: [20, 60, 240].map((window) => ({ window, value: 1008, distance_pct: 0 })),
    ranges: [20, 60, 240].map((window) => ({
        window, high: 1008, high_date: '2026-06-18', low: 1008, low_date: '2026-06-18', position_pct: null,
    })),
    nearest_above: null,
    nearest_below: null,
    daily_move: { window: 14, atr: 0, atr_pct: 0 },
    volume: null,
}

type Answer = unknown | (() => Promise<unknown>)
let answers: Record<string, Answer>
const fetchMock = vi.fn()

const url = (ticker: string) => `/api/v4/stock/${ticker}/key-levels`
const ok = (body: unknown) => ({ ok: true, json: () => Promise.resolve(body) })
const failed = { ok: false, json: () => Promise.resolve({}) }

/** Text without the non-breaking spaces that hold numbers and units together. */
const textOf = (element: Element) => (element.textContent ?? '').replace(/\u00a0/g, ' ')
const panel = () => screen.findByRole('region', { name: '價位重點' })
const cell = (section: HTMLElement, label: string) => within(section).getByText(label).parentElement!

beforeEach(() => {
    invalidateApiCache('/api')
    answers = {}
    fetchMock.mockReset()
    fetchMock.mockImplementation((endpoint: string) => {
        const answer = answers[endpoint]
        if (typeof answer === 'function') return answer()
        return Promise.resolve(answer === undefined ? failed : ok(answer))
    })
    vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
})

describe('KeyLevels', () => {
    it('answers where the price stands, the levels, the usual move and the volume', async () => {
        answers[url('2330')] = FULL
        render(<KeyLevels ticker="2330" />)

        const section = await panel()
        expect(section).toHaveTextContent('截至 2026-06-18')
        expect(section).toHaveTextContent('收盤在月線與季線之上，且月線高於季線。')
        expect(section).toHaveTextContent('均線不變時，收盤跌到 985.25（月線），就會改變目前的排列。')

        const rows = within(section).getAllByRole('row').map((row) => textOf(row).replace(/ +/g, ' '))
        expect(rows).toEqual([
            '上方最近1,050 近 60 日高點2026-05-28+4.2%',
            '收盤價1,008 ',
            '下方最近985.25月線−2.3%',
        ])

        expect(cell(section, '月線 20 日')).toHaveTextContent('985.25+2.3%')
        expect(cell(section, '年線 240 日')).toHaveTextContent('1,0080%')
        expect(section).toHaveTextContent('約 21.5 元 · 2.1%')
        expect(section).toHaveTextContent('一張（1,000 股）約 21,500 元')
        expect(section).toHaveTextContent('20 日均量的 1.3 倍')
        expect(section).not.toHaveTextContent('爆量')
        expect(section).not.toHaveTextContent('資料不足')
        expect(section).toHaveTextContent('股價可能突破或跌破')
        expect(section).toHaveTextContent('除權息缺口')
    })

    it('gives the position bar a text equivalent', async () => {
        answers[url('2330')] = FULL
        render(<KeyLevels ticker="2330" />)

        const bar = within(await panel()).getByRole('img')
        expect(bar).toHaveAccessibleName(
            '近一年位置 71%：最低 780（2025-08-12），最高 1,100（2025-11-03），收盤 1,008',
        )
    })

    it('shows rising in red, falling in green and no change muted', async () => {
        answers[url('2330')] = FULL
        render(<KeyLevels ticker="2330" />)
        await panel()

        expect(screen.getByText('+1.2%')).toHaveClass('text-red-500')
        expect(screen.getByText('−3.4%')).toHaveClass('text-sniper-green')
        expect(within(cell(screen.getByRole('region'), '近 60 日')).getByText('0%')).toHaveClass('text-dark-muted')
    })

    it('says for every missing value how many days it needs and how many are stored', async () => {
        answers[url('2330')] = SHORT
        render(<KeyLevels ticker="2330" />)

        const section = await panel()
        expect(section).toHaveTextContent('無法比較收盤價與均線。')
        const missing = (needed: number) => `資料不足，需 ${needed} 日，現有 12 日`
        for (const [label, needed] of [
            ['上方最近', 20], ['下方最近', 20], ['平均每日波動', 14], ['最近一日成交量', 20], ['近一年位置', 240],
            ['月線 20 日', 20], ['季線 60 日', 60], ['年線 240 日', 240], ['近 20 日', 21], ['近 60 日', 61],
        ] as const) {
            expect(textOf(cell(section, label)), label).toBe(`${label}${missing(needed)}`)
        }
        expect(cell(section, '近 5 日')).toHaveTextContent('+1.2%')
        expect(section).toHaveTextContent('1,008')
        expect(within(section).queryByRole('img')).toBeNull()
        expect(section).not.toHaveTextContent('月線之')
    })

    it('says when no level lies above or below', async () => {
        answers[url('2330')] = YEAR_HIGH
        answers[url('2317')] = { ...YEAR_LOW, ticker: '2317' }
        const { unmount } = render(<KeyLevels ticker="2330" />)
        let section = await panel()
        expect(cell(section, '上方最近')).toHaveTextContent('上方最近沒有，收盤就是近一年最高價')
        expect(cell(section, '下方最近')).toHaveTextContent('月線')
        expect(section).toHaveTextContent('100%')
        unmount()

        render(<KeyLevels ticker="2317" />)
        section = await panel()
        expect(cell(section, '下方最近')).toHaveTextContent('下方最近沒有，收盤就是近一年最低價')
        expect(cell(section, '最近一日成交量')).toHaveTextContent('當天沒有成交量')
    })

    it('calls a price that never moved unchanged, not a high', async () => {
        answers[url('2330')] = FLAT
        render(<KeyLevels ticker="2330" />)

        const section = await panel()
        expect(cell(section, '上方最近')).toHaveTextContent('沒有，近一年價格沒有變動')
        expect(cell(section, '近一年位置')).toHaveTextContent('近一年價格沒有變動')
        expect(cell(section, '平均每日波動')).toHaveTextContent('近 14 日沒有波動')
        expect(cell(section, '最近一日成交量')).toHaveTextContent('近 20 日沒有可比較的成交量')
        expect(section).not.toHaveTextContent('資料不足')
    })

    it('holds the place while it loads', () => {
        answers[url('2330')] = () => new Promise(() => {})
        const { container } = render(<KeyLevels ticker="2330" />)
        expect(container.querySelector('.animate-pulse')).not.toBeNull()
    })

    it('shows a failure and recovers with 重試', async () => {
        render(<KeyLevels ticker="2330" />)
        expect(await screen.findByText('價位重點載入失敗')).toBeInTheDocument()

        answers[url('2330')] = FULL
        fireEvent.click(screen.getByRole('button', { name: '重試' }))
        expect(await panel()).toHaveTextContent('截至 2026-06-18')
        expect(screen.queryByText('價位重點載入失敗')).toBeNull()
    })

    it('never shows the numbers of the previous stock under the next one', async () => {
        answers[url('2330')] = FULL
        let fail = () => {}
        answers[url('2317')] = () => new Promise((resolve) => { fail = () => resolve(failed) })
        const { rerender, container } = render(<KeyLevels ticker="2330" />)
        await panel()

        rerender(<KeyLevels ticker="2317" />)
        expect(screen.queryByRole('region')).toBeNull()
        expect(container.querySelector('.animate-pulse')).not.toBeNull()

        await act(async () => { fail() })
        expect(await screen.findByText('價位重點載入失敗')).toBeInTheDocument()
        expect(container).not.toHaveTextContent('1,008')
    })

    it('marks numbers it could not refresh as earlier ones', async () => {
        answers[url('2330')] = FULL
        const { unmount } = render(<KeyLevels ticker="2330" />)
        await panel()
        unmount()

        const later = Date.now() + 61_000
        vi.spyOn(Date, 'now').mockReturnValue(later)
        delete answers[url('2330')]
        render(<KeyLevels ticker="2330" />)
        expect(await screen.findByText('更新失敗，以下是先前載入的資料。')).toBeInTheDocument()
        expect(await panel()).toHaveTextContent('1,008')
        expect(screen.getByRole('button', { name: '重試' })).toBeInTheDocument()
    })

    it('uses none of the words of advice in any state', async () => {
        const forbidden = /買進|賣出|停損|目標價|支撐|壓力/
        const states = { FULL, SHORT, YEAR_HIGH, YEAR_LOW, FLAT }
        for (const [name, data] of Object.entries(states)) {
            answers[url(name)] = { ...data, ticker: name }
            const { container, unmount } = render(<KeyLevels ticker={name} />)
            await panel()
            // innerHTML holds the labels for screen readers as well.
            expect(container.innerHTML, name).not.toMatch(forbidden)
            unmount()
        }
        const { container } = render(<KeyLevels ticker="ERROR" />)
        await screen.findByText('價位重點載入失敗')
        expect(container.innerHTML).not.toMatch(forbidden)

        for (const close of [90, 100, 105, 110, 120]) {
            for (const ma20 of [100, 110, null]) {
                for (const ma60 of [100, 110, null]) {
                    expect(JSON.stringify(describeArrangement(close, ma20, ma60))).not.toMatch(forbidden)
                }
            }
        }
    })
})

describe('KeyLevels in the detail card', () => {
    const DETAIL = {
        ticker: '2330',
        name: '台積電',
        price: 1008,
        rise_score_breakdown: { total: 60, trend: 40, momentum: 20, volatility: 0 },
        ai_probability: null,
        analyst_summary: '動能摘要',
        signals: { squeeze: false, golden_cross: false, volume_spike: false },
    }

    it('sits between the score and the price chart', async () => {
        answers['/api/v4/stock/2330'] = DETAIL
        answers[url('2330')] = FULL
        render(<SniperCard ticker="2330" />)

        const section = await panel()
        const follows = (a: Element, b: Element) =>
            Boolean(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING)
        expect(follows(screen.getByText('技術總分'), section)).toBe(true)
        expect(follows(section, screen.getByTestId('price-chart'))).toBe(true)
    })

    it('leaves the rest of the card alone when it fails', async () => {
        answers['/api/v4/stock/2330'] = DETAIL
        render(<SniperCard ticker="2330" />)

        await waitFor(() => expect(screen.getByText('價位重點載入失敗')).toBeInTheDocument())
        expect(screen.getByText('技術總分')).toBeInTheDocument()
        expect(screen.getByTestId('price-chart')).toBeInTheDocument()
        expect(screen.getByText('動能摘要')).toBeInTheDocument()
    })

    it('loads again together with the rest of the card', async () => {
        answers['/api/v4/stock/2330'] = DETAIL
        answers['/api/v4/stock/2330/history'] = [
            { date: '2026-06-18', close: 1008, is_squeeze: false, golden_cross: false, volume_spike: false },
        ]
        answers[url('2330')] = FULL
        render(<SniperCard ticker="2330" />)
        expect(await panel()).toHaveTextContent('截至 2026-06-18')

        answers[url('2330')] = { ...FULL, as_of: '2026-06-19' }
        fireEvent.click(screen.getByRole('button', { name: /重新載入/ }))
        await waitFor(() => expect(screen.getByText('截至 2026-06-19')).toBeInTheDocument())
    })
})
