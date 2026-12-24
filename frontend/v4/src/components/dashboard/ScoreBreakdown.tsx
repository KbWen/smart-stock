import React, { useEffect, useRef, useState } from 'react'
import { AlertTriangle } from 'lucide-react'
import Tooltip from '../Tooltip'
import { formatNumber } from '../../lib/format'
import { firedSignals } from '../../lib/verdict'
import type { SignalFlags } from '../../lib/verdict'

export interface ScoreModelHealth {
    status: 'unavailable' | 'degraded' | 'ok'
    message?: string
    version?: string
}

export type ScoreUnavailableReason = 'no_price_movement' | 'insufficient_history'

interface ScoreBreakdownProps {
    scores: {
        total: number | null
        trend: number | null
        momentum: number | null
        volatility: number | null
    } | null
    /** Why there is no total score. */
    scoreUnavailableReason?: ScoreUnavailableReason | null
    aiProbability: number | null
    aiUnavailableReason?: 'insufficient_history' | null
    /** null = no indicators stored for this stock, which is not the same as no signal. */
    signals?: SignalFlags | null
    modelHealth?: ScoreModelHealth | null
}

// Plain-language explanations — the point of epic #3 (novices won't hover).
const SUBSCORE_CAPTION: Record<'trend' | 'momentum' | 'volatility', string> = {
    trend: '均線多頭排列與斜率的強度',
    momentum: 'RSI／MACD 等動能指標的強度',
    volatility: '波動結構（壓縮或擴張）的評分',
}

function healthCaption(h: ScoreModelHealth): string {
    if (h.message) return h.message
    // Without a message we do not know WHICH degraded cause applies, and asserting "辨識力不足"
    // is a specific claim that may be false (the metrics may simply be untrustworthy). Say only
    // what is actually known.
    return h.status === 'unavailable' ? '示範模式 · AI 尚未訓練' : 'AI 模型狀態需注意，僅供參考'
}

function useCountUp(target: number, duration = 1000): number {
    const [display, setDisplay] = useState(0)
    const rafRef = useRef<number | null>(null)
    const startRef = useRef<number | null>(null)
    const fromRef = useRef(0)

    useEffect(() => {
        fromRef.current = display
        startRef.current = null
        if (rafRef.current !== null) cancelAnimationFrame(rafRef.current)
        const animate = (timestamp: number) => {
            if (startRef.current === null) startRef.current = timestamp
            const elapsed = timestamp - startRef.current
            const progress = Math.min(elapsed / duration, 1)
            const eased = 1 - Math.pow(1 - progress, 3)
            setDisplay(parseFloat((fromRef.current + (target - fromRef.current) * eased).toFixed(1)))
            if (progress < 1) rafRef.current = requestAnimationFrame(animate)
        }
        rafRef.current = requestAnimationFrame(animate)
        return () => {
            if (rafRef.current !== null) cancelAnimationFrame(rafRef.current)
        }
    // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [target, duration])

    return display
}

// Why there is no AI number. The old copy asserted a single cause ("no model trained yet"),
// which is wrong for a stock whose history is simply too short — the same mistake the model-health
// chip made before it was keyed on a machine reason. Text lives here; the API sends only the token.
const AI_UNAVAILABLE_TOOLTIP: Record<string, string> = {
    insufficient_history:
        '這檔股票的歷史資料不足 250 個交易日，年線距離、年線斜率這類長週期特徵算不出來。' +
        '本專案選擇不預測，而不是用 0 補一個看起來合理的數字 —— 技術分數仍正常運作。',
}
const AI_UNAVAILABLE_NO_MODEL = '尚未訓練 AI 模型，技術分數仍正常運作。執行 train_ai.py 即可啟用。'
// The backend cannot always attribute the cause -- the cached-DB branch of /api/v4/stock does not
// load price history, and that branch serves most requests. But when model_health says the model is
// fine, we can at least refuse to blame it: telling someone to run train_ai.py for a stock whose
// model is loaded and healthy is advice that cannot work. Say what is known, name no cause.
const AI_UNAVAILABLE_MODEL_OK =
    '這檔股票目前沒有 AI 機率。模型本身是正常的，所以缺的是這檔股票這一側的條件（最常見的是歷史資料長度不足），' +
    '重新訓練不會有幫助。技術分數仍正常運作。'

const AI_UNAVAILABLE_NO_MOVEMENT =
    '這檔股票近期價格沒有變動，模型需要的指標算不出來，所以不預測。重新訓練不會有幫助。'

const SCORE_UNAVAILABLE: Record<ScoreUnavailableReason, string> = {
    no_price_movement: '近期價格沒有變動，指標無法計算',
    insufficient_history: '歷史資料不足 20 個交易日，指標無法計算',
}

function aiUnavailableText(
    reason: string | null | undefined,
    modelStatus: string | undefined,
    scoreReason: ScoreUnavailableReason | null | undefined,
): string {
    if (scoreReason === 'no_price_movement' && modelStatus === 'ok') return AI_UNAVAILABLE_NO_MOVEMENT
    if (reason && AI_UNAVAILABLE_TOOLTIP[reason]) return AI_UNAVAILABLE_TOOLTIP[reason]
    if (modelStatus === 'ok') return AI_UNAVAILABLE_MODEL_OK
    return AI_UNAVAILABLE_NO_MODEL
}

const ScoreBreakdown: React.FC<ScoreBreakdownProps> = ({
    scores, scoreUnavailableReason, aiProbability, aiUnavailableReason, signals, modelHealth,
}) => {
    const displayProb = useCountUp(aiProbability ?? 0)
    const aiUnhealthy = !!modelHealth && modelHealth.status !== 'ok'

    const fired = firedSignals(signals)

    const renderProgressBar = (
        key: 'trend' | 'momentum' | 'volatility',
        label: string,
        value: number | null | undefined,
        max: number,
        colorClass: string,
    ) => {
        const percentage = Math.min(100, Math.max(0, ((value ?? 0) / max) * 100))
        return (
            <div className="mb-1">
                <div className="mb-1 flex justify-between text-[11px] uppercase tracking-wider font-bold">
                    <span className="text-dark-muted">{label}</span>
                    <span className="text-white">
                        {formatNumber(value)} <span className="font-normal text-dark-muted">/ {max}</span>
                    </span>
                </div>
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-dark-bg/50 border border-white/5">
                    <div className={`h-full rounded-full transition-all duration-500 ${colorClass}`} style={{ width: `${percentage}%` }} />
                </div>
                <div className="mt-1 text-[10px] leading-tight text-dark-muted">{SUBSCORE_CAPTION[key]}</div>
            </div>
        )
    }

    return (
        <div className="space-y-6">
            <div className="grid grid-cols-2 gap-4 rounded-lg border border-dark-border bg-dark-bg/50 p-4 shadow-inner">
                <div>
                    <div className="mb-1 text-[10px] uppercase tracking-wider font-bold text-dark-muted">技術總分</div>
                    <div className="text-3xl font-bold font-mono text-sniper-green">{formatNumber(scores?.total)}</div>
                    {scores?.total == null && scoreUnavailableReason && (
                        <div className="mt-1 text-[10px] leading-tight text-dark-muted">
                            {SCORE_UNAVAILABLE[scoreUnavailableReason]}
                        </div>
                    )}
                </div>
                <div>
                    <div className="mb-1 text-[10px] uppercase tracking-wider font-bold text-dark-muted">AI 預測機率</div>
                    <div className="text-3xl font-bold font-mono text-sniper-gold">
                        {aiProbability == null ? (
                            <Tooltip content={aiUnavailableText(aiUnavailableReason, modelHealth?.status, scoreUnavailableReason)}>
                                <span className="cursor-help border-b border-dashed border-dark-muted/40">N/A</span>
                            </Tooltip>
                        ) : `${(displayProb ?? 0).toFixed(1)}%`}
                    </div>
                    {/* Honest qualifier: never show the AI number as reliable when the model isn't. */}
                    {aiUnhealthy && modelHealth && (
                        <div className="mt-1 flex items-start gap-1 text-[10px] leading-tight text-yellow-400/90">
                            <AlertTriangle size={11} className="mt-0.5 shrink-0" />
                            <span>{healthCaption(modelHealth)}</span>
                        </div>
                    )}
                </div>
            </div>

            {/* Explainable signals — which technical factors fired, in plain language. */}
            {signals === null && (
                <p className="rounded-lg border border-dark-border bg-dark-bg/40 p-3 text-xs text-dark-muted">
                    技術訊號：指標資料不足，無法判斷。
                </p>
            )}
            {fired.length > 0 && (
                <div className="rounded-lg border border-dark-border bg-dark-bg/40 p-3">
                    <div className="mb-2 text-[10px] uppercase tracking-wider font-bold text-dark-muted">觸發的技術訊號</div>
                    <div className="flex flex-wrap gap-2">
                        {fired.map(({ key, label, plain }) => (
                            <Tooltip key={key} content={plain}>
                                <span className="cursor-help rounded-full border border-sniper-green/30 bg-sniper-green/10 px-2.5 py-1 text-xs font-medium text-sniper-green">
                                    {label}
                                </span>
                            </Tooltip>
                        ))}
                    </div>
                    <p className="mt-2 text-[10px] leading-tight text-dark-muted">
                        這些是構成分數的技術因子，<strong className="text-dark-text">非經驗證的個別勝率</strong>；僅供研究參考。
                    </p>
                </div>
            )}

            <div className="rounded-lg bg-dark-border/10 p-4 space-y-4">
                {renderProgressBar('trend', '趨勢', scores?.trend, 40, 'bg-blue-500 shadow-[0_0_10px_rgba(59,130,246,0.5)]')}
                {renderProgressBar('momentum', '動能', scores?.momentum, 30, 'bg-purple-500 shadow-[0_0_10px_rgba(168,85,247,0.5)]')}
                {renderProgressBar('volatility', '波動', scores?.volatility, 30, 'bg-yellow-500 shadow-[0_0_10px_rgba(234,179,8,0.5)]')}
            </div>
        </div>
    )
}

export default React.memo(ScoreBreakdown)
