/** docs/specs/data-freshness-and-failures.md rules 6 and 10: dates for people, a dash for the unknown. */
import { describe, expect, it } from 'vitest'
import { formatDate, formatDateTime, formatNumber, formatRatio } from '../format'

describe('formatting', () => {
    it('writes a calculation time without seconds', () => {
        expect(formatDateTime('2026-12-24 07:27:33.123456')).toBe('2026-12-24 07:27')
        expect(formatDateTime('2026-12-24T07:27:33')).toBe('2026-12-24 07:27')
    })

    it('shows a time with a zone in Taiwan time', () => {
        expect(formatDateTime('2026-12-24T23:27:33Z')).toBe('2026-12-25 07:27')
        expect(formatDateTime('2026-12-24 07:27:33.123456+00:00')).toBe('2026-12-24 15:27')
    })

    it('cuts the time off a date', () => {
        expect(formatDate('2026-05-08T00:00:00')).toBe('2026-05-08')
        expect(formatDateTime('2026-05-08')).toBe('2026-05-08')
    })

    it('shows a dash for what is unknown', () => {
        expect(formatDate(null)).toBe('—')
        expect(formatDateTime(undefined)).toBe('—')
        expect(formatNumber(null)).toBe('—')
        expect(formatNumber(undefined, 2)).toBe('—')
        expect(formatNumber(Number.NaN)).toBe('—')
        expect(formatRatio(null)).toBe('—')
    })

    it('keeps a real zero', () => {
        expect(formatNumber(0, 2)).toBe('0.00')
        expect(formatRatio(0.0123, 2)).toBe('1.23%')
    })
})
