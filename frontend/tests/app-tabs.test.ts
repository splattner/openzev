import { act, createElement, createRef } from 'react'
import { createRoot } from 'react-dom/client'
import { MantineProvider } from '@mantine/core'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AppTabs } from '../src/components/AppTabs'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

let container: HTMLDivElement
let root: ReturnType<typeof createRoot>

beforeEach(() => {
    window.matchMedia ??= (() => ({ matches: false, addEventListener: () => undefined, removeEventListener: () => undefined, addListener: () => undefined, removeListener: () => undefined })) as unknown as typeof window.matchMedia
    container = document.createElement('div')
    document.body.append(container)
    root = createRoot(container)
})

afterEach(() => {
    act(() => root.unmount())
    container.remove()
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

function render(props: Record<string, unknown> = {}, { withExtraTab = false } = {}) {
    act(() => root.render(createElement(MantineProvider, null,
        createElement(AppTabs, { defaultValue: 'a', ...props },
            createElement(AppTabs.List, { 'aria-label': 'Views' },
                createElement(AppTabs.Tab, { value: 'a' }, 'A'),
                withExtraTab ? createElement(AppTabs.Tab, { value: 'x' }, 'X') : null,
                createElement(AppTabs.Tab, { value: 'b' }, 'B'),
            ),
            createElement(AppTabs.Panel, { value: 'a' }, 'panel a'),
            createElement(AppTabs.Panel, { value: 'b' }, 'panel b'),
        ),
    )))
}

// Give jsdom a row of 100px tabs, offset from the left edge of the page.
function measureStrip(width: number, scrollbarHeight = 0) {
    const list = container.querySelector<HTMLElement>('[role=tablist]')!
    Object.defineProperties(list, {
        clientWidth: { value: width, configurable: true },
        clientHeight: { value: 36, configurable: true },
        offsetHeight: { value: 36 + scrollbarHeight, configurable: true },
        scrollWidth: { get: () => list.childElementCount * 100, configurable: true },
    })
    list.getBoundingClientRect = () => new DOMRect(40, 300, width, 36)
    const tabs = Array.from(list.querySelectorAll<HTMLElement>('[role=tab]'))
    for (const tab of tabs) {
        tab.getBoundingClientRect = () => {
            const index = Array.from(list.children).indexOf(tab)
            return new DOMRect(40 + index * 100 - list.scrollLeft, 300, 100, 36)
        }
        tab.scrollIntoView = vi.fn()
    }
    return { list, tabs }
}

describe('AppTabs', () => {
    it('applies the shared class mapping to the root, list, tabs and panels', () => {
        render()
        expect(container.querySelector('.app-tabs')).not.toBeNull()
        expect(container.querySelector('[role=tablist].app-tabs-list')).not.toBeNull()
        expect(container.querySelectorAll('[role=tab].app-tabs-tab')).toHaveLength(2)
        expect(container.querySelectorAll('[role=tabpanel].app-tabs-panel').length).toBeGreaterThan(0)
    })

    it('merges a caller class instead of dropping the shared one', () => {
        render({ classNames: { root: 'mine', tab: 'mine-tab' } })
        expect(container.querySelector('.app-tabs.mine')).not.toBeNull()
        expect(container.querySelectorAll('[role=tab].app-tabs-tab.mine-tab')).toHaveLength(2)
        expect(container.querySelector('[role=tablist].app-tabs-list')).not.toBeNull()
    })

    it('merges classes given as a function too', () => {
        render({ classNames: () => ({ list: 'mine-list' }) })
        expect(container.querySelector('[role=tablist].app-tabs-list.mine-list')).not.toBeNull()
        expect(container.querySelector('.app-tabs')).not.toBeNull()
    })

    it('keeps Mantine behaviour: roles, selection, keyboard and onChange', () => {
        const onChange = vi.fn()
        render({ onChange })
        const [a, b] = Array.from(container.querySelectorAll<HTMLElement>('[role=tab]'))
        expect(a.getAttribute('aria-selected')).toBe('true')
        expect(container.querySelector('[role=tablist]')?.getAttribute('aria-label')).toBe('Views')
        act(() => a.focus())
        act(() => { a.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true })) })
        expect(document.activeElement).toBe(b)
        act(() => b.click())
        expect(onChange).toHaveBeenCalledWith('b')
        expect(b.getAttribute('aria-selected')).toBe('true')
    })

    it('does not mount an inactive panel with keepMounted off', () => {
        render({ keepMounted: false })
        expect(container.textContent).toContain('panel a')
        expect(container.textContent).not.toContain('panel b')
    })

    it('forwards root and list refs and releases them on unmount', () => {
        const rootRef = createRef<HTMLDivElement>()
        const listRef = createRef<HTMLDivElement>()
        act(() => root.render(createElement(MantineProvider, null,
            createElement(AppTabs, { ref: rootRef },
                createElement(AppTabs.List, { ref: listRef },
                    createElement(AppTabs.Tab, { value: 'a' }, 'A'),
                ),
            ),
        )))
        expect(rootRef.current).toBe(container.querySelector('.app-tabs'))
        expect(listRef.current).toBe(container.querySelector('.app-tabs-list'))
        act(() => root.render(null))
        expect(rootRef.current).toBeNull()
        expect(listRef.current).toBeNull()
    })

    it('moves only the strip and only by the clipped part of the newly selected tab', async () => {
        render()
        const { list, tabs: [a, b] } = measureStrip(160)
        await act(async () => b.click())
        expect(list.scrollLeft).toBe(40)
        expect(b.scrollIntoView).not.toHaveBeenCalled()
        await act(async () => a.click())
        expect(list.scrollLeft).toBe(0)
        expect(a.scrollIntoView).not.toHaveBeenCalled()
    })

    it('leaves visible tabs alone and reveals a selection displaced by a late tab', async () => {
        render({ value: 'a' })
        const { list, tabs: [, b] } = measureStrip(220)
        await act(async () => render({ value: 'b' }))
        expect(b.scrollIntoView).not.toHaveBeenCalled()
        expect(list.scrollLeft).toBe(0)
        expect(list.hasAttribute('data-overlay-scrollbar')).toBe(false)
        await act(async () => render({ value: 'b' }, { withExtraTab: true }))
        expect(list.hasAttribute('data-overlay-scrollbar')).toBe(true)
        expect(list.scrollLeft).toBe(80)
        measureStrip(220) // Give the new tab its own bounding box.
        await act(async () => render({ value: 'x' }, { withExtraTab: true }))
        expect(list.scrollLeft).toBe(80)
    })

    it('uses the space provided by a classic scrollbar when revealing a clipped tab', async () => {
        render()
        const { list, tabs: [, b] } = measureStrip(160, 10)
        await act(async () => b.click())
        expect(list.scrollLeft).toBe(40)
        expect(list.hasAttribute('data-overlay-scrollbar')).toBe(false)
    })

    it('watches the row and labels for changes in available space', () => {
        let notify!: () => void
        const observe = vi.fn()
        const disconnect = vi.fn()
        vi.stubGlobal('ResizeObserver', class {
            constructor(callback: () => void) { notify = callback }
            observe = observe
            disconnect = disconnect
        })
        render({ value: 'b' })
        const { list, tabs } = measureStrip(130)
        expect(observe).toHaveBeenCalledWith(list)
        for (const tab of tabs) expect(observe).toHaveBeenCalledWith(tab)
        notify()
        expect(list.scrollLeft).toBe(70)
        expect(list.hasAttribute('data-overlay-scrollbar')).toBe(true)
        measureStrip(240)
        notify()
        expect(list.hasAttribute('data-overlay-scrollbar')).toBe(false)

        const stopChanges = vi.spyOn(MutationObserver.prototype, 'disconnect')
        disconnect.mockClear()
        act(() => root.render(null))
        expect(stopChanges).toHaveBeenCalled()
        expect(disconnect).toHaveBeenCalled()
    })
})
