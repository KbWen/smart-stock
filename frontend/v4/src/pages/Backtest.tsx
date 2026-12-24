import React, { Suspense, useEffect, useMemo, useState } from 'react'
import ErrorBoundary from '../components/ErrorBoundary'
import { Info } from 'lucide-react'
import Tooltip from '../components/Tooltip'
import ModelHealthBanner from '../components/ModelHealthBanner'
import { useCachedApi } from '../hooks/useCachedApi'
import type { MarketStatus } from '../hooks/useDashboardData'

import BacktestEquityChart from '../components/charts/BacktestEquityChart'
import BacktestTable from '../components/dashboard/BacktestTable'
import type { BacktestPick } from '../components/dashboard/BacktestTable'
import StrategyLab from '../components/strategy/StrategyLab'
import type { StrategyParams } from '../hooks/useStrategies'
import { describeRequestError } from '../lib/apiClient'
import { UNKNOWN, formatNumber, formatRatio } from '../lib/format'

interface ModelVersion {
    version: string
    timestamp: string
}

interface BacktestSummary {
    avg_return?: number | null
    win_rate?: number | null
    sniper_hit_rate?: number | null
    sniper_hits?: number | null
    sniper_stops?: number | null
    profit_factor?: number | null
    avg_net_return?: number | null
    net_win_rate?: number | null
    sharpe_ratio?: number | null
    worst_drawdown?: number | null
    net_profit_factor?: number | null
    avg_max_drawdown?: number | null
}

interface BacktestHistoryPoint {
    date: string
    equity: number
}

interface BacktestResponse {
    /** Why the run has no numbers, in plain Chinese; `error_code` is the token behind it. */
    error?: string
    error_code?: string
    summary?: BacktestSummary
    history?: BacktestHistoryPoint[]
    top_picks?: BacktestPick[]
    /** The run's single entry date. Every pick is anchored to it. */
    simulated_date?: string
    /** Candidates dropped for having no usable bar at that date. */
    excluded_no_data_at_as_of?: number
    /** Candidates with no price history at all — usually the bulk of a sparse DB. */
    excluded_no_price_rows?: number
    /** Candidates that cleared the AI threshold. Denominator for the exclusions above. */
    candidate_pool_size?: number
    /**
     * Whether the model that scored this run was trained over the window it scored.
     * "in_sample" means these numbers measure recall over data the model has already seen.
     * Machine token; the wording lives here, not in the API.
     */
    model_temporal_scope?: 'in_sample' | 'as_of_model' | 'unknown'
}

/** A slider sends a change per step; the run starts this long after the last one. */
const RUN_DELAY_MS = 600

const Backtest: React.FC = () => {
    const [selectedVersion, setSelectedVersion] = useState<string>('latest')
    const [days, setDays] = useState<number>(30)
    const [commissionRate, setCommissionRate] = useState<number>(0.001425)
    const [taxRate, setTaxRate] = useState<number>(0.003)
    const [slippageRate, setSlippageRate] = useState<number>(0.001)
    const [targetGain, setTargetGain] = useState<number>(0.15)
    const [stopLoss, setStopLoss] = useState<number>(0.05)
    const [holdingDays, setHoldingDays] = useState<number>(20)
    const [showSettings, setShowSettings] = useState<boolean>(false)

    const { data: versions, error: versionsError } = useCachedApi<ModelVersion[]>('/api/models', {
        ttlMs: 60_000,
        throttleMs: 1_000,
    })

    const { data: marketData } = useCachedApi<MarketStatus>(
        '/api/market_status',
        { ttlMs: 60_000, throttleMs: 600 },
    )

    const endpoint = `/api/backtest?days=${days}&version=${selectedVersion}&commission_rate=${commissionRate}&tax_rate=${taxRate}&slippage_rate=${slippageRate}&target_gain=${targetGain}&stop_loss=${stopLoss}&holding_days=${holdingDays}`
    // `endpoint` follows the controls at once, `runEndpoint` is what was last asked of the server.
    const [runEndpoint, setRunEndpoint] = useState<string>(endpoint)
    const runPending = endpoint !== runEndpoint
    useEffect(() => {
        if (endpoint === runEndpoint) return
        const timer = setTimeout(() => setRunEndpoint(endpoint), RUN_DELAY_MS)
        return () => clearTimeout(timer)
    }, [endpoint, runEndpoint])

    const { data: result, loading, error, isPlaceholder, refetch } = useCachedApi<BacktestResponse>(runEndpoint, {
        ttlMs: 20_000,
        throttleMs: 600,
    })
    // The result of the former parameters stays on screen, muted and named as such, while the next
    // run is on its way. It goes when that run fails: then nothing here belongs to the parameters.
    const [lastResult, setLastResult] = useState<BacktestResponse | null>(null)
    const data = isPlaceholder ? (loading ? lastResult : null) : result
    if (data !== lastResult) setLastResult(data)
    const busy = loading || runPending
    const requestError = busy ? null : error
    // The numbers on screen belong to the parameters on screen.
    const isCurrent = !runPending && !isPlaceholder

    const runNow = (): void => {
        if (runPending) setRunEndpoint(endpoint)
        else void refetch()
    }

    const summary = data?.summary
    const netReturn = summary?.avg_net_return ?? summary?.avg_return
    const netProfitFactor = summary?.net_profit_factor ?? summary?.profit_factor
    const picksCount = data?.top_picks?.length ?? 0
    const settledPicks = (summary?.sniper_hits ?? 0) + (summary?.sniper_stops ?? 0)

    const currentParams: StrategyParams = useMemo(
        () => ({
            target_gain: targetGain,
            stop_loss: stopLoss,
            holding_days: holdingDays,
            commission_rate: commissionRate,
            tax_rate: taxRate,
            slippage_rate: slippageRate,
            days_ago: days,
        }),
        [targetGain, stopLoss, holdingDays, commissionRate, taxRate, slippageRate, days],
    )

    return (
        <div className="space-y-6 animate-fade-in">
            <ModelHealthBanner health={marketData?.model_health} />
            <div className="flex flex-col justify-between gap-4 md:flex-row md:items-center">
                <h2 className="text-2xl font-bold uppercase tracking-widest text-white">AI 回測報告</h2>

                <div className="flex flex-wrap items-center gap-3 gap-y-2">
                    <select value={selectedVersion} onChange={(event) => setSelectedVersion(event.target.value)} className="rounded-lg border border-dark-border bg-dark-card p-2 text-sm text-white outline-none focus:border-sniper-green focus:ring-sniper-green">
                        <option value="latest">最新模型</option>
                        {versions?.map((model) => (
                            <option key={model.version} value={model.version}>{model.version}</option>
                        ))}
                    </select>
                    {versionsError && !versions && (
                        <span className="text-xs text-red-300">模型清單載入失敗，只能使用最新模型。</span>
                    )}

                    <select value={days} onChange={(event) => setDays(Number(event.target.value))} className="rounded-lg border border-dark-border bg-dark-card p-2 text-sm text-white outline-none focus:border-sniper-green focus:ring-sniper-green">
                        <option value={10}>10 個交易日前</option>
                        <option value={30}>30 個交易日前</option>
                        <option value={60}>60 個交易日前</option>
                        <option value={90}>90 個交易日前</option>
                    </select>

                    <button type="button" onClick={runNow} disabled={loading} className="rounded-lg bg-sniper-green px-4 py-2 text-sm uppercase tracking-wider text-black transition-colors disabled:opacity-50">
                        {loading ? '執行中…' : '執行回測'}
                    </button>
                </div>
            </div>

            {/* Transaction Cost Settings Control Panel */}
            <div className="rounded-xl border border-dark-border bg-dark-card/50 backdrop-blur-md p-4">
                <div className="flex items-center justify-between cursor-pointer" onClick={() => setShowSettings(!showSettings)}>
                    <h3 className="font-semibold text-white flex items-center gap-2 text-sm">
                        ⚙️ 交易成本與策略參數設定
                        <span className="text-xs text-dark-muted font-normal">
                            (成本: {((commissionRate + taxRate + slippageRate) * 100).toFixed(2)}% | 策略: +{(targetGain * 100).toFixed(0)}% / -{(stopLoss * 100).toFixed(0)}%, {holdingDays}天)
                        </span>
                    </h3>
                    <button type="button" className="text-xs text-sniper-gold font-semibold hover:underline">
                        {showSettings ? '收合' : '展開變更'}
                    </button>
                </div>
                {showSettings && (
                    <div className="mt-4 border-t border-dark-border/40 pt-4 space-y-6 animate-fade-in">
                        {/* Section A: Transaction Friction */}
                        <div>
                            <h4 className="text-xs font-bold uppercase tracking-wider text-sniper-gold mb-3">💰 交易摩擦成本</h4>
                            <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
                                <div className="space-y-2">
                                    <label className="flex justify-between text-xs text-dark-muted font-medium">
                                        <span>買賣單邊手續費 (Commission)</span>
                                        <span className="text-white font-semibold">{(commissionRate * 100).toFixed(4)}%</span>
                                    </label>
                                    <input
                                        type="range"
                                        min={0}
                                        max={0.01}
                                        step={0.0001}
                                        value={commissionRate}
                                        onChange={(e) => setCommissionRate(Number(e.target.value))}
                                        className="w-full h-1.5 bg-dark-border rounded-lg appearance-none cursor-pointer accent-sniper-green"
                                    />
                                </div>
                                <div className="space-y-2">
                                    <label className="flex justify-between text-xs text-dark-muted font-medium">
                                        <span>證券交易稅率 (Transaction Tax)</span>
                                        <span className="text-white font-semibold">{(taxRate * 100).toFixed(2)}%</span>
                                    </label>
                                    <input
                                        type="range"
                                        min={0}
                                        max={0.01}
                                        step={0.0005}
                                        value={taxRate}
                                        onChange={(e) => setTaxRate(Number(e.target.value))}
                                        className="w-full h-1.5 bg-dark-border rounded-lg appearance-none cursor-pointer accent-sniper-green"
                                    />
                                </div>
                                <div className="space-y-2">
                                    <label className="flex justify-between text-xs text-dark-muted font-medium">
                                        <span>滑價成本設定 (Slippage)</span>
                                        <span className="text-white font-semibold">{(slippageRate * 100).toFixed(2)}%</span>
                                    </label>
                                    <input
                                        type="range"
                                        min={0}
                                        max={0.01}
                                        step={0.0005}
                                        value={slippageRate}
                                        onChange={(e) => setSlippageRate(Number(e.target.value))}
                                        className="w-full h-1.5 bg-dark-border rounded-lg appearance-none cursor-pointer accent-sniper-green"
                                    />
                                </div>
                            </div>
                        </div>

                        {/* Section B: Sniper Strategy Parameters */}
                        <div className="border-t border-dark-border/20 pt-4">
                            <h4 className="text-xs font-bold uppercase tracking-wider text-sniper-gold mb-3">🎯 狙擊策略參數</h4>
                            <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
                                <div className="space-y-2">
                                    <label className="flex justify-between text-xs text-dark-muted font-medium">
                                        <span>停利目標 (Target Gain)</span>
                                        <span className="text-white font-semibold">{(targetGain * 100).toFixed(0)}%</span>
                                    </label>
                                    <input
                                        type="range"
                                        min={0.01}
                                        max={0.50}
                                        step={0.01}
                                        value={targetGain}
                                        onChange={(e) => setTargetGain(Number(e.target.value))}
                                        className="w-full h-1.5 bg-dark-border rounded-lg appearance-none cursor-pointer accent-sniper-green"
                                    />
                                </div>
                                <div className="space-y-2">
                                    <label className="flex justify-between text-xs text-dark-muted font-medium">
                                        <span>停損閥值 (Stop Loss)</span>
                                        <span className="text-white font-semibold">{(stopLoss * 100).toFixed(0)}%</span>
                                    </label>
                                    <input
                                        type="range"
                                        min={0.01}
                                        max={0.50}
                                        step={0.01}
                                        value={stopLoss}
                                        onChange={(e) => setStopLoss(Number(e.target.value))}
                                        className="w-full h-1.5 bg-dark-border rounded-lg appearance-none cursor-pointer accent-sniper-green"
                                    />
                                </div>
                                <div className="space-y-2">
                                    <label className="flex justify-between text-xs text-dark-muted font-medium">
                                        <span>最大持股天數 (Holding Days)</span>
                                        <span className="text-white font-semibold">{holdingDays} 天</span>
                                    </label>
                                    <input
                                        type="range"
                                        min={1}
                                        max={90}
                                        step={1}
                                        value={holdingDays}
                                        onChange={(e) => setHoldingDays(Number(e.target.value))}
                                        className="w-full h-1.5 bg-dark-border rounded-lg appearance-none cursor-pointer accent-sniper-green"
                                    />
                                </div>
                            </div>
                        </div>
                    </div>
                )}
            </div>

            <StrategyLab currentParams={currentParams} />

            {requestError && (
                <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-red-500/50 bg-red-900/20 p-4 text-sm text-red-200">
                    <span>
                        回測沒有完成：{describeRequestError(requestError)}
                        {data && ' 以下是同一組參數稍早的結果。'}
                    </span>
                    <button type="button" onClick={runNow} className="rounded border border-red-500/50 px-3 py-1 text-xs font-semibold transition-colors hover:bg-red-500/10">
                        重試
                    </button>
                </div>
            )}

            {data && !isCurrent && (
                <div role="status" className="rounded-lg border border-yellow-500/30 bg-yellow-500/10 px-4 py-2 text-sm text-yellow-300">
                    參數已變更，以下仍是先前參數的結果，正在重新計算…
                </div>
            )}

            {!data ? (
                !requestError && (
                    <div className="rounded-xl border border-dark-border bg-dark-card p-8 text-center text-dark-muted">
                        回測執行中…
                    </div>
                )
            ) : data.error || data.error_code || !summary ? (
                <div className={`rounded-lg border border-red-500/50 bg-red-900/20 p-4 text-red-200 ${isCurrent ? '' : 'opacity-40'}`}>
                    {data.error || '這次回測沒有產生結果，伺服器沒有說明原因。'}
                </div>
            ) : (
                <div className={`space-y-6 transition-opacity duration-300 ${isCurrent ? '' : 'opacity-40'}`} aria-busy={!isCurrent}>
                    {data.model_temporal_scope === 'in_sample' && (
                        // Deliberately slate, not orange: ModelHealthBanner above already owns
                        // orange for "something is wrong with the model", and this is a different
                        // statement — the numbers are real, they just measure hindsight. Two
                        // identical orange blocks would train users to ignore both.
                        <div className="rounded-xl border border-slate-500/40 bg-slate-500/10 p-4 text-[11px] leading-relaxed text-slate-300">
                            <strong className="text-slate-100">這是「事後回顧」，不是預測能力的證據。</strong>
                            評分用的 AI 模型，其訓練資料涵蓋了這段被回測的期間 —— 也就是說模型在被評分之前，
                            就已經看過這段時間的結果。下面的數字衡量的是<strong className="text-slate-100">模型對看過的資料的辨識力</strong>，
                            不是它對未來的預測力。要得到真正的樣本外回測，需要為每個回測視窗訓練一個「當時的模型」。
                        </div>
                    )}
                    {/* Sample-size honesty is a separate fact from the temporal one, so it renders
                        unconditionally. Nesting it inside the banner above meant it would vanish
                        the moment a run reported as_of_model. */}
                    {(!!data.excluded_no_price_rows || !!data.excluded_no_data_at_as_of) && (
                        <div className="rounded-xl border border-dark-border bg-dark-card p-4 text-[11px] leading-relaxed text-dark-muted">
                            這次橫斷面實際只納入 <strong className="text-dark-text">{data.candidate_pool_size ?? 0}</strong> 檔。
                            {!!data.excluded_no_price_rows && (
                                <> 另有 <strong className="text-dark-text">{data.excluded_no_price_rows}</strong> 檔候選在資料庫裡完全沒有價格資料</>
                            )}
                            {!!data.excluded_no_data_at_as_of && (
                                <>{data.excluded_no_price_rows ? '，' : ' 有 '}
                                <strong className="text-dark-text">{data.excluded_no_data_at_as_of}</strong> 檔在 {data.simulated_date} 當日沒有可用的 K 棒</>
                            )}
                            ，皆已排除。樣本越薄，下面每個數字的不確定性越大。
                        </div>
                    )}
                    <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
                        {/* 1. Avg Net Return */}
                        <div className="rounded-xl border border-dark-border bg-dark-card p-4 shadow-lg relative overflow-hidden">
                            <div className="mb-1 flex items-center gap-1">
                                <p className="text-[10px] font-semibold uppercase tracking-wider text-dark-muted">平均淨報酬 (Net ROI)</p>
                                <Tooltip content="扣除交易手續費與稅金後的平均報酬率。"><Info size={12} className="text-dark-muted opacity-50" /></Tooltip>
                            </div>
                            <p className={`text-2xl font-bold ${netReturn == null ? 'text-dark-muted' : netReturn >= 0 ? 'text-red-500' : 'text-sniper-green'}`}>{formatRatio(netReturn, 2)}</p>
                            <p className="mt-1 text-[10px] text-dark-muted">原始報酬: {formatRatio(summary.avg_return, 2)}</p>
                        </div>

                        {/* 2. Net Win Rate */}
                        <div className="rounded-xl border border-dark-border bg-dark-card p-4 shadow-lg relative overflow-hidden">
                            <div className="mb-1 flex items-center gap-1">
                                <p className="text-[10px] font-semibold uppercase tracking-wider text-dark-muted">淨勝率 (Net Win Rate)</p>
                                <Tooltip content="扣除交易摩擦後報酬大於 0 的標的佔比。"><Info size={12} className="text-dark-muted opacity-50" /></Tooltip>
                            </div>
                            <p className="text-2xl font-bold text-blue-400">{formatRatio(summary.net_win_rate ?? summary.win_rate)}</p>
                            <p className="mt-1 text-[10px] text-dark-muted">原始勝率: {formatRatio(summary.win_rate)}{summary.win_rate != null && picksCount > 0 && ` (${Math.round(summary.win_rate * picksCount)}/${picksCount})`}</p>
                        </div>

                        {/* 3. Sniper Hit Rate */}
                        <div className="rounded-xl border border-dark-border bg-dark-card p-4 shadow-lg relative overflow-hidden">
                            <div className="mb-1 flex items-center gap-1">
                                <p className="text-[10px] font-semibold uppercase tracking-wider text-dark-muted">🎯 狙擊命中率</p>
                                <Tooltip content={`進場後先觸發 +${(targetGain * 100).toFixed(0)}% 停利目標 vs 先觸發 -${(stopLoss * 100).toFixed(0)}% 停損的比例。`}><Info size={12} className="text-dark-muted opacity-50" /></Tooltip>
                            </div>
                            {/* Without a single HIT or STOP there is no rate, not a rate of 0%. */}
                            <p className={`text-2xl font-bold ${(summary.sniper_hit_rate ?? 0) >= 0.5 ? 'text-sniper-gold' : 'text-dark-muted'}`}>{settledPicks > 0 ? formatRatio(summary.sniper_hit_rate) : UNKNOWN}</p>
                            <p className="mt-1 text-[10px] text-dark-muted">HIT {formatNumber(summary.sniper_hits, 0)} / STOP {formatNumber(summary.sniper_stops, 0)}</p>
                        </div>

                        {/* 4. Sharpe Ratio */}
                        <div className="rounded-xl border border-dark-border bg-dark-card p-4 shadow-lg relative overflow-hidden">
                            <div className="mb-1 flex items-center gap-1">
                                <p className="text-[10px] font-semibold uppercase tracking-wider text-dark-muted">報酬風險比 (單期)</p>
                                <Tooltip content="本期 Top picks 淨報酬的平均 ÷ 標準差（單期、未年化、未扣無風險利率）。數值越高代表報酬相對其波動越穩定；與年化夏普值不可直接比較。"><Info size={12} className="text-dark-muted opacity-50" /></Tooltip>
                            </div>
                            <p className={`text-2xl font-bold ${(summary.sharpe_ratio ?? 0) >= 1.0 ? 'text-purple-400' : 'text-dark-muted'}`}>{formatNumber(summary.sharpe_ratio, 2)}</p>
                            <p className="mt-1 text-[10px] text-dark-muted">平均淨報酬 / 標準差（單期）</p>
                        </div>

                        {/* 5. Net Profit Factor */}
                        <div className="rounded-xl border border-dark-border bg-dark-card p-4 shadow-lg relative overflow-hidden">
                            <div className="mb-1 flex items-center gap-1">
                                <p className="text-[10px] font-semibold uppercase tracking-wider text-dark-muted">淨獲利因子</p>
                                <Tooltip content="淨總獲利 ÷ 淨總虧損。大於 1.5 代表策略具備明顯交易優勢。"><Info size={12} className="text-dark-muted opacity-50" /></Tooltip>
                            </div>
                            <p className={`text-2xl font-bold ${(netProfitFactor ?? 0) >= 1.5 ? 'text-sniper-green' : 'text-dark-muted'}`}>{formatNumber(netProfitFactor, 2)}</p>
                            <p className="mt-1 text-[10px] text-dark-muted">原始因子: {formatNumber(summary.profit_factor, 2)}</p>
                        </div>

                        {/* 6. Worst Drawdown */}
                        <div className="rounded-xl border border-dark-border bg-dark-card p-4 shadow-lg relative overflow-hidden">
                            <div className="mb-1 flex items-center gap-1">
                                <p className="text-[10px] font-semibold uppercase tracking-wider text-dark-muted">最差單股回撤</p>
                                <Tooltip content="所有 Top Picks 中，表現最差的個股在持股期間的最大下跌百分比。"><Info size={12} className="text-dark-muted opacity-50" /></Tooltip>
                            </div>
                            <p className="text-2xl font-bold text-red-400">{formatNumber(summary.worst_drawdown)}{summary.worst_drawdown != null && '%'}</p>
                            <p className="mt-1 text-[10px] text-dark-muted">平均回撤: {formatNumber(summary.avg_max_drawdown)}{summary.avg_max_drawdown != null && '%'}</p>
                        </div>
                    </div>

                    <div>
                        <ErrorBoundary>
                        <Suspense fallback={<div className="rounded-xl border border-dark-border bg-dark-card p-6 text-dark-muted">Loading chart...</div>}>
                            {data.history && data.history.length > 0 ? <BacktestEquityChart history={data.history} /> : null}
                        </Suspense>
                        </ErrorBoundary>

                        {data.top_picks && data.top_picks.length > 0 && (
                            <BacktestTable picks={data.top_picks} />
                        )}
                    </div>
                </div>
            )}
        </div>
    )
}

export default Backtest
