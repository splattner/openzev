import { describe, expect, it } from 'vitest'
import { chartWindow, dragWindow, resizeWindow } from '../src/features/meteringPoints/chartZoom'

describe('metering chart zoom', () => {
    const fullYear = { start: 0, end: 8760 }
    const detail = { start: 120, end: 144 }

    it('maps a drag in either direction to whole buckets inside the current view', () => {
        expect(dragWindow(detail, 240, 35, 65)).toEqual({ start: 123, end: 127 })
        expect(dragWindow(detail, 240, 65, 35)).toEqual({ start: 123, end: 127 })
        expect(dragWindow(detail, 240, -10, 255)).toEqual(detail)
    })

    it('ignores taps, small movements on dense data and selections within one bar', () => {
        expect(dragWindow(fullYear, 400, 65, 65)).toBeNull()
        expect(dragWindow(fullYear, 400, 15, 21)).toBeNull()
        expect(dragWindow(detail, 480, 1, 18)).toBeNull()
    })

    it('zooms about the centre and keeps at least two buckets', () => {
        const half = resizeWindow(8760, fullYear, 'in')
        expect(half).toEqual({ start: 2190, end: 6570 })
        expect(resizeWindow(8760, half, 'out')).toEqual(fullYear)
        expect(resizeWindow(3, { start: 0, end: 3 }, 'in')).toEqual({ start: 0, end: 2 })
    })

    it('keeps the window size at both ends when stepping or zooming out', () => {
        expect(chartWindow(73, -10, 24)).toEqual({ start: 0, end: 24 })
        expect(chartWindow(73, 60, 24)).toEqual({ start: 49, end: 73 })
        expect(resizeWindow(73, { start: 49, end: 73 }, 'out')).toEqual({ start: 25, end: 73 })
        expect(resizeWindow(73, { start: 0, end: 48 }, 'out')).toEqual({ start: 0, end: 73 })
    })
})
