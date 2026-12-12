import { describe, it, expect, beforeAll } from 'vitest'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

/**
 * A full-width checkbox pushes its label across the row (#490). jsdom can verify the computed
 * width even without a layout engine.
 */
function control(type: string): HTMLInputElement {
    const input = document.createElement('input')
    input.type = type
    document.body.appendChild(input)
    return input
}

describe('global form-control widths', () => {
    beforeAll(() => {
        const style = document.createElement('style')
        style.textContent = readFileSync(resolve(__dirname, '../src/styles/base.css'), 'utf8')
        document.head.appendChild(style)
    })

    it('leaves checkboxes at their intrinsic width', () => {
        expect(getComputedStyle(control('checkbox')).width).toBe('auto')
    })

    it('leaves radios at their intrinsic width', () => {
        // MeteringDeleteDataModal renders two; they were stretched exactly like
        // the checkboxes before the exclusion existed.
        expect(getComputedStyle(control('radio')).width).toBe('auto')
    })

    it('still stretches text-like inputs to fill their field', () => {
        // The guard must be narrow: these are what the 100% rule is for.
        for (const type of ['text', 'email', 'password', 'number', 'date', 'search']) {
            expect(getComputedStyle(control(type)).width, `${type} input`).toBe('100%')
        }
    })

    it('still stretches selects to fill their field', () => {
        const select = document.createElement('select')
        document.body.appendChild(select)
        expect(getComputedStyle(select).width).toBe('100%')
    })
})
