import { render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import CandidateRow from '../dashboard/CandidateRow'
import type { StockCandidate } from '../../hooks/useDashboardData'

const mockUseSparkline = vi.hoisted(() => vi.fn())
vi.mock('../../hooks/useSparkline', () => ({ useSparkline: mockUseSparkline }))

const createStock = (overrides: Partial<StockCandidate> = {}): StockCandidate => ({
    ticker: '2330.TW',
    name: 'TSMC',
    price: 1000,
    change_percent: 1.5,
    rise_score: 85,
    ai_prob: 75,
    v4_signals: {
        squeeze: false,
        golden_cross: false,
        volume_spike: false,
        rsi: 0,
        macd_diff: 0,
        rel_vol: 0,
    },
    ...overrides,
})

describe('CandidateRow', () => {
    beforeEach(() => {
        mockUseSparkline.mockReset()
        mockUseSparkline.mockReturnValue({ data: [], loading: false })
    })

    it('renders enriched squeeze signal from v4 meta', () => {
        render(
            <CandidateRow
                stock={createStock({
                    v4_signals: {
                        squeeze: true,
                        golden_cross: false,
                        volume_spike: false,
                        rsi: 51,
                        macd_diff: 1.2,
                        rel_vol: 1.1,
                    },
                })}
                isSelected={false}
                onSelect={() => {}}
                rowHeight={50}
            />,
        )

        expect(screen.getByText('2330.TW')).toBeInTheDocument()
        expect(screen.getByText('TSMC')).toBeInTheDocument()
        expect(screen.getByText('低波壓縮')).toBeInTheDocument()
    })

    it('renders enriched golden cross signal from v4 meta', () => {
        render(
            <CandidateRow
                stock={createStock({
                    v4_signals: {
                        squeeze: false,
                        golden_cross: true,
                        volume_spike: false,
                        rsi: 49,
                        macd_diff: 0.8,
                        rel_vol: 1.0,
                    },
                })}
                isSelected={false}
                onSelect={() => {}}
                rowHeight={50}
            />,
        )

        expect(screen.getByText('KD 偏多')).toBeInTheDocument()
    })

    it('shows a signal of list and meta once, and counts the hidden ones', () => {
        render(
            <CandidateRow
                stock={createStock({
                    signals: { squeeze: true, golden_cross: true, volume_spike: false },
                    v4_signals: {
                        squeeze: true,
                        golden_cross: true,
                        volume_spike: false,
                        rsi: 55,
                        macd_diff: 1.7,
                        rel_vol: 1.3,
                    },
                })}
                isSelected={false}
                onSelect={() => {}}
                rowHeight={50}
            />,
        )

        expect(screen.getByText('低波壓縮')).toBeInTheDocument()
        expect(screen.getByText('+1')).toHaveAttribute('title', '另有：KD 偏多')
    })

    it('uses the signals of the candidate list while meta is missing', () => {
        render(
            <CandidateRow
                stock={createStock({
                    v4_signals: undefined,
                    signals: { squeeze: false, golden_cross: false, volume_spike: true },
                })}
                isSelected={false}
                onSelect={() => {}}
                rowHeight={50}
            />,
        )
        expect(screen.getByText('爆量')).toBeInTheDocument()
    })

    it('shows a dash for an unknown price, change and score, never 0', () => {
        render(
            <CandidateRow
                stock={createStock({ price: null, change_percent: null, rise_score: null, signals: null, v4_signals: undefined })}
                isSelected={false}
                onSelect={() => {}}
                rowHeight={50}
            />,
        )
        expect(screen.getAllByText('—')).toHaveLength(3)
        expect(screen.queryByText(/0\.0/)).not.toBeInTheDocument()
    })

    it('asks for its own sparkline when meta sent an empty one', () => {
        const line = [{ date: '2026-01-01', close: 1 }, { date: '2026-01-02', close: 2 }]
        mockUseSparkline.mockReturnValue({ data: line, loading: false })
        const { container } = render(
            <CandidateRow stock={createStock({ sparkline: [] })} isSelected={false} onSelect={() => {}} rowHeight={50} />,
        )
        expect(mockUseSparkline).toHaveBeenLastCalledWith('2330.TW')
        expect(container.querySelector('svg')).not.toBeNull()
    })

    it('does not ask for a sparkline that meta already sent', () => {
        const line = [{ date: '2026-01-01', close: 1 }, { date: '2026-01-02', close: 2 }]
        render(<CandidateRow stock={createStock({ sparkline: line })} isSelected={false} onSelect={() => {}} rowHeight={50} />)
        expect(mockUseSparkline).toHaveBeenLastCalledWith(null)
    })

    it('renders N/A for an unavailable (null) AI probability instead of 0.0%', () => {
        render(
            <CandidateRow
                stock={createStock({ ai_prob: null })}
                isSelected={false}
                onSelect={() => {}}
                rowHeight={50}
            />,
        )

        expect(screen.getByText('N/A')).toBeInTheDocument()
        expect(screen.queryByText('0.0%')).not.toBeInTheDocument()
    })
})
