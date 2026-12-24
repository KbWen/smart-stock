import { useCallback, useEffect, useRef, useState } from 'react'
import { fetchJsonWithCache, getCachedData, onApiReload } from '../lib/apiClient'

interface UseCachedApiOptions<T> {
    fallbackData?: T | null
    ttlMs?: number
    throttleMs?: number
    enabled?: boolean
}

export interface UseCachedApiResult<T> {
    /** An answer of the current endpoint, else the fallback. Never the answer of another endpoint. */
    data: T | null
    loading: boolean
    error: Error | null
    /** True while `data` is the fallback because the current endpoint has not answered yet. */
    isPlaceholder: boolean
    /** Same function on every render, so it is safe in dependency lists. */
    refetch: () => Promise<void>
}

interface EndpointState<T> {
    endpoint: string
    data: T | null
    isPlaceholder: boolean
    loading: boolean
    error: Error | null
}

/** What is known about an endpoint before its request: the cached answer or the fallback. */
function initialState<T>(endpoint: string, fallbackData: T | null): EndpointState<T> {
    const cached = getCachedData<T>(endpoint)
    return {
        endpoint,
        data: cached ?? fallbackData,
        isPlaceholder: cached === undefined,
        loading: true,
        error: null,
    }
}

/**
 * Reusable hook for cached API requests with fallback support.
 *
 * Data, error and loading belong to the endpoint they came from. A failed refresh of the same
 * endpoint keeps the last real data next to `error`.
 */
export function useCachedApi<T>(
    endpoint: string,
    options: UseCachedApiOptions<T>,
): UseCachedApiResult<T> {
    const {
        fallbackData = null,
        ttlMs = 30_000,
        throttleMs = 500,
        enabled = true,
    } = options

    const active = enabled && Boolean(endpoint)
    const [state, setState] = useState(() => initialState<T>(endpoint, fallbackData))
    // During render, not in an effect: an effect would show the former endpoint's numbers for one frame.
    if (state.endpoint !== endpoint) {
        setState(initialState<T>(endpoint, fallbackData))
    }
    const requestIdRef = useRef(0)

    const fetchData = async (signal?: AbortSignal): Promise<void> => {
        if (!active) return
        const requestId = ++requestIdRef.current
        const update = (change: Partial<EndpointState<T>>): void => {
            if (requestId !== requestIdRef.current || signal?.aborted) return
            setState((current) => (current.endpoint === endpoint ? { ...current, ...change } : current))
        }
        update({ loading: true, error: null })
        try {
            const data = await fetchJsonWithCache<T>(endpoint, ttlMs, throttleMs, signal)
            update({ data, isPlaceholder: false, loading: false })
        } catch (err) {
            update({ error: err as Error, loading: false })
        }
    }

    useEffect(() => {
        const controller = new AbortController()
        void fetchData(controller.signal)
        return () => controller.abort()
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [endpoint, enabled])

    const fetchRef = useRef(fetchData)
    useEffect(() => {
        fetchRef.current = fetchData
    })
    const refetch = useCallback(() => fetchRef.current(), [])

    useEffect(() => onApiReload((endpointPrefix) => {
        if (endpoint.startsWith(endpointPrefix)) void refetch()
    }), [endpoint, refetch])

    return {
        data: state.data,
        loading: active && state.loading,
        error: state.error,
        isPlaceholder: state.isPlaceholder,
        refetch,
    }
}
