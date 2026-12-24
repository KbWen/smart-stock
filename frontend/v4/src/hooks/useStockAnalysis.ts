import { useMemo, useCallback } from 'react'
import { useCachedApi } from './useCachedApi'
import { useStockHistory } from './useStockHistory'
import { invalidateApiCache } from '../lib/apiClient'
import { isPriceOld } from '../lib/freshness'
import { deriveGrade } from '../lib/verdict'
import type { SignalFlags } from '../lib/verdict'

export interface StockDetail {
    ticker: string
    name: string | null
    price: number | null
    rise_score_breakdown: {
        total: number | null
        trend: number | null
        momentum: number | null
        volatility: number | null
    } | null
    score_unavailable_reason?: 'no_price_movement' | 'insufficient_history' | null
    ai_probability: number | null  // null = prediction unavailable (honest, not a fake 0)
    // Machine token for WHY there is no number, when the backend can attribute it.
    // null when the cause is the model rather than the data -- model_health reports that.
    ai_unavailable_reason?: 'insufficient_history' | null
    analyst_summary: string | null
    updated_at?: string | null
    signals: SignalFlags | null
    model_health?: {
        status: 'unavailable' | 'degraded' | 'ok'
        reason?: string | null
        message?: string
        version?: string
    }
}

export const useStockAnalysis = (ticker: string | null) => {
    const endpoint = ticker ? `/api/v4/stock/${ticker}` : ''

    const {
        data,
        loading,
        error,
        refetch,
    } = useCachedApi<StockDetail>(endpoint, {
        ttlMs: 20_000,
        throttleMs: 500,
        enabled: Boolean(ticker),
    })

    const recommendationBadge = useMemo(() => {
        if (!data) return null
        return deriveGrade(data.ai_probability, data.model_health?.status, data.model_health?.reason)
    }, [data])

    const history = useStockHistory(ticker)
    const { refetch: refetchHistory } = history
    // This stock's own last bar: one stock can be behind the rest of the market.
    const priceDate = history.isPlaceholder ? undefined : history.data?.[history.data.length - 1]?.date

    const handleRefetch = useCallback(async () => {
        if (ticker) {
            invalidateApiCache(`/api/v4/stock/${ticker}`)
            await Promise.all([refetch(), refetchHistory()])
        }
    }, [ticker, refetch, refetchHistory])

    return {
        data,
        loading,
        error,
        recommendationBadge,
        history,
        priceDate,
        isPriceOld: isPriceOld(priceDate),
        handleRefetch
    }
}
