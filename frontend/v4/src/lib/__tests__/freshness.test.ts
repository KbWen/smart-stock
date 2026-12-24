/** docs/specs/data-freshness-and-failures.md rule 6: what counts as old data. */
import { describe, expect, it } from 'vitest'
import { isPriceOld, latestClosedSession } from '../freshness'

/** A moment given as Taiwan wall-clock time; 2026-12-24 is a Thursday. */
const taipei = (local: string) => new Date(`${local}+08:00`)

describe('latestClosedSession', () => {
    it.each([
        ['2026-12-24T13:59:00', '2026-12-23', 'Thursday before the bar is final'],
        ['2026-12-24T14:00:00', '2026-12-24', 'Thursday from 14:00'],
        ['2026-12-25T00:30:00', '2026-12-24', 'just after midnight'],
        ['2026-12-26T18:00:00', '2026-12-25', 'Saturday'],
        ['2026-12-27T18:00:00', '2026-12-25', 'Sunday'],
        ['2026-12-28T09:00:00', '2026-12-25', 'Monday morning'],
        ['2026-12-28T14:00:00', '2026-12-28', 'Monday from 14:00'],
        ['2027-01-01T13:00:00', '2026-12-31', 'across the year'],
    ])('at %s it is %s (%s)', (local, expected) => {
        expect(latestClosedSession(taipei(local))).toBe(expected)
    })
})

describe('isPriceOld', () => {
    it('becomes old at 14:00 Taiwan time of the next session, not before', () => {
        expect(isPriceOld('2026-12-23', taipei('2026-12-24T13:59:00'))).toBe(false)
        expect(isPriceOld('2026-12-23', taipei('2026-12-24T14:00:00'))).toBe(true)
    })

    it('keeps Friday prices fresh over the weekend', () => {
        expect(isPriceOld('2026-12-25', taipei('2026-12-27T20:00:00'))).toBe(false)
        expect(isPriceOld('2026-12-24', taipei('2026-12-27T20:00:00'))).toBe(true)
    })

    it('accepts a date with a time and a bar of the running day', () => {
        expect(isPriceOld('2026-12-24T00:00:00', taipei('2026-12-24T10:00:00'))).toBe(false)
    })

    it('does not judge an unknown price date', () => {
        for (const value of [undefined, null, '', '未知']) {
            expect(isPriceOld(value, taipei('2026-12-24T18:00:00'))).toBe(false)
        }
    })
})
