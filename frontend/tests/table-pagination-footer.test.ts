import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { MantineProvider } from '@mantine/core'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { TablePaginationFooter } from '../src/components/TablePaginationFooter'
import { setInputValue } from './helpers/render'

vi.mock('react-i18next', () => ({
    useTranslation: () => ({
        t: (key: string, opts?: Record<string, number>) => (opts?.from ? `${key} ${opts.from}-${opts.to}/${opts.total}` : key),
    }),
}))

let container: HTMLDivElement
let root: ReturnType<typeof createRoot>

beforeEach(() => {
    container = document.createElement('div')
    document.body.append(container)
    root = createRoot(container)
})

afterEach(() => {
    act(() => root.unmount())
    container.remove()
})

function render(pageIndex: number, rowCount: number, onPageChange = vi.fn()) {
    act(() => root.render(createElement(MantineProvider, null,
        createElement(TablePaginationFooter, { pageIndex, pageSize: 10, rowCount, onPageChange }),
    )))
}

function button(label: string): HTMLButtonElement {
    return container.querySelector<HTMLButtonElement>(`button[aria-label="${label}"]`)!
}

function pageInput() {
    return container.querySelector<HTMLInputElement>('input[aria-label="common.pagination.pageNumber"]')!
}

function enter(value: string) {
    act(() => {
        const input = pageInput()
        input.focus()
        setInputValue(input, value)
    })
}

function pressAndExpectHandled(key: 'Enter' | 'Escape') {
    const event = new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true })
    act(() => { pageInput().dispatchEvent(event) })
    expect(event.defaultPrevented).toBe(true)
}

describe('TablePaginationFooter', () => {
    it('renders nothing when the rows fit on one page', () => {
        render(0, 10)
        expect(container.querySelector('.data-table-footer')).toBeNull()
    })

    it('keeps the two-page case to arrows and a static count', () => {
        render(1, 20)
        expect(pageInput()).toBeNull()
        expect(container.querySelector('.data-table-footer')?.textContent).toContain('2 / 2')
    })

    it('shows the range and page, and disables the button at each end', () => {
        render(0, 25)
        expect(container.querySelector('[aria-live="polite"]')?.textContent).toBe('common.pagination.range 1-10/25')
        expect(pageInput().value).toBe('1')
        expect(container.querySelector('.table-page-number')?.textContent).toContain('/ 3')
        expect(button('common.pagination.previous').disabled).toBe(true)
        expect(button('common.pagination.next').disabled).toBe(false)

        render(2, 25)
        expect(container.querySelector('[aria-live="polite"]')?.textContent).toBe('common.pagination.range 21-25/25')
        expect(pageInput().value).toBe('3')
        expect(button('common.pagination.previous').disabled).toBe(false)
        expect(button('common.pagination.next').disabled).toBe(true)
    })

    it('requests the adjacent pages by zero-based index', () => {
        const change = vi.fn()
        render(1, 25, change)
        act(() => button('common.pagination.previous').click())
        act(() => button('common.pagination.next').click())
        expect(change.mock.calls).toEqual([[0], [2]])
    })

    it('jumps only after Enter or Go and translates page numbers to indices', () => {
        const change = vi.fn()
        render(0, 1250, change)
        enter('12')
        enter('125')
        expect(change).not.toHaveBeenCalled()
        pressAndExpectHandled('Enter')
        expect(change.mock.calls).toEqual([[124]])
        render(124, 1250, change)
        enter('1')
        const go = container.querySelector<HTMLButtonElement>('.table-page-number button')!
        act(() => go.focus())
        act(() => go.click())
        expect(change.mock.calls).toEqual([[124], [0]])
        expect(document.activeElement).toBe(pageInput())
    })

    it('accepts pasted whitespace and leading zeros without requesting the current page again', () => {
        const change = vi.fn()
        render(1, 25, change)
        enter('02')
        pressAndExpectHandled('Enter')
        expect(pageInput().value).toBe('2')
        enter(' 03 ')
        pressAndExpectHandled('Enter')
        expect(change.mock.calls).toEqual([[2]])
    })

    it('describes an invalid attempt, then clears the error on correction or cancellation', () => {
        const change = vi.fn()
        render(1, 25, change)
        const status = container.querySelector('[role="status"]')!
        for (const invalid of ['', '0', '4', '-1', '2.5', '1e0']) {
            enter(invalid)
            expect(status.textContent).toBe('')
            expect(pageInput().getAttribute('aria-invalid')).toBe('false')
            pressAndExpectHandled('Enter')
            expect(pageInput().getAttribute('aria-invalid')).toBe('true')
            expect(pageInput().getAttribute('aria-describedby')).toBe(status.id)
            expect(status.textContent).toBe('common.pagination.invalidPage')
            pressAndExpectHandled('Escape')
            expect(pageInput().value).toBe('2')
        }
        enter('4')
        act(() => container.querySelector<HTMLButtonElement>('.table-page-number button')!.click())
        expect(status.textContent).toBe('common.pagination.invalidPage')
        enter('3')
        expect(status.textContent).toBe('')
        expect(pageInput().hasAttribute('aria-describedby')).toBe(false)
        act(() => button('common.pagination.previous').focus())
        expect(pageInput().value).toBe('2')
        expect(change).not.toHaveBeenCalled()
    })
})
