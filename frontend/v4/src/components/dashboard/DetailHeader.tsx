import React from 'react'
import { formatDate, formatDateTime, formatNumber } from '../../lib/format'

interface DetailHeaderProps {
    ticker: string
    name: string | null
    price: number | null
    recommendation: {
        text: string
        color: string
        caption?: string
    } | null
    /** Date of the stock's last stored daily bar. */
    priceDate?: string | null
    /** When the scores were computed; says nothing about how old the prices are. */
    calculatedAt?: string | null
}

const DetailHeader: React.FC<DetailHeaderProps> = ({
    ticker,
    name,
    price,
    recommendation,
    priceDate,
    calculatedAt
}) => {
    return (
        <div className="mb-6 flex items-start justify-between border-b border-dark-border pb-4">
            <div>
                <h2 className="text-3xl font-bold tracking-tight text-white">{ticker}</h2>
                <p className="text-sm text-dark-muted">{name}</p>
            </div>
            <div className="flex flex-col items-end">
                <div className="text-2xl font-bold font-mono text-white">{formatNumber(price, 2)}</div>
                <div className={`mt-1 rounded-full border px-3 py-1 text-xs font-bold ${recommendation?.color || ''}`}>
                    {recommendation?.text || '未知'}
                </div>
                {recommendation?.caption && (
                    <div className="mt-1 text-[10px] text-dark-muted">{recommendation.caption}</div>
                )}
                <div className="mt-2 text-xs text-dark-muted whitespace-nowrap">股價日期 {formatDate(priceDate)}</div>
                <div className="text-xs text-dark-muted whitespace-nowrap">分數計算於 {formatDateTime(calculatedAt)}</div>
            </div>
        </div>
    )
}

export default React.memo(DetailHeader)
