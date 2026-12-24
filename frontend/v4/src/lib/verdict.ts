/**
 * verdict.ts — single source of truth for the non-directive, model-health-gated
 * grade shown on stock detail views, plus the canonical Traditional-Chinese
 * signal labels shared across dashboard components.
 *
 * Honesty invariant (adversarially reviewed):
 *   - status === 'unavailable' ⇒ suppress the directive grade (AI 尚未訓練) —
 *     there is no model to grade with, and that is not the stock's fault. A loaded model
 *     without recorded metrics (reason 'no_metrics') is AI 未經評估 instead.
 *   - no probability from a working model ⇒ 資料不足 — the stock's side is missing.
 *   - status === 'degraded'    ⇒ SHOW the grade + a qualifier caption —
 *     never hide a true number just because the model is weak.
 *   - status === 'ok' (or unset) ⇒ grade, no caption.
 *
 * Wording below is PROVISIONAL — copy will be tuned on review.
 */

export interface SignalFlags {
    squeeze: boolean
    golden_cross: boolean
    volume_spike: boolean
}

// `golden_cross` is only the API's name: the flag is true on every day with K above D and K below
// 80, not on the day of a crossing (docs/specs/data-freshness-and-failures.md rule 15).
export const SIGNAL_LABELS: Record<keyof SignalFlags, { label: string; plain: string }> = {
    squeeze: { label: '低波壓縮', plain: '波動收斂，常醞釀較大行情（方向未定）。' },
    golden_cross: {
        label: 'KD 偏多',
        plain: 'KD 的 K 值在 D 值之上，且 K 低於 80。這是可以持續很多天的狀態，不代表當天剛發生交叉。',
    },
    volume_spike: { label: '爆量', plain: '成交量明顯放大（>1.5×），資金開始關注。' },
}

/** The signals that are on, in one order for all views. */
export function firedSignals(
    signals: Partial<SignalFlags> | null | undefined,
): { key: keyof SignalFlags; label: string; plain: string }[] {
    return (Object.keys(SIGNAL_LABELS) as (keyof SignalFlags)[])
        .filter((key) => signals?.[key] === true)
        .map((key) => ({ key, ...SIGNAL_LABELS[key] }))
}

export type ModelHealthStatus = 'unavailable' | 'degraded' | 'ok'

export interface Grade {
    text: string
    color: string
    caption?: string
}

export function deriveGrade(
    aiProbability: number | null,
    status?: ModelHealthStatus,
    reason?: string | null,
): Grade | null {
    const muted = 'bg-dark-border text-dark-muted border-dark-border'
    if (status === 'unavailable') {
        return { text: reason === 'no_metrics' ? 'AI 未經評估' : 'AI 尚未訓練', color: muted }
    }
    if (aiProbability == null) return { text: '資料不足', color: muted }

    let grade: Grade
    if (aiProbability >= 70) {
        grade = { text: 'AI 機率偏高', color: 'bg-sniper-green/10 text-sniper-green border-sniper-green/20' }
    } else if (aiProbability >= 50) {
        grade = { text: 'AI 機率中等', color: 'bg-yellow-500/10 text-yellow-500 border-yellow-500/20' }
    } else {
        grade = { text: 'AI 機率偏低', color: 'bg-red-500/10 text-red-500 border-red-500/20' }
    }

    if (status === 'degraded') {
        grade = { ...grade, caption: '模型辨識力不足，僅供參考' }
    }

    return grade
}
