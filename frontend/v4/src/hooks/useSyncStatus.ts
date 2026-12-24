import { useCallback, useEffect, useState } from 'react'
import { describeRequestError, mutateJson, reloadApiData } from '../lib/apiClient'

/** `unknown`: this page saw a sync end, but the server does not report results. */
export type SyncResult = 'ok' | 'partial' | 'failed' | 'unknown'

interface SyncStatusReply {
    is_syncing: boolean
    total?: number
    current?: number
    failed_count?: number
    current_ticker?: string
    sync_epoch?: number
    last_result?: 'ok' | 'partial' | 'failed' | null
}

export interface SyncStatus {
    isSyncing: boolean
    total: number
    current: number
    failedCount: number
    currentTicker: string
    /** How the last sync ended; null before the first one. */
    lastResult: SyncResult | null
    /** Why the server did not accept the last start, in the user's words. */
    startError: string | null
    /** A sync is running, but its progress could not be read just now. */
    progressUnreadable: boolean
}

const INITIAL: SyncStatus = {
    isSyncing: false,
    total: 0,
    current: 0,
    failedCount: 0,
    currentTicker: '',
    lastResult: null,
    startError: null,
    progressUnreadable: false,
}

const POLL_MS = 2_000

// Outlives the page: a sync can end while the user is on another one, and its cached answers
// would then still be the old ones.
let lastSeenEpoch: number | undefined

/**
 * Follows the background sync. An idle page asks once; while a sync runs it asks every two
 * seconds, and when the sync ends all views on the page load again.
 */
export function useSyncStatus() {
    const [syncStatus, setSyncStatus] = useState<SyncStatus>(INITIAL)
    // Counts the starts the server accepted; 0 = only look whether a sync is running.
    const [startCount, setStartCount] = useState(0)

    useEffect(() => {
        const startedHere = startCount > 0
        let stopped = false
        let timer: ReturnType<typeof setTimeout> | undefined
        let sawRunning = false
        let idleReplies = 0

        const check = async (): Promise<void> => {
            let reply: SyncStatusReply | null = null
            try {
                const res = await fetch('/api/sync/status')
                if (res.ok) reply = (await res.json()) as SyncStatusReply
            } catch (err) {
                console.error('Failed to fetch sync status', err)
            }
            if (stopped) return

            if (!reply) {
                if (sawRunning || startedHere) {
                    setSyncStatus((prev) => ({ ...prev, progressUnreadable: true }))
                    askAgain()
                }
                return
            }

            const progress = {
                total: reply.total || 0,
                current: reply.current || 0,
                failedCount: reply.failed_count || 0,
                currentTicker: reply.current_ticker || '',
                progressUnreadable: false,
            }
            const epochChanged = lastSeenEpoch !== undefined && reply.sync_epoch !== lastSeenEpoch
            lastSeenEpoch = reply.sync_epoch

            if (reply.is_syncing) {
                sawRunning = true
                setSyncStatus((prev) => ({ ...prev, ...progress, isSyncing: true, lastResult: null }))
                askAgain()
                return
            }

            // The server starts the work just after it accepted the request, so one idle answer
            // right after a start can still be about the time before it.
            idleReplies += 1
            if (startedHere && !sawRunning && !epochChanged && idleReplies < 2) {
                askAgain()
                return
            }

            const watched = sawRunning || startedHere
            setSyncStatus((prev) => ({
                ...prev,
                ...progress,
                isSyncing: false,
                lastResult: reply.last_result ?? (watched ? 'unknown' : null),
            }))
            if (watched || epochChanged) reloadApiData()
        }

        const askAgain = (): void => {
            timer = setTimeout(() => void check(), POLL_MS)
        }

        if (startedHere) askAgain()
        else void check()

        return () => {
            stopped = true
            clearTimeout(timer)
        }
    }, [startCount])

    const triggerSync = useCallback(async (): Promise<void> => {
        setSyncStatus((prev) => ({ ...prev, isSyncing: true, startError: null }))
        try {
            await mutateJson('/api/sync', 'POST')
            setSyncStatus({ ...INITIAL, isSyncing: true })
            setStartCount((count) => count + 1)
        } catch (err) {
            console.error('Failed to trigger sync', err)
            setSyncStatus((prev) => ({ ...prev, isSyncing: false, startError: describeRequestError(err) }))
        }
    }, [])

    return { syncStatus, triggerSync }
}
