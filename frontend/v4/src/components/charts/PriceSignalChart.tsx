import React, { memo } from 'react'
import {
    CartesianGrid,
    ComposedChart,
    Line,
    ReferenceDot,
    ResponsiveContainer,
    Tooltip as RechartsTooltip,
    XAxis,
    YAxis,
} from 'recharts'
import type { StockHistory } from '../../hooks/useStockHistory'
import type { ApiError } from '../../lib/apiClient'
import { describeRequestError } from '../../lib/apiClient'
import { SIGNAL_LABELS } from '../../lib/verdict'

interface PriceSignalChartProps {
    ticker: string | null
    history: StockHistory
}

const LEGEND = [
    { key: 'squeeze', mark: '⚡', cls: 'text-yellow-400' },
    { key: 'golden_cross', mark: '✦', cls: 'text-blue-400' },
    { key: 'volume_spike', mark: '▲', cls: 'text-purple-400' },
] as const

const PriceSignalChart: React.FC<PriceSignalChartProps> = ({ ticker, history }) => {
    const { data, loading, isPlaceholder, error, refetch } = history

    if (!ticker) return null

    // Show skeleton only during first fetch (not when refreshing stale data)
    if (loading && isPlaceholder) {
        return (
            <div className="h-[220px] w-full animate-pulse rounded-lg bg-dark-border/20" />
        )
    }

    const retry = (
        <button
            type="button"
            onClick={() => void refetch()}
            className="rounded border border-red-500/30 px-2 py-1 text-red-300 transition-colors hover:bg-red-500/10"
        >
            重試
        </button>
    )

    // A 404 is the server's answer for "no stored prices"; anything else is a failure, not an absence.
    if (error && isPlaceholder && (error as ApiError).status !== 404) {
        return (
            <div role="alert" className="flex h-[220px] flex-col items-center justify-center gap-3 rounded-lg border border-red-500/30 bg-red-900/20 px-4 text-center text-xs text-red-300">
                <span>歷史走勢載入失敗。{describeRequestError(error)}</span>
                {retry}
            </div>
        )
    }

    if (!data || data.length === 0 || isPlaceholder) {
        return (
            <div className="flex h-[220px] items-center justify-center rounded-lg border border-dark-border bg-dark-bg/30 text-xs text-dark-muted">
                目前無歷史資料
            </div>
        )
    }

    const squeezePoints = data.filter(d => d.is_squeeze)
    const goldenCrossPoints = data.filter(d => d.golden_cross)
    const volumeSpikePoints = data.filter(d => d.volume_spike)

    const closes = data.map(d => d.close)
    const minClose = Math.min(...closes)
    const maxClose = Math.max(...closes)
    const padding = (maxClose - minClose) * 0.05 || 1

    return (
        <div>
            <div className="mb-2 flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
                <span className="text-[10px] uppercase tracking-wider font-bold text-dark-muted">
                    收盤走勢（近 {data.length} 個交易日）
                </span>
                <div className="flex gap-3 text-[10px] font-bold tracking-wider">
                    {LEGEND.map(({ key, mark, cls }) => (
                        <span key={key} className={cls} title={SIGNAL_LABELS[key].plain}>
                            {mark} {SIGNAL_LABELS[key].label}
                        </span>
                    ))}
                </div>
            </div>
            {error && (
                <div role="alert" className="mb-2 flex items-center justify-between gap-2 text-[11px] text-red-300">
                    <span>走勢重新載入失敗，圖上是先前的資料。</span>
                    {retry}
                </div>
            )}
            <div className="h-[200px] w-full">
                <ResponsiveContainer width="100%" height="100%">
                    <ComposedChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#222" vertical={false} />
                        <XAxis
                            dataKey="date"
                            stroke="#444"
                            tick={{ fill: '#555', fontSize: 10 }}
                            tickFormatter={(v: string) => v.slice(5)}
                            interval={Math.floor(data.length / 5)}
                        />
                        <YAxis
                            stroke="#444"
                            tick={{ fill: '#555', fontSize: 10 }}
                            domain={[minClose - padding, maxClose + padding]}
                            tickFormatter={(v: number) => v.toFixed(0)}
                            width={45}
                        />
                        <RechartsTooltip
                            contentStyle={{ backgroundColor: '#111', border: '1px solid #333', borderRadius: '6px', fontSize: 11 }}
                            formatter={(value: number | string | undefined) => [Number(value ?? 0).toFixed(2), '收盤價']}
                            labelStyle={{ color: '#888' }}
                        />
                        <Line
                            type="monotone"
                            dataKey="close"
                            stroke="#4ade80"
                            strokeWidth={1.5}
                            dot={false}
                            activeDot={{ r: 4, fill: '#4ade80' }}
                        />
                        {squeezePoints.map(d => (
                            <ReferenceDot
                                key={`sq-${d.date}`}
                                x={d.date}
                                y={d.close}
                                r={4}
                                fill="#facc15"
                                stroke="none"
                                label={{ value: '⚡', position: 'top', fontSize: 10 }}
                            />
                        ))}
                        {goldenCrossPoints.map(d => (
                            <ReferenceDot
                                key={`gc-${d.date}`}
                                x={d.date}
                                y={d.close}
                                r={4}
                                fill="#60a5fa"
                                stroke="none"
                                label={{ value: '✦', position: 'top', fontSize: 10 }}
                            />
                        ))}
                        {volumeSpikePoints.map(d => (
                            <ReferenceDot
                                key={`vs-${d.date}`}
                                x={d.date}
                                y={d.close}
                                r={4}
                                fill="#c084fc"
                                stroke="none"
                                label={{ value: '▲', position: 'top', fontSize: 10 }}
                            />
                        ))}
                    </ComposedChart>
                </ResponsiveContainer>
            </div>
        </div>
    )
}

export default memo(PriceSignalChart)
