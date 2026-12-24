import { describe, expect, it } from 'vitest'
import {
    alignPrices,
    describeArrangement,
    describeVolume,
    directionColor,
    formatPercent,
    formatPosition,
    formatPrice,
    formatSignedPercent,
    levelDate,
    levelName,
    missingText,
    noLevelText,
} from '../keyLevels'
import type { KeyLevelsData, PriceRange } from '../keyLevels'

const down = (price: string, name: string) => `均線不變時，收盤跌到 ${price}（${name}），就會改變目前的排列。`
const up = (price: string, name: string) => `均線不變時，收盤漲到 ${price}（${name}），就會改變目前的排列。`

describe('describeArrangement', () => {
    // close, 20-day average, 60-day average: every order, equality included.
    it.each([
        [120, 110, 100, '收盤在月線與季線之上，且月線高於季線。', down('110', '月線')],
        [120, 100, 110, '收盤在月線與季線之上，但月線低於季線。', down('110', '季線')],
        [120, 100, 100, '收盤在月線與季線之上，且月線與季線相同。', down('100', '月線與季線')],
        [90, 100, 110, '收盤在月線與季線之下，且月線低於季線。', up('100', '月線')],
        [90, 110, 100, '收盤在月線與季線之下，但月線高於季線。', up('100', '季線')],
        [90, 100, 100, '收盤在月線與季線之下，且月線與季線相同。', up('100', '月線與季線')],
        [105, 110, 100, '收盤介於兩條均線之間：低於月線、高於季線。', '均線不變時，收盤漲到月線或跌到季線，就會改變目前的排列。'],
        [105, 100, 110, '收盤介於兩條均線之間：低於季線、高於月線。', '均線不變時，收盤漲到季線或跌到月線，就會改變目前的排列。'],
        [100, 100, 90, '收盤與月線相同，高於季線。', null],
        [100, 100, 110, '收盤與月線相同，低於季線。', null],
        [100, 90, 100, '收盤與季線相同，高於月線。', null],
        [100, 110, 100, '收盤與季線相同，低於月線。', null],
        [100, 100, 100, '收盤、月線與季線都相同。', null],
    ])('close %d, 月線 %d, 季線 %d', (close, ma20, ma60, statement, change) => {
        expect(describeArrangement(close, ma20, ma60)).toEqual({ statement, change })
    })

    it('says nothing about an average that is missing', () => {
        expect(describeArrangement(120, 100, null)).toEqual({ statement: '收盤在月線之上。', change: down('100', '月線') })
        expect(describeArrangement(90, 100, null)).toEqual({ statement: '收盤在月線之下。', change: up('100', '月線') })
        expect(describeArrangement(100, 100, null)).toEqual({ statement: '收盤與月線相同。', change: null })
        expect(describeArrangement(120, null, 100)).toEqual({ statement: '收盤在季線之上。', change: down('100', '季線') })
        expect(describeArrangement(120, null, null)).toBeNull()
    })

    it('names a price exactly when the statement ends at one single price', () => {
        const averages: (number | null)[] = [95, 100, 105, null]
        const closes = Array.from({ length: 81 }, (_, i) => 80 + i / 2) // 80 to 120 in steps of 0.5
        for (const ma20 of averages) {
            for (const ma60 of averages) {
                if (ma20 === null && ma60 === null) continue
                const statementAt = (close: number) => describeArrangement(close, ma20, ma60)!.statement
                for (const close of closes) {
                    const { statement, change } = describeArrangement(close, ma20, ma60)!
                    const holds = closes.filter((c) => statementAt(c) === statement)
                    const falls = closes.filter((c) => c < close && statementAt(c) !== statement)
                    const rises = closes.filter((c) => c > close && statementAt(c) !== statement)
                    const where = `close ${close}, ma20 ${ma20}, ma60 ${ma60}`

                    if (holds.length === 1 || (falls.length > 0 && rises.length > 0)) {
                        expect(change ?? '', where).not.toMatch(/\d/)
                    } else if (falls.length > 0) {
                        expect(change, where).toContain(`跌到 ${Math.max(...falls)}（`)
                    } else {
                        expect(change, where).toContain(`漲到 ${Math.min(...rises)}（`)
                    }
                }
            }
        }
    })
})

describe('number formats', () => {
    it('writes prices with separators and at most two decimals', () => {
        expect([1050, 1008.5, 2329.67, 19.1, 0.4].map(formatPrice)).toEqual(['1,050', '1,008.5', '2,329.67', '19.1', '0.4'])
    })

    it('pads a column of prices so that the decimal points line up', () => {
        expect(alignPrices([1050, 985.25, 19.1])).toEqual(['1,050\u00a0\u00a0\u00a0', '985.25', '19.1\u00a0'])
        expect(alignPrices([1050, 985])).toEqual(['1,050', '985'])
    })

    it('signs percents with + and −, and zero with neither', () => {
        expect([4.1667, -2.2817, 0, 12].map(formatSignedPercent)).toEqual(['+4.2%', '−2.3%', '0%', '+12.0%'])
    })

    it('does not write a real difference as zero', () => {
        expect(formatSignedPercent(0.0412)).toBe('+0.04%')
        expect(formatSignedPercent(-0.0412)).toBe('−0.04%')
        expect(formatSignedPercent(-0.0004)).toBe('0%')
        expect(formatPercent(3.4482)).toBe('3.4%')
    })

    it('keeps 0% and 100% for a close at the low and at the high', () => {
        expect([0, 0.2, 71.6216, 99.7, 100].map(formatPosition)).toEqual(['0%', '1%', '72%', '99%', '100%'])
    })

    it('colours rising red and falling green', () => {
        expect([1.2, -1.2, 0].map(directionColor)).toEqual(['text-red-500', 'text-sniper-green', 'text-dark-muted'])
    })
})

describe('describeVolume', () => {
    it('states the ratio and calls it 爆量 only above 1.5', () => {
        expect(describeVolume(1.2966804979)).toBe('20 日均量的 1.3 倍')
        expect(describeVolume(1.5)).toBe('20 日均量的 1.5 倍')
        expect(describeVolume(1.504)).toBe('20 日均量的 1.5 倍 · 爆量')
        expect(describeVolume(3.751)).toBe('20 日均量的 3.75 倍 · 爆量')
    })

    it('keeps no volume and hardly any volume apart', () => {
        expect(describeVolume(0)).toBe('當天沒有成交量')
        expect(describeVolume(0.004)).toBe('不到 20 日均量的 0.01 倍')
    })
})

const range = (window: number, high: number | null, low: number | null): PriceRange => ({
    window,
    high,
    low,
    high_date: high === null ? null : `2026-06-${window === 240 ? 24 : window === 60 ? 6 : 2}`,
    low_date: low === null ? null : '2026-01-05',
    position_pct: null,
})

describe('levels', () => {
    it('names them, the 240-day range as the past year', () => {
        expect(levelName({ kind: 'ma', window: 20 })).toBe('月線')
        expect(levelName({ kind: 'ma', window: 60 })).toBe('季線')
        expect(levelName({ kind: 'ma', window: 240 })).toBe('年線')
        expect(levelName({ kind: 'high', window: 60 })).toBe('近 60 日高點')
        expect(levelName({ kind: 'low', window: 240 })).toBe('近一年低點')
    })

    it('dates a high or low, not an average', () => {
        const ranges = [range(20, 110, 90), range(240, 120, 80)]
        expect(levelDate({ kind: 'high', window: 240, price: 120, distance_pct: 5 }, ranges)).toBe('2026-06-24')
        expect(levelDate({ kind: 'low', window: 20, price: 90, distance_pct: -5 }, ranges)).toBe('2026-01-05')
        expect(levelDate({ kind: 'ma', window: 20, price: 100, distance_pct: 0 }, ranges)).toBeNull()
    })

    it('explains a side without a level by the longest range that is stored', () => {
        const data = (ranges: PriceRange[]) => ({ ranges }) as KeyLevelsData
        const year = data([range(20, 110, 90), range(60, 110, 90), range(240, 110, 80)])
        const quarter = data([range(20, 110, 90), range(60, 110, 85), range(240, null, null)])
        const nothing = data([range(20, null, null), range(60, null, null), range(240, null, null)])
        const flat = data([range(20, 100, 100), range(60, 100, 100), range(240, 100, 100)])

        expect(noLevelText('above', year)).toBe('沒有，收盤就是近一年最高價')
        expect(noLevelText('below', year)).toBe('沒有，收盤就是近一年最低價')
        expect(noLevelText('above', quarter)).toBe('沒有，收盤就是近 60 日最高價')
        expect(noLevelText('above', flat)).toBe('沒有，近一年價格沒有變動')
        expect(noLevelText('above', nothing)).toBeNull()
    })

    it('says how many days are needed and how many are stored', () => {
        expect(missingText(240, 180).replace(/\u00a0/g, ' ')).toBe('資料不足，需 240 日，現有 180 日')
    })
})
