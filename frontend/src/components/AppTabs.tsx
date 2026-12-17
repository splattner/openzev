import { Tabs, type TabsProps } from '@mantine/core'
import { useMergedRef } from '@mantine/hooks'
import type { ComponentProps, Ref } from 'react'

const APP_TABS_CLASSES: Record<string, string> = {
    root: 'app-tabs',
    list: 'app-tabs-list',
    tab: 'app-tabs-tab',
    panel: 'app-tabs-panel',
}

type ExtraClassNames = Partial<Record<string, string>>

/** The shared classes first, a caller's own after them, none dropped. */
function mergeClassNames(extra: ExtraClassNames | undefined): Record<string, string> {
    const merged = { ...APP_TABS_CLASSES }
    for (const [name, value] of Object.entries(extra ?? {})) {
        if (value) merged[name] = [APP_TABS_CLASSES[name], value].filter(Boolean).join(' ')
    }
    return merged
}

// Both heights include padding. Only a classic scrollbar takes space on this borderless list.
function updateScrollbarSpacing(list: HTMLDivElement, overflowing: boolean) {
    list.toggleAttribute('data-overlay-scrollbar', overflowing && list.offsetHeight === list.clientHeight)
}

function keepSelectionVisible(list: HTMLDivElement | null) {
    if (!list) return

    // scrollIntoView also moves the page, even when the whole row fits.
    const reveal = () => {
        const overflowing = list.scrollWidth > list.clientWidth
        updateScrollbarSpacing(list, overflowing)
        if (!overflowing) return
        const tab = list.querySelector<HTMLElement>('[role="tab"][data-active]')
        if (!tab) return
        const strip = list.getBoundingClientRect()
        const active = tab.getBoundingClientRect()
        // Preserve the reader's position inside a label wider than the strip.
        if (active.left <= strip.left && active.right >= strip.right) return
        if (active.left < strip.left) list.scrollLeft += active.left - strip.left
        else if (active.right > strip.right) list.scrollLeft += active.right - strip.right
    }

    // A font or language change can resize the labels without resizing the row.
    const resize = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(reveal)
    const watchSizes = () => {
        if (!resize) return
        resize.disconnect()
        resize.observe(list)
        for (const tab of list.children) resize.observe(tab)
    }
    const changes = new MutationObserver((records) => {
        if (records.some(record => record.target === list && record.type === 'childList')) watchSizes()
        reveal()
    })
    changes.observe(list, { childList: true, subtree: true, attributeFilter: ['data-active'] })
    watchSizes()
    reveal()
    return () => {
        changes.disconnect()
        resize?.disconnect()
    }
}

function AppTabsList({ ref, ...props }: ComponentProps<typeof Tabs.List>) {
    const listRef = useMergedRef<HTMLDivElement>(ref, keepSelectionVisible)
    return <Tabs.List ref={listRef} {...props} />
}

/**
 * Mutually exclusive, document-like views (SPEC-2026-10-ui-patterns §7.4): the
 * Mantine `Tabs` with the app's class mapping applied once. Props, refs, keyboard
 * behaviour and the `List`/`Tab`/`Panel` parts are Mantine's; all panels sit under
 * this one root. Counted list filters are `FilterTabs`, not this.
 */
export function AppTabs({ classNames, ref, ...props }: TabsProps & { ref?: Ref<HTMLDivElement> }) {
    const merged = typeof classNames === 'function'
        ? ((...args: Parameters<typeof classNames>) => mergeClassNames(classNames(...args)))
        : mergeClassNames(classNames)
    return <Tabs ref={ref} classNames={merged} {...props} />
}

AppTabs.List = AppTabsList
AppTabs.Tab = Tabs.Tab
AppTabs.Panel = Tabs.Panel
