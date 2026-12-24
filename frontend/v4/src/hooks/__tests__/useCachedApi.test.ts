/** useCachedApi — stable refetch, and no answer of one endpoint shown as that of another. */
import { useEffect } from 'react'
import { act, renderHook, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { invalidateApiCache, reloadApiData } from '../../lib/apiClient'
import { useCachedApi } from '../useCachedApi'

const reply = (body: unknown, status = 200) =>
    Promise.resolve({ ok: status < 300, status, json: async () => body } as Response)

const setup = (endpoint: string) =>
    renderHook(({ url }) => useCachedApi<{ v: number }>(url, {}), { initialProps: { url: endpoint } })

describe('useCachedApi', () => {
    afterEach(() => {
        vi.restoreAllMocks()
        invalidateApiCache('/api')
    })

    it('returns the same refetch on every render', async () => {
        vi.spyOn(globalThis, 'fetch').mockImplementation(() => reply({ v: 1 }))
        const { result, rerender } = setup('/api/a')
        const first = result.current.refetch
        await waitFor(() => expect(result.current.isPlaceholder).toBe(false))
        rerender({ url: '/api/b' })
        await waitFor(() => expect(result.current.isPlaceholder).toBe(false))
        expect(result.current.refetch).toBe(first)
    })

    it('refetches the endpoint of the last render', async () => {
        const fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(() => reply({ v: 1 }))
        const { result, rerender } = setup('/api/a')
        rerender({ url: '/api/b' })
        await waitFor(() => expect(result.current.isPlaceholder).toBe(false))
        invalidateApiCache('/api/b')
        await act(() => result.current.refetch())
        expect(fetchSpy.mock.lastCall?.[0]).toBe('/api/b')
    })

    it('never returns the answer of the former endpoint, neither while loading nor after a failure', async () => {
        let failB!: () => void
        vi.spyOn(globalThis, 'fetch').mockImplementation((url) =>
            url === '/api/a' ? reply({ v: 1 }) : new Promise((resolve) => { failB = () => resolve({ ok: false, status: 429 } as Response) }),
        )
        const seen: Array<[url: string, v: number | undefined, loading: boolean]> = []
        const { result, rerender } = renderHook(({ url }) => {
            const api = useCachedApi<{ v: number }>(url, {})
            // Committed renders only: what the user could see, one frame included.
            useEffect(() => { seen.push([url, api.data?.v, api.loading]) })
            return api
        }, { initialProps: { url: '/api/a' } })
        await waitFor(() => expect(result.current.data).toEqual({ v: 1 }))

        rerender({ url: '/api/b' })
        expect(result.current).toMatchObject({ data: null, isPlaceholder: true, loading: true, error: null })
        const ofB = () => seen.filter(([url]) => url === '/api/b')
        expect(ofB().every(([, v, loading]) => v === undefined && loading)).toBe(true)

        await act(async () => failB())
        expect(result.current.data).toBeNull()
        expect(result.current.error).toMatchObject({ status: 429 })
        expect(ofB().every(([, v]) => v === undefined)).toBe(true)

        // Back to the first one: its own cached answer at once, and no error of the other.
        rerender({ url: '/api/a' })
        expect(result.current).toMatchObject({ data: { v: 1 }, isPlaceholder: false, error: null })
    })

    it('ignores a late refetch answer of the former endpoint', async () => {
        const waiting: Record<string, () => void> = {}
        const fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(() => reply({ v: 1 }))
        const { result, rerender } = setup('/api/a')
        await waitFor(() => expect(result.current.data).toEqual({ v: 1 }))
        fetchSpy.mockImplementation((url) =>
            new Promise((resolve) => { waiting[String(url)] = () => void reply({ v: 2 }).then(resolve) }))
        invalidateApiCache('/api/a')
        act(() => void result.current.refetch())
        rerender({ url: '' })  // nothing selected: no newer request that could outrank the late one
        await act(async () => waiting['/api/a']())
        expect(result.current).toMatchObject({ data: null, isPlaceholder: true, loading: false })
    })

    it('keeps the last answer of the same endpoint when a refresh fails', async () => {
        const fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(() => reply({ v: 1 }))
        const { result } = setup('/api/a')
        await waitFor(() => expect(result.current.data).toEqual({ v: 1 }))
        fetchSpy.mockImplementation(() => reply(null, 500))
        invalidateApiCache('/api/a')
        await act(() => result.current.refetch())
        expect(result.current.data).toEqual({ v: 1 })
        expect(result.current.isPlaceholder).toBe(false)
        expect(result.current.error).toMatchObject({ status: 500 })
    })

    it('loads again on reloadApiData, but not after it was removed', async () => {
        let v = 1
        const fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(() => reply({ v: v++ }))
        const { result, unmount } = setup('/api/a')
        await waitFor(() => expect(result.current.data).toEqual({ v: 1 }))
        await act(async () => reloadApiData())
        await waitFor(() => expect(result.current.data).toEqual({ v: 2 }))
        unmount()
        reloadApiData()
        expect(fetchSpy).toHaveBeenCalledTimes(2)
    })
})
