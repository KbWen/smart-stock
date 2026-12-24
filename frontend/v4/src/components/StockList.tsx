import React, { memo, useEffect, useMemo } from 'react'
import { useCachedApi } from '../hooks/useCachedApi'
import CandidateTable from './dashboard/CandidateTable'
import type { StockCandidate } from '../hooks/useDashboardData'

interface StockListProps {
    onSelect: (ticker: string) => void
    selectedTicker?: string | null
}

interface BulkMetaSignals {
    squeeze?: boolean
    golden_cross?: boolean
    volume_spike?: boolean
}

interface BulkMetaItem {
    signals?: BulkMetaSignals | null
    trend_score?: number | null
    momentum_score?: number | null
    volatility_score?: number | null
    sparkline?: { date: string; close: number }[]
}

interface BulkMetaResponse {
    data: Record<string, BulkMetaItem>
}

const sameV4Signals = (
    left?: StockCandidate['v4_signals'],
    right?: BulkMetaSignals | null,
): boolean => {
    if (!left && !right) return true
    if (!left || !right) return false
    return (
        left.squeeze === !!right.squeeze &&
        left.golden_cross === !!right.golden_cross &&
        left.volume_spike === !!right.volume_spike
    )
}

const StockList: React.FC<StockListProps> = ({ onSelect, selectedTicker }) => {
    // 1. Fetch initial candidates
    const { data: rawStocks, loading: loadingCandidates, isPlaceholder: isListPlaceholder, error: candidatesError } = useCachedApi<StockCandidate[]>('/api/v4/sniper/candidates?limit=50', {
        ttlMs: 30_000,
        throttleMs: 1000,
    })

    const tickersStr = useMemo(() => {
        // Start the bulk-meta fetch as soon as candidates resolve.
        return (rawStocks ?? []).map(s => s.ticker).join(',')
    }, [rawStocks])

    // 2. Fetch bulk meta indicators for those tickers
    const { data: bulkMeta, loading: loadingMeta } = useCachedApi<BulkMetaResponse>(
        tickersStr ? `/api/v4/meta?tickers=${tickersStr}` : '',
        {
            fallbackData: { data: {} },
            ttlMs: 30_000,
            throttleMs: 1000,
            enabled: !!tickersStr
        }
    )

    // 3. Merge meta into stocks
    const enrichedStocks = useMemo(() => {
        const metaByTicker = bulkMeta?.data ?? {}
        const baseStocks = rawStocks ?? []
        if (isListPlaceholder || Object.keys(metaByTicker).length === 0) {
            return baseStocks
        }

        let hasChanges = false
        const next = baseStocks.map((stock) => {
            const meta = metaByTicker[stock.ticker]
            if (!meta) {
                return stock
            }

            const unchanged =
                sameV4Signals(stock.v4_signals, meta.signals) &&
                stock.trend === meta.trend_score &&
                stock.momentum === meta.momentum_score &&
                stock.volatility === meta.volatility_score &&
                stock.sparkline === meta.sparkline

            if (unchanged) {
                return stock
            }

            hasChanges = true
            return {
                ...stock,
                v4_signals: (meta.signals ?? undefined) as StockCandidate['v4_signals'],
                trend: meta.trend_score,
                momentum: meta.momentum_score,
                volatility: meta.volatility_score,
                sparkline: meta.sparkline
            }
        })
        return hasChanges ? next : baseStocks
    }, [rawStocks, bulkMeta, isListPlaceholder])

    useEffect(() => {
        if (!isListPlaceholder && enrichedStocks.length > 0 && !selectedTicker) {
            onSelect(enrichedStocks[0].ticker)
        }
    }, [enrichedStocks, selectedTicker, onSelect, isListPlaceholder])

    const loading = loadingCandidates || loadingMeta

    if (loading && isListPlaceholder) {
        return <div className="p-6 text-center text-dark-muted animate-pulse">正在載入候選清單…</div>
    }

    if (candidatesError && enrichedStocks.length === 0) {
        return <div className="p-6 text-center text-red-400">候選清單載入失敗，請確認後端運作後重試。</div>
    }

    if (enrichedStocks.length === 0) {
        return <div className="p-6 text-center text-dark-muted">目前沒有候選標的。點上方「同步資料庫」載入全市場，或執行 train_ai.py 啟用 AI 機率。</div>
    }

    return (
        <>
            {candidatesError && (
                <div role="alert" className="bg-red-900/20 px-4 py-2 text-xs text-red-300">
                    候選清單重新載入失敗，畫面上是先前的資料。
                </div>
            )}
            <CandidateTable
                stocks={enrichedStocks}
                selectedTicker={selectedTicker}
                onSelect={onSelect}
            />
        </>
    )
}

export default memo(StockList)
