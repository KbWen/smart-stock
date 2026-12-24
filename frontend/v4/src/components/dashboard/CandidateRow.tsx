import React, { memo } from 'react'
import type { StockCandidate } from '../../hooks/useDashboardData'
import { useSparkline } from '../../hooks/useSparkline'
import SparklineChart from '../charts/SparklineChart'
import Tooltip from '../Tooltip'
import { UNKNOWN, formatNumber } from '../../lib/format'
import { firedSignals } from '../../lib/verdict'

interface CandidateRowProps {
    stock: StockCandidate
    isSelected: boolean
    onSelect: (ticker: string) => void
    rowHeight: number
}

const CandidateRow: React.FC<CandidateRowProps> = ({ stock, isSelected, onSelect, rowHeight }) => {
    // Bulk meta sends an empty list when it has no line; that is no line either.
    const ownSparkline = stock.sparkline?.length ? stock.sparkline : null
    const { data: fallbackData } = useSparkline(ownSparkline ? null : stock.ticker)
    const sparklineData = ownSparkline ?? fallbackData

    const getChangeColor = (change?: number | null) => {
        if (change == null || change === 0) return 'text-dark-muted'
        return change > 0 ? 'text-red-500' : 'text-sniper-green'
    }

    // Meta and the candidate list describe the same flags; meta is the later answer.
    const [visibleSignal, ...hiddenSignals] = firedSignals(stock.v4_signals ?? stock.signals)

    return (
        <div
            onClick={() => onSelect(stock.ticker)}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                    if (e.key === ' ') e.preventDefault()
                    onSelect(stock.ticker)
                }
            }}
            className={`grid cursor-pointer grid-cols-5 items-center border-b border-dark-border/40 text-sm transition-all duration-200 ease-out ${
                isSelected
                    ? 'bg-sniper-green/15 pl-2 border-l-4 border-l-sniper-green shadow-[inset_0_0_12px_rgba(16,185,129,0.15)]'
                    : 'pl-3 border-l-4 border-l-transparent hover:bg-dark-border/30 hover:translate-x-1 hover:border-l-sniper-gold/40 hover:shadow-[inset_0_0_8px_rgba(245,158,11,0.05)]'
            }`}
            style={{ height: `${rowHeight}px` }}
        >
            <div className="min-w-0 py-1.5">
                <span className="block truncate font-medium text-white">{stock.ticker}</span>
                <span className="block truncate text-xs text-dark-muted" title={stock.name ?? undefined}>{stock.name}</span>
                {visibleSignal && (
                    <div className="mt-0.5 flex items-center gap-1 overflow-hidden">
                        <span
                            className="truncate rounded-sm border border-sniper-gold/20 bg-sniper-gold/10 px-1 py-0.5 text-[10px] font-semibold text-sniper-gold"
                            title={visibleSignal.plain}
                        >
                            {visibleSignal.label}
                        </span>
                        {hiddenSignals.length > 0 && (
                            <span
                                className="rounded-sm border border-dark-border px-1 py-0.5 text-[10px] text-dark-muted"
                                title={`另有：${hiddenSignals.map((s) => s.label).join('、')}`}
                            >
                                +{hiddenSignals.length}
                            </span>
                        )}
                    </div>
                )}
                <div className="mt-1 w-full">
                    <SparklineChart data={sparklineData} changePercent={stock.change_percent} />
                </div>
            </div>
            <div className="whitespace-nowrap font-mono text-dark-text">
                {formatNumber(stock.price, 2)}
            </div>
            <div className={`whitespace-nowrap font-medium ${getChangeColor(stock.change_percent)}`}>
                {stock.change_percent != null
                    ? `${stock.change_percent > 0 ? '+' : ''}${stock.change_percent.toFixed(2)}%`
                    : UNKNOWN}
            </div>
            <div>
                <span className={`font-bold ${(stock.rise_score ?? 0) >= 80 ? 'text-sniper-green' : 'text-white'}`}>
                    {formatNumber(stock.rise_score)}
                </span>
            </div>
            <div>
                {stock.ai_prob == null ? (
                    <Tooltip content="沒有 AI 機率：模型尚未訓練，或這檔股票的歷史資料不足。">
                        <span className="font-bold text-dark-muted cursor-help">N/A</span>
                    </Tooltip>
                ) : (
                    <span className={`font-bold ${stock.ai_prob >= 70 ? 'text-sniper-gold' : 'text-dark-muted'}`}>
                        {stock.ai_prob.toFixed(1)}%
                    </span>
                )}
            </div>
        </div>
    )
}

export default memo(CandidateRow)
