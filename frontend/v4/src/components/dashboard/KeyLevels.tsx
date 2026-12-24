import React from 'react'
import { RefreshCw } from 'lucide-react'
import { useKeyLevels } from '../../hooks/useKeyLevels'
import {
    DAILY_MOVE_WINDOW,
    SHARES_PER_LOT,
    VOLUME_WINDOW,
    YEAR_WINDOW,
    alignPrices,
    averageName,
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
} from '../../lib/keyLevels'
import type { KeyLevelsData, NearestLevel } from '../../lib/keyLevels'

interface KeyLevelsProps {
    ticker: string | null
}

const RetryButton: React.FC<{ onRetry: () => void }> = ({ onRetry }) => (
    <button
        type="button"
        onClick={onRetry}
        className="inline-flex shrink-0 items-center gap-1 rounded border border-dark-border px-2 py-1 text-xs text-dark-text transition-colors hover:bg-white/10"
    >
        <RefreshCw size={12} aria-hidden="true" /> 重試
    </button>
)

const Missing: React.FC<{ needed: number; stored: number }> = ({ needed, stored }) => (
    <span className="break-keep text-xs text-dark-muted">{missingText(needed, stored)}</span>
)

const NearestLevels: React.FC<{ data: KeyLevelsData }> = ({ data }) => {
    const { nearest_above: above, nearest_below: below } = data
    const prices = [above?.price, data.close, below?.price].filter((p) => p !== undefined)
    const aligned = new Map(alignPrices(prices).map((text, i) => [prices[i], text]))

    const levelRow = (side: 'above' | 'below', level: NearestLevel | null) => {
        const label = side === 'above' ? '上方最近' : '下方最近'
        const date = level && levelDate(level, data.ranges)
        return (
            <tr>
                <th scope="row" className="whitespace-nowrap py-1.5 pl-2 text-left text-xs font-normal text-dark-muted">{label}</th>
                {level ? (
                    <>
                        <td className="py-1.5 pl-2 text-right font-mono font-medium text-white">{aligned.get(level.price)}</td>
                        <td className="py-1.5 pl-3 text-xs leading-tight text-dark-text">
                            {levelName(level)}
                            {date && <span className="block text-[11px] text-dark-muted">{date}</span>}
                        </td>
                        <td className="py-1.5 pl-2 pr-2 text-right font-mono text-dark-text">{formatSignedPercent(level.distance_pct)}</td>
                    </>
                ) : (
                    <td colSpan={3} className="py-1.5 pl-2 pr-2 text-xs text-dark-text">
                        {noLevelText(side, data) ?? <Missing needed={data.ranges[0].window} stored={data.bars} />}
                    </td>
                )}
            </tr>
        )
    }

    return (
        <table className="-mx-2 w-[calc(100%+1rem)] text-sm">
            <caption className="sr-only">離收盤最近的關卡，百分比是關卡與收盤的距離</caption>
            {/* The name takes the free width, so the prices keep their place when a side has no level. */}
            <colgroup><col className="w-px" /><col className="w-px" /><col /><col className="w-px" /></colgroup>
            <tbody>
                {levelRow('above', above)}
                <tr className="bg-white/5">
                    <th scope="row" className="whitespace-nowrap rounded-l py-1.5 pl-2 text-left text-xs font-normal text-dark-text">收盤價</th>
                    <td className="py-1.5 pl-2 text-right font-mono font-bold text-sniper-gold">{aligned.get(data.close)}</td>
                    <td colSpan={2} className="rounded-r" />
                </tr>
                {levelRow('below', below)}
            </tbody>
        </table>
    )
}

const YearPosition: React.FC<{ data: KeyLevelsData }> = ({ data }) => {
    const year = data.ranges.find((r) => r.window === YEAR_WINDOW)
    const position = year?.position_pct ?? null

    return (
        <div>
            <div className="flex items-baseline justify-between gap-2 text-xs text-dark-muted">
                <span>近一年位置</span>
                {position !== null
                    ? <span className="font-mono text-sm font-medium text-white">{formatPosition(position)}</span>
                    : year?.high != null
                        ? <span>近一年價格沒有變動</span>
                        : <Missing needed={YEAR_WINDOW} stored={data.bars} />}
            </div>
            {year?.high != null && year.low != null && position !== null && (
                <div
                    role="img"
                    aria-label={
                        `近一年位置 ${formatPosition(position)}：最低 ${formatPrice(year.low)}（${year.low_date}），` +
                        `最高 ${formatPrice(year.high)}（${year.high_date}），收盤 ${formatPrice(data.close)}`
                    }
                >
                    <div className="mx-1.5 mt-2 h-1.5 rounded-full bg-dark-border">
                        <div className="relative h-full">
                            <span
                                className="absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-dark-bg bg-sniper-gold"
                                style={{ left: `${position}%` }}
                            />
                        </div>
                    </div>
                    <div className="mt-2 flex justify-between text-[11px] leading-tight text-dark-muted">
                        <span>最低 <span className="font-mono text-dark-text">{formatPrice(year.low)}</span><br />{year.low_date}</span>
                        <span className="text-right">最高 <span className="font-mono text-dark-text">{formatPrice(year.high)}</span><br />{year.high_date}</span>
                    </div>
                </div>
            )}
        </div>
    )
}

const Cell: React.FC<{ label: string; children: React.ReactNode }> = ({ label, children }) => (
    <div className="min-w-0 rounded border border-dark-border bg-dark-bg/40 p-2">
        <dt className="text-xs text-dark-muted">{label}</dt>
        <dd className="mt-1 text-sm">{children}</dd>
    </div>
)

const KeyLevels: React.FC<KeyLevelsProps> = ({ ticker }) => {
    const { levels: data, error, refetch } = useKeyLevels(ticker)

    if (!ticker) return null

    if (!data && !error) {
        return <div className="h-[640px] w-full animate-pulse rounded-lg bg-dark-border/20" />
    }

    const retry = () => { void refetch() }

    if (!data) {
        return (
            <div role="alert" className="flex items-center justify-between gap-3 rounded-lg border border-dark-border bg-dark-bg/30 p-4">
                <div>
                    <p className="text-sm text-dark-text">價位重點載入失敗</p>
                    <p className="mt-1 text-xs text-dark-muted">可能是連線中斷，或還沒有這檔股票的價格資料。</p>
                </div>
                <RetryButton onRetry={retry} />
            </div>
        )
    }

    const averageOf = (window: number) => data.moving_averages.find((m) => m.window === window)?.value ?? null
    const arrangement = describeArrangement(data.close, averageOf(20), averageOf(60))

    return (
        <section aria-label="價位重點" className="space-y-4 border-t border-dark-border pt-4">
            <div>
                <div className="flex items-baseline justify-between gap-2">
                    <h3 className="text-sm font-semibold text-white">價位重點</h3>
                    <span className="text-xs text-dark-muted">截至 {data.as_of}</span>
                </div>
                {error && (
                    <div role="alert" className="mt-2 flex items-center justify-between gap-2 text-xs text-yellow-400">
                        <span>更新失敗，以下是先前載入的資料。</span>
                        <RetryButton onRetry={retry} />
                    </div>
                )}
                {arrangement ? (
                    <div className="mt-2">
                        <p className="text-sm text-dark-text">{arrangement.statement}</p>
                        {arrangement.change && <p className="mt-1 break-keep text-xs text-dark-muted">{arrangement.change}</p>}
                    </div>
                ) : (
                    <div className="mt-2">
                        <p className="text-sm text-dark-text">無法比較收盤價與均線。</p>
                        <p className="mt-1"><Missing needed={20} stored={data.bars} /></p>
                    </div>
                )}
            </div>

            <NearestLevels data={data} />

            <dl className="space-y-2 text-sm">
                <div className="flex items-baseline justify-between gap-3">
                    <dt className="shrink-0 text-xs text-dark-muted">平均每日波動</dt>
                    <dd className="text-right text-dark-text">
                        {!data.daily_move ? <Missing needed={DAILY_MOVE_WINDOW} stored={data.bars} />
                            : data.daily_move.atr === 0 ? `近 ${data.daily_move.window} 日沒有波動`
                                : (
                                    <>
                                        約 {formatPrice(data.daily_move.atr)} 元 · {formatPercent(data.daily_move.atr_pct)}
                                        <span className="block text-xs text-dark-muted">
                                            一張（1,000 股）約 {formatPrice(Math.round(data.daily_move.atr * SHARES_PER_LOT))} 元
                                        </span>
                                    </>
                                )}
                    </dd>
                </div>
                <div className="flex items-baseline justify-between gap-3">
                    <dt className="shrink-0 text-xs text-dark-muted">最近一日成交量</dt>
                    <dd className="text-right text-dark-text">
                        {data.volume ? describeVolume(data.volume.ratio)
                            : data.bars < VOLUME_WINDOW ? <Missing needed={VOLUME_WINDOW} stored={data.bars} />
                                : <span className="text-xs text-dark-muted">近 {VOLUME_WINDOW} 日沒有可比較的成交量</span>}
                    </dd>
                </div>
            </dl>

            <YearPosition data={data} />

            <div>
                <p className="mb-2 text-xs text-dark-muted">收盤價與均線的差距</p>
                <dl className="grid grid-cols-3 gap-2">
                    {data.moving_averages.map((m) => (
                        <Cell key={m.window} label={`${averageName(m.window)} ${m.window} 日`}>
                            {m.value !== null && m.distance_pct !== null ? (
                                <>
                                    <span className="block font-mono font-medium text-white">{formatPrice(m.value)}</span>
                                    <span className="block font-mono text-xs text-dark-text">{formatSignedPercent(m.distance_pct)}</span>
                                </>
                            ) : <Missing needed={m.window} stored={data.bars} />}
                        </Cell>
                    ))}
                </dl>
            </div>

            <div>
                <p className="mb-2 text-xs text-dark-muted">漲跌幅，以交易日計</p>
                <dl className="grid grid-cols-3 gap-2">
                    {data.returns.map((r) => (
                        <Cell key={r.days} label={`近 ${r.days} 日`}>
                            {r.pct !== null
                                ? <span className={`font-mono font-medium ${directionColor(r.pct)}`}>{formatSignedPercent(r.pct)}</span>
                                : <Missing needed={r.days + 1} stored={data.bars} />}
                        </Cell>
                    ))}
                </dl>
            </div>

            <p className="break-keep text-xs text-dark-muted">
                關卡取自過去的高低點與均線，股價可能突破或跌破；資料可能含除權息缺口。僅供研究，非買賣建議。
            </p>
        </section>
    )
}

export default React.memo(KeyLevels)
