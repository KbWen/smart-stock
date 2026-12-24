import { useCachedApi } from './useCachedApi'
import type { KeyLevelsData } from '../lib/keyLevels'

export function useKeyLevels(ticker: string | null) {
    const endpoint = ticker ? `/api/v4/stock/${ticker}/key-levels` : ''
    const { data, error, refetch } = useCachedApi<KeyLevelsData>(endpoint, {
        ttlMs: 60_000,
        enabled: Boolean(ticker),
    })
    // After a change of ticker useCachedApi keeps the previous stock until, or unless, the new answer
    // arrives. Those numbers must not appear under the new name.
    const levels = data?.ticker === ticker ? data : null
    return { levels, error, refetch }
}
