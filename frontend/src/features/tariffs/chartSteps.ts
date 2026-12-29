/** Chart dates are civil dates plotted at UTC midnight, independent of local clock changes. */
export const DAY_MS = 86_400_000

export function dayMs(isoDate: string): number {
    return Date.parse(`${isoDate}T00:00:00Z`)
}

/** Recharts stops a step at the preceding point when the next value is null. */
export function needsClosingPoint<K extends string>(
    start: number, end: number, keys: K[],
    previous: Partial<Record<K, number | null>>, next: Partial<Record<K, number | null>>,
): boolean {
    return end - DAY_MS > start && keys.some(key => previous[key] != null && next[key] == null)
}

/** Give the last day its full width when the shading extends through that day. */
export function domainEnd(last: number, shadedThroughLast: boolean): number {
    return shadedThroughLast ? last + DAY_MS : last
}
