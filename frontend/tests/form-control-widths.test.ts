import { describe, it, expect, beforeAll } from 'vitest'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

/**
 * The global `input, select { width: 100% }` rule is written for text fields.
 * Without an exclusion a checkbox inherits it, stretches across its flex row
 * and shoves its own label to the far right, where the label wraps onto two
 * lines (#490).
 *
 * jsdom resolves the native and base rules. Browser specs also check the
 * rendered controls with vendor and page styles applied.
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
        style.textContent = ['native-controls.css', 'base.css']
            .map(file => readFileSync(resolve(__dirname, '../src/styles', file), 'utf8'))
            .join('\n')
        document.head.appendChild(style)
    })

    it('gives native checkboxes a fixed square that cannot shrink in a flex row', () => {
        const style = getComputedStyle(control('checkbox'))
        expect(style.width).toBe('18px')
        expect(style.height).toBe(style.width)
        expect(style.flexShrink).toBe('0')
    })

    it.each(['mantine-Checkbox-input', 'mantine-Switch-input', 'mantine-Chip-input'])('excludes %s from native checkbox sizing', className => {
        const input = control('checkbox')
        input.className = className
        const style = getComputedStyle(input)
        expect(style.width).toBe('auto')
        expect(style.height).toBe('auto')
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
