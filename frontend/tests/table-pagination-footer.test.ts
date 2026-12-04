import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { TablePaginationFooter } from '../src/components/TablePaginationFooter'

vi.mock('react-i18next', () => ({
    useTranslation: () => ({
        t: (key: string, opts?: Record<string, number>) => (opts ? `${key} ${opts.from}-${opts.to}/${opts.total}` : key),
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

function render(pageIndex: number, rowCount: number, onPrevious = vi.fn(), onNext = vi.fn()) {
    act(() => root.render(createElement(TablePaginationFooter, { pageIndex, pageSize: 10, rowCount, onPrevious, onNext })))
}

function button(label: string): HTMLButtonElement {
    return container.querySelector<HTMLButtonElement>(`button[aria-label="${label}"]`)!
}

describe('TablePaginationFooter', () => {
    it('renders nothing when the rows fit on one page', () => {
        render(0, 10)
        expect(container.innerHTML).toBe('')
    })

    it('shows the range and page, and disables the button at each end', () => {
        render(0, 25)
        expect(container.querySelector('[aria-live="polite"]')?.textContent).toBe('common.pagination.range 1-10/25')
        expect(container.textContent).toContain('1 / 3')
        expect(button('common.pagination.previous').disabled).toBe(true)
        expect(button('common.pagination.next').disabled).toBe(false)

        render(2, 25)
        expect(container.querySelector('[aria-live="polite"]')?.textContent).toBe('common.pagination.range 21-25/25')
        expect(container.textContent).toContain('3 / 3')
        expect(button('common.pagination.previous').disabled).toBe(false)
        expect(button('common.pagination.next').disabled).toBe(true)
    })

    it('calls the previous and next handlers', () => {
        const onPrevious = vi.fn()
        const onNext = vi.fn()
        render(1, 25, onPrevious, onNext)
        act(() => button('common.pagination.previous').click())
        act(() => button('common.pagination.next').click())
        expect(onPrevious).toHaveBeenCalledOnce()
        expect(onNext).toHaveBeenCalledOnce()
    })
})
