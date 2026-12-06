import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { FilterTabs, type FilterTab } from '../src/components/FilterTabs'

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))

const cleanups: (() => void)[] = []
afterEach(() => {
    cleanups.splice(0).forEach((cleanup) => cleanup())
})

function mount() {
    const container = document.createElement('div')
    document.body.append(container)
    const root = createRoot(container)
    cleanups.push(() => { act(() => root.unmount()); container.remove() })
    const render = (tabs: FilterTab<string>[], value = 'all', onChange = vi.fn()) =>
        act(async () => root.render(createElement(FilterTabs<string>, { label: 'Views', tabs, value, onChange })))
    return { container, render }
}

async function render(tabs: FilterTab<string>[], value = 'all', onChange = vi.fn()) {
    const view = mount()
    await view.render(tabs, value, onChange)
    return view.container
}

const shownTabs = (container: HTMLElement) =>
    Array.from(container.querySelectorAll<HTMLButtonElement>('.filter-tab')).map((tab) => tab.textContent)

describe('FilterTabs', () => {
    it('leaves out a tab with nothing to show or with the default’s count', async () => {
        const container = await render([
            { value: 'all', label: 'All', count: 5 },
            { value: 'empty', label: 'Empty', count: 0 },
            { value: 'same', label: 'Same', count: 5 },
            { value: 'some', label: 'Some', count: 2 },
        ])
        expect(shownTabs(container)).toEqual(['All 5', 'Some 2'])
    })

    it('hides a selected tab when it is empty', async () => {
        const container = await render([
            { value: 'all', label: 'All', count: 5 },
            { value: 'empty', label: 'Empty', count: 0 },
            { value: 'some', label: 'Some', count: 2 },
        ], 'empty')
        expect(shownTabs(container)).toEqual(['All 5', 'Some 2'])
    })

    it.each([5, 0])('keeps a focused selection clearable when its count drops to zero (default count %s)', async (defaultCount) => {
        const page = mount()
        const onChange = vi.fn()
        const all = { value: 'all', label: 'All', count: 5 }
        const selected = { value: 'selected', label: 'Selected', count: 1 }
        await page.render([all, selected], 'selected', onChange)
        const active = page.container.querySelector<HTMLButtonElement>('[aria-pressed="true"]')!
        active.focus()

        await page.render([{ ...all, count: defaultCount }, { ...selected, count: 0 }], 'selected', onChange)
        const clear = page.container.querySelector<HTMLButtonElement>('[data-filter-reset]')!
        expect(page.container.querySelectorAll('button')).toHaveLength(1)
        expect(clear.textContent?.trim()).toBe(defaultCount > 0 ? 'All 5' : 'common.clearFilter')
        expect(document.activeElement).toBe(clear)
        expect(onChange).not.toHaveBeenCalled()
        await act(async () => clear.click())
        expect(onChange).toHaveBeenCalledWith('all')
    })

    it('keeps a populated alternative available when the default is empty', async () => {
        const container = await render([
            { value: 'all', label: 'All', count: 0 },
            { value: 'next', label: 'Next', count: 2, distinct: true },
        ])
        expect(shownTabs(container)).toEqual(['Next 2'])
    })

    it('shows every useful tab regardless of the number of tabs', async () => {
        const container = await render([
            { value: 'all', label: 'All', count: 8 },
            ...Array.from({ length: 8 }, (_, index) => ({ value: String(index), label: `View ${index}`, count: 1 })),
        ])
        expect(shownTabs(container)).toHaveLength(9)
    })

    it('keeps an attention tab while it has a count, even the default’s', async () => {
        const container = await render([
            { value: 'all', label: 'All', count: 3 },
            { value: 'warn', label: 'Warn', count: 3, attention: true },
            { value: 'quiet', label: 'Quiet', count: 0, attention: true },
        ])
        expect(shownTabs(container)).toEqual(['All 3', 'Warn 3'])
        expect(container.querySelector('.filter-tab--attention')?.textContent).toBe('Warn 3')
    })

    it('keeps a distinct tab with the default’s count, since its list differs', async () => {
        const container = await render([
            { value: 'all', label: 'All', count: 3 },
            { value: 'next', label: 'Next', count: 3, distinct: true },
            { value: 'none', label: 'None', count: 0, distinct: true },
        ])
        expect(shownTabs(container)).toEqual(['All 3', 'Next 3'])
    })

    it('leaves the group out when only the default is left', async () => {
        const container = await render([
            { value: 'all', label: 'All', count: 4 },
            { value: 'empty', label: 'Empty', count: 0 },
            { value: 'same', label: 'Same', count: 4 },
        ])
        expect(container.querySelector('[role="group"]')).toBeNull()
    })

    it('selects a tab, and returns to the default when the active tab is pressed', async () => {
        const onChange = vi.fn()
        const tabs = [{ value: 'all', label: 'All', count: 5 }, { value: 'some', label: 'Some', count: 2 }]
        let container = await render(tabs, 'all', onChange)
        const some = () => Array.from(container.querySelectorAll<HTMLButtonElement>('.filter-tab'))[1]
        expect(some().getAttribute('aria-pressed')).toBe('false')
        await act(async () => some().click())
        expect(onChange).toHaveBeenLastCalledWith('some')

        container = await render(tabs, 'some', onChange)
        expect(some().getAttribute('aria-pressed')).toBe('true')
        await act(async () => some().click())
        expect(onChange).toHaveBeenLastCalledWith('all')
    })
})
