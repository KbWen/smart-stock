import React, { useMemo, useState } from 'react'
import { Info } from 'lucide-react'
import Tooltip from '../components/Tooltip'
import ModelHealthBanner from '../components/ModelHealthBanner'
import { useCachedApi } from '../hooks/useCachedApi'
import type { MarketStatus } from '../hooks/useDashboardData'
import { UNKNOWN, formatNumber } from '../lib/format'
import { firedSignals } from '../lib/verdict'
import type { SignalFlags } from '../lib/verdict'

interface ApiCandidate {
    ticker: string
    name: string | null
    price: number | null
    change_percent?: number | null
    rise_score?: number | null
    ai_prob?: number | null
    trend?: number | null
    momentum?: number | null
    volatility?: number | null
    /** null = no indicators stored for this stock */
    signals?: SignalFlags | null
}

type Filter = 'ALL' | 'HIGH SCORE' | 'HIGH AI'

const INDICATORS_SCORE_THRESHOLD = 80
const INDICATORS_AI_THRESHOLD = 60

const FILTER_LABELS: Record<Filter, string> = {
    ALL: '全部',
    'HIGH SCORE': '高評分',
    'HIGH AI': '高AI機率',
}

/** Why the table is empty: nothing stored, nothing above the limit, or no AI numbers at all. */
function emptyText(filter: Filter, stocks: ApiCandidate[]): string {
    if (stocks.length === 0) return '目前沒有候選標的。請到儀表板點「同步資料庫」載入資料。'
    if (filter === 'HIGH AI' && stocks.every((s) => s.ai_prob == null)) {
        return '目前沒有任何股票有 AI 機率，所以無法用它篩選。'
    }
    return filter === 'HIGH AI'
        ? `目前沒有 AI 機率達 ${INDICATORS_AI_THRESHOLD}% 的股票。`
        : `目前沒有評分高於 ${INDICATORS_SCORE_THRESHOLD} 的股票。`
}

const Indicators: React.FC = () => {
    const [filter, setFilter] = useState<Filter>('ALL')

    const { data: rawData, loading, isPlaceholder, error } = useCachedApi<ApiCandidate[]>(
        '/api/v4/sniper/candidates?limit=100',
        { ttlMs: 30_000, throttleMs: 1_000 },
    )

    const { data: marketData } = useCachedApi<MarketStatus>(
        '/api/market_status',
        { ttlMs: 60_000, throttleMs: 600 },
    )

    const stocks = useMemo(() => rawData ?? [], [rawData])

    const filteredStocks = useMemo(() =>
        stocks
            .filter(s => {
                if (filter === 'HIGH SCORE') return (s.rise_score ?? -1) > INDICATORS_SCORE_THRESHOLD
                if (filter === 'HIGH AI') return (s.ai_prob ?? -1) >= INDICATORS_AI_THRESHOLD
                return true
            })
            .sort((a, b) => {
                if (filter === 'HIGH AI') return (b.ai_prob ?? -1) - (a.ai_prob ?? -1)
                return (b.rise_score ?? -1) - (a.rise_score ?? -1)
            }),
        [stocks, filter],
    )

    if (loading && isPlaceholder) return <div className="p-6 text-dark-muted">載入技術面掃描中…</div>

    if (error && (!rawData || rawData.length === 0)) return <div className="p-6 text-center text-red-400">技術掃描資料載入失敗，請確認後端運作後重試。</div>

    return (
        <div className="space-y-6">
            <ModelHealthBanner health={marketData?.model_health} />
            <div className="flex justify-between items-center mb-4">
                <h2 className="text-2xl font-bold text-white">
                    技術面掃描
                    <span className="text-sm text-dark-muted font-normal ml-2">
                        ({filteredStocks.length} 檔)
                    </span>
                </h2>
                <div className="flex bg-dark-card rounded-lg p-1 border border-dark-border">
                    {(['ALL', 'HIGH SCORE', 'HIGH AI'] as const).map(f => (
                        <button
                            key={f}
                            onClick={() => setFilter(f)}
                            className={`px-4 py-1.5 rounded text-sm font-medium transition-colors ${filter === f ? 'bg-sniper-green text-dark-bg' : 'text-dark-muted hover:text-white'
                                }`}
                        >
                            {FILTER_LABELS[f]}
                        </button>
                    ))}
                </div>
            </div>

            {filteredStocks.length === 0 ? (
                <div className="rounded-xl border border-dark-border bg-dark-card p-8 text-center text-dark-muted">
                    {emptyText(filter, stocks)}
                </div>
            ) : (
            <div className="bg-dark-card rounded-xl border border-dark-border shadow-lg overflow-hidden">
                <div className="overflow-x-auto">
                    <table className="w-full text-left text-sm">
                        <thead className="bg-dark-border/30 text-dark-muted uppercase text-xs">
                            <tr>
                                <th className="p-4">股票代號</th>
                                <th className="p-4 text-right">價格</th>
                                <th className="p-4 text-right">漲跌幅</th>
                                <th className="p-4 text-right">
                                    <div className="flex items-center justify-end gap-1">
                                        上升分數
                                        <Tooltip content="技術評分 (0-100)。">
                                            <Info size={12} className="opacity-50" />
                                        </Tooltip>
                                    </div>
                                </th>
                                <th className="p-4 text-right">
                                    <div className="flex items-center justify-end gap-1">
                                        AI 機率
                                        <Tooltip content="AI 預測達成 15% 漲幅的機率。">
                                            <Info size={12} className="opacity-50" />
                                        </Tooltip>
                                    </div>
                                </th>
                                <th className="p-4 text-right">
                                    <div className="flex items-center justify-end gap-1">
                                        Trend · Mom · Vol
                                        <Tooltip content="Trend (趨勢/40), Momentum (動能/30), Volatility (波動率/30)。">
                                            <Info size={12} className="opacity-50" />
                                        </Tooltip>
                                    </div>
                                </th>
                                <th className="p-4">訊號</th>
                            </tr>
                        </thead>
                        <tbody className="divide-y divide-dark-border">
                            {filteredStocks.map((stock) => (
                                <tr key={stock.ticker} className="hover:bg-dark-border/30 transition-colors group">
                                    <td className="p-4 font-medium text-white">
                                        {stock.ticker} <span className="text-dark-muted font-normal ml-1">{stock.name}</span>
                                    </td>
                                    <td className="p-4 text-right text-white">{formatNumber(stock.price, 2)}</td>
                                    {stock.change_percent == null ? (
                                        <td className="p-4 text-right font-bold text-dark-muted">{UNKNOWN}</td>
                                    ) : (
                                        <td className={`p-4 text-right font-bold ${stock.change_percent >= 0 ? 'text-red-500' : 'text-sniper-green'}`}>
                                            {stock.change_percent >= 0 ? '+' : ''}{stock.change_percent.toFixed(2)}%
                                        </td>
                                    )}
                                    <td className="p-4 text-right">
                                        <span className={`px-2 py-1 rounded font-bold ${(stock.rise_score ?? 0) > INDICATORS_SCORE_THRESHOLD ? 'bg-sniper-green/10 text-sniper-green' : 'text-dark-muted'}`}>
                                            {formatNumber(stock.rise_score)}
                                        </span>
                                    </td>
                                    <td className="p-4 text-right">
                                        <span className={`px-2 py-1 rounded font-bold ${(stock.ai_prob ?? 0) >= 70 ? 'bg-sniper-gold/10 text-sniper-gold' : 'text-dark-muted'}`}>
                                            {stock.ai_prob == null ? 'N/A' : `${stock.ai_prob.toFixed(1)}%`}
                                        </span>
                                    </td>
                                    <td className="p-4 text-right text-dark-muted">
                                        <span className="text-blue-400">{formatNumber(stock.trend)}</span>
                                        <span className="mx-1">/</span>
                                        <span className="text-purple-400">{formatNumber(stock.momentum)}</span>
                                        <span className="mx-1">/</span>
                                        <span className="text-yellow-500">{formatNumber(stock.volatility)}</span>
                                    </td>
                                    <td className="p-4">
                                        <div className="flex gap-1 flex-wrap">
                                            {firedSignals(stock.signals).map(({ key, label, plain }) => (
                                                <span
                                                    key={key}
                                                    title={plain}
                                                    className="whitespace-nowrap rounded border border-sniper-gold/20 bg-sniper-gold/10 px-2 py-0.5 text-[10px] font-semibold text-sniper-gold"
                                                >
                                                    {label}
                                                </span>
                                            ))}
                                            {firedSignals(stock.signals).length === 0 && (
                                                <span className="whitespace-nowrap text-[10px] text-dark-muted">
                                                    {stock.signals ? '無訊號' : stock.signals === null ? '資料不足' : UNKNOWN}
                                                </span>
                                            )}
                                        </div>
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            </div>
            )}
        </div>
    )
}

export default Indicators
