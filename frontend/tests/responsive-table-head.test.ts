import { act, createElement, StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeAll, expect, it, vi } from 'vitest'
import { ResponsiveTableHead, ResponsiveTableSheet, SortableHeader, useTableSorting } from '../src/components/tableSorting'
import i18n, { i18nReady } from '../src/i18n'

const cleanups: Array<() => void> = []
beforeAll(async () => { await i18nReady; await i18n.changeLanguage('en') })
afterEach(() => {
    cleanups.splice(0).reverse().forEach(cleanup => cleanup())
    vi.unstubAllGlobals()
})

const data = [{ name: 'Group 10', amount: 2 }, { name: 'Missing', amount: null }, { name: 'Group 2', amount: 10 }]

function Sheet({ rows }: { rows: typeof data }) {
    const sorting = useTableSorting(rows, { name: row => row.name, amount: row => row.amount })
    return createElement(ResponsiveTableSheet<'name' | 'amount'>, {
        sort: sorting.cardSort({ name: 'Name', amount: 'Amount' }),
    }, createElement('table', { tabIndex: -1 },
        createElement(ResponsiveTableHead, {}, rows.length ? createElement('tr', {},
            createElement(SortableHeader, sorting.header('name'), 'Name'),
            createElement(SortableHeader, sorting.header('amount'), 'Amount'),
            createElement('th', {}, 'Actions')) : null),
        createElement('tbody', {}, sorting.rows.map(row => createElement('tr', { key: row.name },
            createElement('td', {}, row.name))))))
}

async function render(rows = data) {
    const container = document.createElement('div')
    document.body.append(container)
    const root = createRoot(container)
    cleanups.push(() => { act(() => root.unmount()); container.remove() })
    const update = async (rows: typeof data) => act(async () => root.render(
        createElement(StrictMode, null, createElement(Sheet, { rows })),
    ))
    await update(rows)
    const names = () => [...container.querySelectorAll('td')].map(cell => cell.textContent)
    const select = () => container.querySelector('select')!
    const choose = async (value: string) => act(async () => {
        select().value = value
        select().dispatchEvent(new Event('change', { bubbles: true }))
    })
    return { container, update, names, select, choose }
}

it('allows an empty heading without inspecting a missing row', async () => {
    const { container } = await render([])
    expect(container.querySelector('thead')?.dataset.cardLayout).toBe('false')
    expect(container.querySelector('select')).toBeNull()
})

function showCards() {
    vi.stubGlobal('ResizeObserver', undefined)
    const style = document.createElement('style')
    style.textContent = '.responsive-table-head { --table-card-layout: 1; }'
    document.head.append(style)
    cleanups.push(() => style.remove())
}

it('shares the active order and focus across CSS layout changes without ResizeObserver', async () => {
    showCards()
    const { container, select, names, choose } = await render()
    const head = container.querySelector('thead')!
    expect(head.dataset.cardLayout).toBe('true')
    expect(head.querySelector('button')).toBeNull()
    expect(head.textContent).toBe('NameAmountActions')
    expect(select().labels?.[0].querySelector('span')?.textContent).toBe('Sort by')
    expect([...select().options].map(option => option.text)).toEqual([
        'Default order', 'Name (ascending)', 'Name (descending)', 'Amount (ascending)', 'Amount (descending)',
    ])
    select().focus()
    await choose('-amount')
    expect(names()).toEqual(['Group 2', 'Group 10', 'Missing'])
    expect(head.querySelector('th[aria-sort="descending"]')?.textContent).toBe('Amount')
    expect(document.activeElement).toBe(select())

    head.style.setProperty('--table-card-layout', '0')
    await act(async () => window.dispatchEvent(new Event('resize')))
    expect(select()).toBeNull()
    expect(document.activeElement).toBe(head.querySelector('th[aria-sort="descending"] button'))
    expect(head.querySelectorAll('button')).toHaveLength(2)
    await act(async () => head.querySelector('button')!.click())
    head.querySelector('button')!.focus()
    head.style.setProperty('--table-card-layout', '1')
    await act(async () => window.dispatchEvent(new Event('resize')))
    expect(head.querySelector('button')).toBeNull()
    expect(document.activeElement).toBe(select())
    expect(select().value).toBe('name')
    expect(names()).toEqual(['Group 2', 'Group 10', 'Missing'])
})

it('keeps the order through filtering and restores the original order on reset', async () => {
    showCards()
    const { container, select, names, choose, update } = await render()
    select().focus()
    await choose('name')
    await update(data.slice(0, 1))
    expect(container.querySelector('select, th[aria-sort], th button')).toBeNull()
    expect(document.activeElement).toBe(container.querySelector('table'))
    await update(data)
    expect(select().value).toBe('name')
    await choose('amount')
    expect(names()).toEqual(['Group 10', 'Group 2', 'Missing'])
    await choose('')
    expect(names()).toEqual(data.map(row => row.name))
    expect(container.querySelector('[aria-sort]')).toBeNull()
})
