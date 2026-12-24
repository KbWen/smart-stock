import { useCachedApi } from './useCachedApi'
import type { UseCachedApiResult } from './useCachedApi'

export interface HistoryPoint {
    date: string
    close: number
    is_squeeze: boolean
    golden_cross: boolean
    volume_spike: boolean
}

export type StockHistory = UseCachedApiResult<HistoryPoint[]>

const EMPTY_HISTORY: HistoryPoint[] = []

/** Daily closes with signals, oldest first. The last entry is the stock's newest stored bar. */
export function useStockHistory(ticker: string | null): StockHistory {
    return useCachedApi<HistoryPoint[]>(ticker ? `/api/v4/stock/${ticker}/history` : '', {
        fallbackData: EMPTY_HISTORY,
        ttlMs: 60_000,
        enabled: Boolean(ticker),
    })
}
