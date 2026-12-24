import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import CandidateTable from '../dashboard/CandidateTable'
import type { StockCandidate } from '../../hooks/useDashboardData'

vi.mock('../dashboard/CandidateRow', () => ({
    default: ({ stock }: { stock: StockCandidate }) => <div data-testid="row">{stock.ticker}</div>,
}))

const stock = (ticker: string, change_percent: number | null): StockCandidate =>
    ({ ticker, name: null, price: 1, change_percent, rise_score: 1, ai_prob: null })

describe('CandidateTable', () => {
    it('sorts an unknown change last in both directions, not as 0%', () => {
        render(<CandidateTable stocks={[stock('none', null), stock('up', 2), stock('down', -2)]} onSelect={() => {}} />)
        const order = () => screen.getAllByTestId('row').map((el) => el.textContent)
        fireEvent.click(screen.getByText(/漲跌/))
        expect(order()).toEqual(['up', 'down', 'none'])
        fireEvent.click(screen.getByText(/漲跌/))
        expect(order()).toEqual(['down', 'up', 'none'])
    })
})
