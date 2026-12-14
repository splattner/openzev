// Half-open ranges over returned buckets, so gaps and DST never shift a selection.
export type ChartWindow = { start: number; end: number }

export function chartWindow(total: number, start: number, size: number): ChartWindow {
    const length = Math.min(total, Math.max(2, size))
    const first = Math.max(0, Math.min(start, total - length))
    return { start: first, end: first + length }
}

export function resizeWindow(total: number, { start, end }: ChartWindow, direction: 'in' | 'out'): ChartWindow {
    const length = end - start
    const size = direction === 'in' ? Math.ceil(length / 2) : length * 2
    return chartWindow(total, start + Math.floor((length - size) / 2), size)
}

export function dragWindow({ start, end }: ChartWindow, width: number, from: number, to: number): ChartWindow | null {
    // Ignore taps and small horizontal movements.
    if (width <= 0 || Math.abs(from - to) < 8) return null
    const index = (x: number) => Math.max(start, Math.min(end - 1, start + Math.floor(x / width * (end - start))))
    const first = index(Math.min(from, to))
    const last = index(Math.max(from, to))
    return first === last ? null : { start: first, end: last + 1 }
}
