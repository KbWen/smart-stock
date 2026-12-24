/**
 * Key levels (價位重點): the shape of the API answer, and every word and number format of the panel that
 * depends on it. Rules: docs/specs/key-levels.md. Texts state where the price stands and give no advice.
 */

export interface MovingAverage {
    window: number
    value: number | null
    distance_pct: number | null
}

export interface PriceRange {
    window: number
    high: number | null
    high_date: string | null
    low: number | null
    low_date: string | null
    position_pct: number | null
}

export interface NearestLevel {
    kind: 'ma' | 'high' | 'low'
    window: number
    price: number
    distance_pct: number
}

export interface KeyLevelsData {
    ticker: string
    as_of: string
    close: number
    bars: number
    moving_averages: MovingAverage[]
    ranges: PriceRange[]
    nearest_above: NearestLevel | null
    nearest_below: NearestLevel | null
    daily_move: { window: number; atr: number; atr_pct: number } | null
    returns: { days: number; pct: number | null }[]
    volume: { last: number; avg_20: number; ratio: number } | null
}

export const SHARES_PER_LOT = 1000
export const YEAR_WINDOW = 240
export const VOLUME_WINDOW = 20
export const DAILY_MOVE_WINDOW = 14
const VOLUME_SPIKE_RATIO = 1.5 // the 爆量 signal: v4_stock_detail_service.py

const AVERAGE_NAMES: Record<number, string> = { 20: '月線', 60: '季線', 240: '年線' }

const numberFormat = new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 })

export function formatPrice(value: number): string {
    return numberFormat.format(value)
}

/** Prices for a right-aligned mono column: padded with spaces so that the decimal points line up. */
export function alignPrices(values: number[]): string[] {
    const texts = values.map(formatPrice)
    const fractionLength = (text: string) => (text.includes('.') ? text.length - text.indexOf('.') : 0)
    const longest = Math.max(0, ...texts.map(fractionLength))
    return texts.map((text) => text + '\u00a0'.repeat(longest - fractionLength(text)))
}

/** One decimal, or two where one would turn a real difference into 0.0. */
export function formatPercent(value: number): string {
    const size = Math.abs(value)
    const oneDecimal = size.toFixed(1)
    if (oneDecimal !== '0.0') return `${oneDecimal}%`
    const twoDecimals = size.toFixed(2)
    return twoDecimals === '0.00' ? '0%' : `${twoDecimals}%`
}

export function formatSignedPercent(value: number): string {
    const text = formatPercent(value)
    if (text === '0%') return text
    return `${value > 0 ? '+' : '−'}${text}`
}

/** 0% and 100% are kept for a close that really is at the low or the high. */
export function formatPosition(value: number): string {
    if (value <= 0) return '0%'
    if (value >= 100) return '100%'
    return `${Math.min(99, Math.max(1, Math.round(value)))}%`
}

export function averageName(window: number): string {
    return AVERAGE_NAMES[window] ?? `${window} 日均線`
}

function periodName(window: number): string {
    return window === YEAR_WINDOW ? '近一年' : `近 ${window} 日`
}

export function levelName(level: Pick<NearestLevel, 'kind' | 'window'>): string {
    if (level.kind === 'ma') return averageName(level.window)
    return `${periodName(level.window)}${level.kind === 'high' ? '高點' : '低點'}`
}

/** The day a past high or low was traded; an average has none. */
export function levelDate(level: NearestLevel, ranges: PriceRange[]): string | null {
    if (level.kind === 'ma') return null
    const range = ranges.find((r) => r.window === level.window)
    return (level.kind === 'high' ? range?.high_date : range?.low_date) ?? null
}

export function missingText(needed: number, stored: number): string {
    return `資料不足，需\u00a0${needed}\u00a0日，現有\u00a0${stored}\u00a0日`
}

/** Why a side has no level. null: too few days for any level, so nothing can be said. */
export function noLevelText(side: 'above' | 'below', data: KeyLevelsData): string | null {
    const longest = data.ranges.filter((r) => r.high !== null && r.low !== null).at(-1)
    if (!longest) return null
    const period = periodName(longest.window)
    if (longest.high === longest.low) return `沒有，${period}價格沒有變動`
    return side === 'above' ? `沒有，收盤就是${period}最高價` : `沒有，收盤就是${period}最低價`
}

export interface Arrangement {
    statement: string
    /** When the statement stops being true, with the averages held where they are. */
    change: string | null
}

function changeAt(direction: 'down' | 'up', price: number, name: string): string {
    const move = direction === 'down' ? '跌到' : '漲到'
    const beyond = direction === 'down' ? '或更低' : '或更高'
    return `均線不變時，收盤${move} ${formatPrice(price)}（${name}）${beyond}，這句話就不成立。`
}

/**
 * The order of the close and the averages of 20 and 60 days, in one sentence. A price is named only when
 * the statement ends at exactly one: between the averages it ends at either, on an average at any move.
 */
export function describeArrangement(close: number, ma20: number | null, ma60: number | null): Arrangement | null {
    const month = averageName(20)
    const quarter = averageName(60)

    if (ma20 === null || ma60 === null) {
        const average = ma20 ?? ma60
        if (average === null) return null
        const name = ma20 !== null ? month : quarter
        if (close > average) return { statement: `收盤在${name}之上。`, change: changeAt('down', average, name) }
        if (close < average) return { statement: `收盤在${name}之下。`, change: changeAt('up', average, name) }
        return { statement: `收盤與${name}相同。`, change: null }
    }

    const above = close > ma20 && close > ma60
    const below = close < ma20 && close < ma60
    if (above || below) {
        const usual = above ? ma20 > ma60 : ma20 < ma60
        const order = ma20 === ma60
            ? `且${month}與${quarter}相同`
            : `${usual ? '且' : '但'}${month}${ma20 > ma60 ? '高於' : '低於'}${quarter}`
        const nearest = above ? Math.max(ma20, ma60) : Math.min(ma20, ma60)
        const name = ma20 === ma60 ? `${month}與${quarter}` : nearest === ma20 ? month : quarter
        return {
            statement: `收盤在${month}與${quarter}${above ? '之上' : '之下'}，${order}。`,
            change: changeAt(above ? 'down' : 'up', nearest, name),
        }
    }

    if (close === ma20 && close === ma60) return { statement: `收盤、${month}與${quarter}都相同。`, change: null }
    if (close === ma20) {
        return { statement: `收盤與${month}相同，${close > ma60 ? '高於' : '低於'}${quarter}。`, change: null }
    }
    if (close === ma60) {
        return { statement: `收盤與${quarter}相同，${close > ma20 ? '高於' : '低於'}${month}。`, change: null }
    }

    const [upper, lower] = ma20 > ma60 ? [month, quarter] : [quarter, month]
    return {
        statement: `收盤介於兩條均線之間：低於${upper}、高於${lower}。`,
        change: `均線不變時，收盤漲到${upper}或跌到${lower}，這句話就不成立。`,
    }
}

export function describeVolume(ratio: number): string {
    if (ratio === 0) return '當天沒有成交量'
    if (ratio < 0.01) return `不到 ${VOLUME_WINDOW} 日均量的 0.01 倍`
    return `${VOLUME_WINDOW} 日均量的 ${numberFormat.format(ratio)} 倍${ratio > VOLUME_SPIKE_RATIO ? ' · 爆量' : ''}`
}

/** Taiwan convention: rising is red, falling is green. */
export function directionColor(value: number): string {
    if (value > 0) return 'text-red-500'
    if (value < 0) return 'text-sniper-green'
    return 'text-dark-muted'
}
