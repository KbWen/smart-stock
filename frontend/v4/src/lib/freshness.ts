/**
 * freshness.ts — is the price data old?
 *
 * Spec: docs/specs/data-freshness-and-failures.md rule 6. Only the date of the last daily bar
 * decides; the time at which the scores were calculated never does.
 */

// Taiwan is UTC+8 all year, so a fixed shift is exact and does not depend on the browser's zone.
const TAIPEI_OFFSET_MS = 8 * 60 * 60 * 1000
const DAY_MS = 24 * 60 * 60 * 1000
// The day's bar is final half an hour after the 13:30 close.
const SESSION_FINAL_HOUR = 14

/** A Date whose UTC fields read as Taiwan wall-clock time. */
export function toTaipei(date: Date): Date {
    return new Date(date.getTime() + TAIPEI_OFFSET_MS)
}

/** The newest weekday (YYYY-MM-DD) whose session has closed. Exchange holidays are not known here. */
export function latestClosedSession(now: Date = new Date()): string {
    let day = toTaipei(now)
    if (day.getUTCHours() < SESSION_FINAL_HOUR) day = new Date(day.getTime() - DAY_MS)
    while (day.getUTCDay() === 0 || day.getUTCDay() === 6) day = new Date(day.getTime() - DAY_MS)
    return day.toISOString().slice(0, 10)
}

/** Old = a newer session has closed. An unknown price date is not judged. */
export function isPriceOld(priceDate: string | null | undefined, now: Date = new Date()): boolean {
    const date = /^\d{4}-\d{2}-\d{2}/.exec(priceDate ?? '')?.[0]
    return date !== undefined && date < latestClosedSession(now)
}
