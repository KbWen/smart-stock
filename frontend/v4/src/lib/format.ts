/** format.ts — numbers and dates for people. What is missing is a dash, never a zero. */
import { toTaipei } from './freshness'

export const UNKNOWN = '—'

export function formatNumber(value: number | null | undefined, digits = 1): string {
    return typeof value === 'number' && Number.isFinite(value) ? value.toFixed(digits) : UNKNOWN
}

/** 0.0123 → `1.23%` */
export function formatRatio(value: number | null | undefined, digits = 1): string {
    return typeof value === 'number' && Number.isFinite(value) ? `${(value * 100).toFixed(digits)}%` : UNKNOWN
}

/** `2026-05-08T00:00:00` → `2026-05-08` */
export function formatDate(value: string | null | undefined): string {
    return /^\d{4}-\d{2}-\d{2}/.exec(value ?? '')?.[0] ?? UNKNOWN
}

/** `2026-12-24 07:27:33.123456` → `2026-12-24 07:27`; a time with a zone is shown in Taiwan time. */
export function formatDateTime(value: string | null | undefined): string {
    if (!value) return UNKNOWN
    if (/(?:Z|[+-]\d{2}:?\d{2})$/.test(value)) {
        const instant = new Date(value.replace(' ', 'T'))
        if (!Number.isNaN(instant.getTime())) {
            return toTaipei(instant).toISOString().slice(0, 16).replace('T', ' ')
        }
    }
    const match = /^(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2})/.exec(value)
    return match ? `${match[1]} ${match[2]}` : formatDate(value)
}
