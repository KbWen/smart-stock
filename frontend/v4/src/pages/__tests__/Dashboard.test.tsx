/**
 * Dashboard — tests the two net-new first-run behaviors (v1 #3):
 *   AC1: the 示範模式 demo badge appears iff the AI model is unavailable.
 *   AC4: the full-market sync is gated behind a window.confirm.
 *
 * useDashboardData and the lazy/heavy children are mocked so the test isolates
 * Dashboard's own badge + sync-confirm logic.
 */
import { render, screen, fireEvent } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi, beforeEach } from 'vitest'

const mockTriggerSync = vi.fn()
const mockUseDashboardData = vi.hoisted(() => vi.fn())

vi.mock('../../hooks/useDashboardData', () => ({ useDashboardData: mockUseDashboardData }))
vi.mock('../../components/dashboard/MarketStatusHeader', () => ({ default: () => <div>market-header</div> }))
vi.mock('../../components/StockList', () => ({ default: () => <div>stock-list</div> }))
vi.mock('../../components/SniperCard', () => ({ default: () => <div>sniper-card</div> }))

import Dashboard from '../Dashboard'
import type { SyncStatus } from '../../hooks/useSyncStatus'

const SYNC_IDLE: SyncStatus = {
    isSyncing: false,
    total: 0,
    current: 0,
    failedCount: 0,
    currentTicker: '',
    lastResult: null,
    startError: null,
    progressUnreadable: false,
}

const baseState = (overrides: Record<string, unknown> = {}) => ({
    market: null,
    modelHealth: null,
    isLoading: false,
    marketError: null,
    riskColorClass: '',
    priceDate: '2026-06-19',
    isPriceOld: false,
    calculatedAt: '2026-06-20 10:00:12.345678',
    syncStatus: SYNC_IDLE,
    triggerSync: mockTriggerSync,
    ...overrides,
})

describe('Dashboard — demo-mode badge (AC1)', () => {
    beforeEach(() => {
        mockUseDashboardData.mockReset()
        mockTriggerSync.mockReset()
        // Collapse the novice guide so these tests isolate Dashboard's own badge.
        try { localStorage.setItem('novice_guide_dismissed', '1') } catch { /* ignore */ }
    })

    it('shows the 示範模式 badge when the AI model is unavailable', async () => {
        mockUseDashboardData.mockReturnValue(baseState({ modelHealth: { status: 'unavailable', message: '模型尚未訓練' } }))
        render(<MemoryRouter><Dashboard /></MemoryRouter>)
        expect(await screen.findByText(/示範模式/)).toBeInTheDocument()
    })

    it('hides the 示範模式 badge when the model is ok', async () => {
        mockUseDashboardData.mockReturnValue(baseState({ modelHealth: { status: 'ok', message: '' } }))
        render(<MemoryRouter><Dashboard /></MemoryRouter>)
        await screen.findByText('同步資料庫')
        expect(screen.queryByText(/示範模式/)).not.toBeInTheDocument()
    })
})

describe('Dashboard — sync confirm gate (AC4)', () => {
    beforeEach(() => {
        mockUseDashboardData.mockReset()
        mockTriggerSync.mockReset()
        // Collapse the novice guide so these tests isolate Dashboard's own badge.
        try { localStorage.setItem('novice_guide_dismissed', '1') } catch { /* ignore */ }
    })

    it('triggers a full-market sync only after the user confirms', async () => {
        mockUseDashboardData.mockReturnValue(baseState())
        const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(true)
        render(<MemoryRouter><Dashboard /></MemoryRouter>)
        fireEvent.click(await screen.findByText('同步資料庫'))
        expect(confirmSpy).toHaveBeenCalledTimes(1)
        expect(mockTriggerSync).toHaveBeenCalledTimes(1)
        confirmSpy.mockRestore()
    })

    it('does not sync when the user cancels the confirm', async () => {
        mockUseDashboardData.mockReturnValue(baseState())
        const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(false)
        render(<MemoryRouter><Dashboard /></MemoryRouter>)
        fireEvent.click(await screen.findByText('同步資料庫'))
        expect(mockTriggerSync).not.toHaveBeenCalled()
        confirmSpy.mockRestore()
    })
})

// docs/specs/data-freshness-and-failures.md rules 5 and 6
describe('Dashboard — freshness and sync result', () => {
    beforeEach(() => {
        mockUseDashboardData.mockReset()
        try { localStorage.setItem('novice_guide_dismissed', '1') } catch { /* ignore */ }
    })

    const show = (overrides: Record<string, unknown>) => {
        mockUseDashboardData.mockReturnValue(baseState(overrides))
        render(<MemoryRouter><Dashboard /></MemoryRouter>)
    }

    it('names price date and calculation time separately, without seconds', () => {
        show({})
        expect(screen.getByText('股價日期 2026-06-19')).toBeInTheDocument()
        expect(screen.getByText('分數計算於 2026-06-20 10:00')).toBeInTheDocument()
        expect(screen.queryByText(/未知/)).not.toBeInTheDocument()
        expect(screen.queryByText(/股價更新至/)).not.toBeInTheDocument()
    })

    it('shows a dash and no judgement when the price date is missing', () => {
        show({ priceDate: undefined })
        expect(screen.getByText('股價日期 —')).toBeInTheDocument()
        expect(screen.queryByText(/股價更新至/)).not.toBeInTheDocument()
    })

    it('says that prices are old', () => {
        show({ isPriceOld: true })
        expect(screen.getByText(/股價更新至 2026-06-19，之後已有新的交易日/)).toBeInTheDocument()
    })

    it.each([
        ['ok', 0, '上次同步完成，共 1800 檔。'],
        ['partial', 37, '上次同步部分完成：1800 檔中有 37 檔失敗，那些股票仍是舊資料。'],
        ['failed', 1800, '上次同步失敗：1800 檔中有 1800 檔失敗，資料可能沒有更新。'],
        ['failed', 0, '上次同步失敗，資料可能沒有更新。請查看伺服器紀錄後再試。'],
        ['unknown', 3, '同步已結束，伺服器沒有回報結果（1800 檔中有 3 檔失敗）。'],
    ])('keeps the result %s with %i failures on screen', (lastResult, failedCount, text) => {
        show({ syncStatus: { ...SYNC_IDLE, lastResult, failedCount, total: 1800 } })
        expect(screen.getByRole('status')).toHaveTextContent(text)
    })

    it('shows nothing about a sync before the first one', () => {
        show({})
        expect(screen.queryByRole('status')).not.toBeInTheDocument()
    })

    it('hides the last result while the next sync runs', () => {
        show({ syncStatus: { ...SYNC_IDLE, isSyncing: true, lastResult: 'failed' } })
        expect(screen.queryByText(/上次同步/)).not.toBeInTheDocument()
    })

    it('shows a refused start next to the last result', () => {
        show({ syncStatus: { ...SYNC_IDLE, lastResult: 'partial', failedCount: 2, total: 9, startError: '請求太頻繁，請約一分鐘後再試。' } })
        expect(screen.getByRole('alert')).toHaveTextContent('同步沒有開始：請求太頻繁')
        expect(screen.getByRole('status')).toHaveTextContent('9 檔中有 2 檔失敗')
    })

    it('says so when the market status could not be loaded again', () => {
        show({ market: { total_stocks: 1 }, marketError: new Error('x') })
        expect(screen.getByText(/市場狀態重新載入失敗，畫面上是先前的資料/)).toBeInTheDocument()
    })
})
