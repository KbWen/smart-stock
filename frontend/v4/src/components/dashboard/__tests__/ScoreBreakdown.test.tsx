/**
 * ScoreBreakdown — explainable screening tests (docs/specs/explainable-screening.md).
 * The AI number must be qualified by model_health; fired signals get plain-language
 * chips; nothing is fabricated.
 */
import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import ScoreBreakdown from '../ScoreBreakdown'

const SCORES = { total: 72.5, trend: 30, momentum: 20, volatility: 15 }

describe('ScoreBreakdown — explainable screening', () => {
    it('qualifies the AI number when the model is degraded', () => {
        render(
            <ScoreBreakdown
                scores={SCORES}
                aiProbability={41}
                modelHealth={{ status: 'degraded', message: 'AI 模型辨識力不足（買/強買為 0）。' }}
            />,
        )
        expect(screen.getByText(/辨識力不足/)).toBeTruthy()
    })

    it('shows the demo-mode qualifier when the model is unavailable (no message)', () => {
        render(<ScoreBreakdown scores={SCORES} aiProbability={null} modelHealth={{ status: 'unavailable' }} />)
        expect(screen.getByText(/示範模式/)).toBeTruthy()
    })

    it('shows NO qualifier when the model is healthy', () => {
        render(<ScoreBreakdown scores={SCORES} aiProbability={62} modelHealth={{ status: 'ok' }} />)
        expect(screen.queryByText(/辨識力不足/)).toBeNull()
        expect(screen.queryByText(/示範模式/)).toBeNull()
    })

    it('renders plain-language chips for fired signals only', () => {
        render(
            <ScoreBreakdown
                scores={SCORES}
                aiProbability={50}
                signals={{ squeeze: false, golden_cross: true, volume_spike: true }}
            />,
        )
        expect(screen.getByText('KD 偏多')).toBeTruthy()
        expect(screen.getByText('爆量')).toBeTruthy()
        expect(screen.queryByText('低波壓縮')).toBeNull() // not fired
        expect(screen.getByText(/非經驗證的個別勝率/)).toBeTruthy()
    })

    it('renders N/A honestly when AI probability is null', () => {
        render(<ScoreBreakdown scores={SCORES} aiProbability={null} />)
        expect(screen.getByText('N/A')).toBeTruthy()
    })

    /*
     * docs/specs/unknown-is-not-zero-ml-features.md AC7. The N/A tooltip used to assert one
     * cause ("no model trained yet") for every missing number — the same mistake the model-health
     * chip made before it was keyed on a machine reason. A stock whose history is too short would
     * have been told to run train_ai.py, which would not have helped.
     */
    it('explains a short-history refusal instead of blaming the model', () => {
        render(
            <ScoreBreakdown scores={SCORES} aiProbability={null} aiUnavailableReason="insufficient_history" />,
        )
        fireEvent.mouseEnter(screen.getByText('N/A').parentElement!)
        expect(screen.getByText(/歷史資料不足/)).toBeTruthy()
        expect(screen.queryByText(/尚未訓練 AI 模型/)).toBeNull()
    })

    it('falls back to the untrained-model wording when no reason is given', () => {
        render(<ScoreBreakdown scores={SCORES} aiProbability={null} />)
        fireEvent.mouseEnter(screen.getByText('N/A').parentElement!)
        expect(screen.getByText(/尚未訓練 AI 模型/)).toBeTruthy()
        expect(screen.queryByText(/歷史資料不足/)).toBeNull()
    })

    /*
     * The backend cannot attribute the cause on the cached-DB branch, which serves most requests
     * for six hours after a recalculation. Without this the panel told the user to run train_ai.py
     * while rendering model_health "ok" eight lines below — advice that cannot work, in the
     * majority case. Review caught it; both reviewers flagged the same contradiction.
     */
    it('does not blame the model when model_health says the model is fine', () => {
        render(<ScoreBreakdown scores={SCORES} aiProbability={null} modelHealth={{ status: 'ok' }} />)
        fireEvent.mouseEnter(screen.getByText('N/A').parentElement!)
        expect(screen.queryByText(/尚未訓練 AI 模型/)).toBeNull()
        expect(screen.getByText(/模型本身是正常的/)).toBeTruthy()
    })

    it('still prefers the specific reason over the generic model-ok wording', () => {
        render(
            <ScoreBreakdown
                scores={SCORES}
                aiProbability={null}
                aiUnavailableReason="insufficient_history"
                modelHealth={{ status: 'ok' }}
            />,
        )
        fireEvent.mouseEnter(screen.getByText('N/A').parentElement!)
        expect(screen.getByText(/歷史資料不足/)).toBeTruthy()
    })

    // docs/specs/data-freshness-and-failures.md rule 15
    it('explains KD 偏多 as a state and not as a crossing', () => {
        render(
            <ScoreBreakdown
                scores={SCORES}
                aiProbability={50}
                signals={{ squeeze: false, golden_cross: true, volume_spike: false }}
            />,
        )
        fireEvent.mouseEnter(screen.getByText('KD 偏多').parentElement!)
        expect(screen.getByRole('tooltip')).toHaveTextContent(/K 值在 D 值之上，且 K 低於 80/)
        expect(screen.getByRole('tooltip')).toHaveTextContent(/不代表當天剛發生交叉/)
    })

    // rule 10
    it('shows dashes for missing scores, and says that signals are unknown, not absent', () => {
        render(
            <ScoreBreakdown
                scores={{ total: null, trend: null, momentum: null, volatility: null }}
                aiProbability={null}
                signals={null}
            />,
        )
        expect(screen.getAllByText('—', { exact: false }).length).toBeGreaterThanOrEqual(4)
        expect(screen.queryByText(/0\.0/)).toBeNull()
        expect(screen.getByText(/指標資料不足/)).toBeTruthy()
    })

    /* docs/specs/unknown-is-not-zero-indicators.md, rule 8 */
    it.each([
        ['no_price_movement', /近期價格沒有變動，指標無法計算/],
        ['insufficient_history', /歷史資料不足 20 個交易日/],
    ] as const)('says why there is no score: %s', (reason, text) => {
        render(
            <ScoreBreakdown
                scores={{ total: null, trend: 20, momentum: null, volatility: null }}
                scoreUnavailableReason={reason}
                aiProbability={null}
            />,
        )
        expect(screen.getByText(text)).toBeTruthy()
        expect(screen.getAllByText('—').length).toBeGreaterThan(0)
        expect(screen.queryByText('0.0')).toBeNull()
    })

    it('does not advise a training for a stock whose price stands still', () => {
        render(
            <ScoreBreakdown
                scores={{ total: null, trend: 20, momentum: null, volatility: null }}
                scoreUnavailableReason="no_price_movement"
                aiProbability={null}
                modelHealth={{ status: 'ok' }}
            />,
        )
        fireEvent.mouseEnter(screen.getByText('N/A'))
        expect(screen.getByText(/模型需要的指標算不出來/)).toBeTruthy()
        expect(screen.queryByText(/train_ai/)).toBeNull()
    })
})
