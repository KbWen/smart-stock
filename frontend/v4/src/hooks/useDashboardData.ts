import { useMemo } from 'react'
import { useCachedApi } from './useCachedApi'
import { useSyncStatus } from './useSyncStatus'
import { BREADTH_COLOR, breadthOf } from '../lib/breadth'
import { isPriceOld } from '../lib/freshness'
import type { SignalFlags } from '../lib/verdict'

export interface MarketHistory {
    timestamp: string
    bull_ratio: number
    market_temp: number
    ai_sentiment: number | null
}

export interface ModelHealth {
    status: 'ok' | 'degraded' | 'unavailable'
    version?: string
    message: string
}

export interface MarketStatus {
    bull_ratio: number | null
    market_temp: number | null
    ai_sentiment: number | null  // null = no stock has an AI probability
    price_date?: string | null  // date of the last stored daily bar
    breadth_level: string
    total_stocks: number
    model_version: string
    model_health?: ModelHealth
    history?: MarketHistory[]
}

// null = not stored / not computable, shown as a dash and never as 0
export interface StockCandidate {
    ticker: string
    name: string | null
    price: number | null
    change_percent?: number | null
    rise_score: number | null
    ai_prob: number | null
    signals?: SignalFlags | null    // from the candidate list
    v4_signals?: SignalFlags & {    // from bulk meta
        rsi?: number | null
        macd_diff?: number | null
        rel_vol?: number | null
    }
    updated_at?: string
    // Simplified breakdown if merged
    trend?: number | null
    momentum?: number | null
    volatility?: number | null
    sparkline?: { date: string; close: number }[]
}

export interface CandidateMeta {
    updated_at?: string | null
}

export const useDashboardData = () => {
    const { data: market, loading: marketLoading, isPlaceholder, error: marketError } = useCachedApi<MarketStatus>('/api/market_status', {
        ttlMs: 30_000,
        throttleMs: 600,
    })

    const { data: candidateMeta } = useCachedApi<CandidateMeta[]>(
        '/api/v4/sniper/candidates?limit=1',
        {
            fallbackData: [],
            ttlMs: 30_000,
            throttleMs: 700,
        },
    )

    const { syncStatus, triggerSync } = useSyncStatus()

    const breadth = useMemo(() => breadthOf(market?.breadth_level), [market])
    const riskColorClass = useMemo(() => BREADTH_COLOR[breadth], [breadth])

    return {
        market,
        modelHealth: market?.model_health ?? null,
        // On a persistent fetch error, isPlaceholder stays true forever; gate on
        // marketError so the UI breaks out of the skeleton into an honest error state.
        isLoading: (marketLoading || isPlaceholder) && !marketError,
        isPlaceholder,
        marketError,
        riskColorClass,
        priceDate: market?.price_date,
        isPriceOld: isPriceOld(market?.price_date),
        calculatedAt: candidateMeta?.[0]?.updated_at,
        syncStatus,
        triggerSync,
    }
}
