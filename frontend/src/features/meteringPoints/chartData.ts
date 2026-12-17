import type { ChartDataPoint } from '../../types/api'
import { zonedParts } from '../../lib/dates'

export type Resolution = 'hour' | 'day' | 'month'

// Hours are instants. Calendar days in Zurich can be 23 or 25 hours long.
function intervalNumber(bucket: string, resolution: Resolution) {
    if (resolution === 'hour') return Date.parse(bucket) / 3_600_000
    const { year, month, day } = zonedParts(new Date(bucket))
    return resolution === 'day' ? Date.UTC(year, month - 1, day) / 86_400_000 : year * 12 + month
}

export function chartGaps(data: ChartDataPoint[], resolution: Resolution) {
    const gaps = new Set<number>()
    let previous = 0
    data.forEach(({ bucket }, index) => {
        const current = intervalNumber(bucket, resolution)
        if (index && current > previous + 1) gaps.add(index)
        previous = current
    })
    return gaps
}

// Keep original positions and both series' extrema when several readings
// share a pixel. Zoom still selects from the complete result.
export function linePoints(data: ChartDataPoint[], gaps: Set<number>, width: number) {
    const points: Array<{ index: number, in_kwh: number | null, out_kwh: number | null, isolated?: boolean }> = []
    const stride = Math.ceil(data.length / Math.max(1, width))
    let previous = -1
    for (let start = 0; start < data.length; start += stride) {
        const end = Math.min(data.length, start + stride)
        let lowIn = start, highIn = start, lowOut = start, highOut = start
        for (let i = start + 1; i < end; i++) {
            if (data[i].in_kwh < data[lowIn].in_kwh) lowIn = i
            if (data[i].in_kwh > data[highIn].in_kwh) highIn = i
            if (data[i].out_kwh < data[lowOut].out_kwh) lowOut = i
            if (data[i].out_kwh > data[highOut].out_kwh) highOut = i
        }
        const keep = new Set([lowIn, highIn, lowOut, highOut])
        if (start === 0) keep.add(start)
        if (end === data.length) keep.add(end - 1)
        for (const index of [...keep].sort((a, b) => a - b)) {
            // Break the line even if the missing interval was between two skipped samples.
            for (let i = previous + 1; i <= index; i++) {
                if (gaps.has(i)) {
                    points.push({ index: i - 0.5, in_kwh: null, out_kwh: null })
                    break
                }
            }
            const last = points.at(-1)
            const isolated = !last || last.in_kwh === null
            if (!isolated) last.isolated = false
            points.push({ ...data[index], index, isolated })
            previous = index
        }
    }
    return points
}

// Recharts measures every candidate label before filtering collisions.
export function tickIndices(count: number, width: number) {
    const ticks = Math.min(count, Math.max(2, Math.ceil(width / 60)))
    return Array.from({ length: ticks }, (_, i) => Math.round(i * (count - 1) / Math.max(1, ticks - 1)))
}
