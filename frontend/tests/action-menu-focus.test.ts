import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { MantineProvider } from '@mantine/core'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { ActionMenu } from '../src/components/ActionMenu'
import { waitForCondition } from './helpers/waitForCondition'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faEllipsis, faTrash } from '@fortawesome/free-solid-svg-icons'

let root: ReturnType<typeof createRoot>
let container: HTMLDivElement

beforeEach(() => {
    container = document.createElement('div')
    document.body.append(container)
    root = createRoot(container)
})

afterEach(() => {
    act(() => root.unmount())
    container.remove()
    document.body.innerHTML = ''
})

it('moves focus to the trigger before an item runs, so a dialog it opens returns there on close', async () => {
    let focusedWhenRun: Element | null = null
    await act(async () => root.render(createElement(MantineProvider, null,
        createElement(ActionMenu, {
            label: 'More',
            items: [{ key: 'edit', label: 'Edit', onClick: () => { focusedWhenRun = document.activeElement } }],
        }))))
    const trigger = container.querySelector<HTMLButtonElement>('button[aria-haspopup="menu"]')!
    await act(async () => trigger.click())
    await waitForCondition(() => document.querySelector('[role="menuitem"]') !== null, 'menu items')
    const item = document.querySelector<HTMLButtonElement>('[role="menuitem"]')!
    await act(async () => item.focus())
    await act(async () => item.click())
    expect(focusedWhenRun).toBe(trigger)
})

it('names an icon-only menu and shows its tooltip on focus while keeping the menu usable', async () => {
    await act(async () => root.render(createElement(MantineProvider, null,
        createElement(ActionMenu, {
            label: 'More actions for Anna', iconOnly: true,
            icon: createElement(FontAwesomeIcon, { icon: faEllipsis }),
            items: [
                { key: 'edit', label: 'Edit', onClick: () => {} },
                { key: 'delete', label: 'Delete', disabled: true, onClick: () => {} },
            ],
        }))))
    const trigger = container.querySelector<HTMLButtonElement>('button[aria-haspopup="menu"]')!
    expect(trigger.textContent).toBe('')
    expect(trigger.getAttribute('aria-label')).toBe('More actions for Anna')
    expect(trigger.classList.contains('button-icon')).toBe(true)
    act(() => trigger.focus())
    await waitForCondition(() => document.querySelector('[role="tooltip"]')?.textContent === 'More actions for Anna', 'menu tooltip on focus')
    expect(trigger.hasAttribute('aria-describedby')).toBe(false)
    await act(async () => trigger.click())
    await waitForCondition(() => document.querySelector('[role="menuitem"]')?.textContent === 'Edit', 'menu item')
    expect(document.querySelector('[role="tooltip"]')).toBeNull()
    expect(trigger.getAttribute('aria-expanded')).toBe('true')
})

it('names a standalone icon and retains the action’s disabled state and focus target', async () => {
    let focusedWhenRun: Element | null = null
    const onClick = vi.fn(() => { focusedWhenRun = document.activeElement })
    const render = (disabled: boolean) => act(() => root.render(createElement(MantineProvider, null,
        createElement(ActionMenu, {
            label: 'More', iconOnly: true, compact: false, actionKey: 'delete-record',
            items: [{
                key: 'delete', label: 'Delete record', iconButtonLabel: 'Delete record: Sample',
                icon: createElement(FontAwesomeIcon, { icon: faTrash }), danger: true, disabled, onClick,
            }],
        }))))

    render(true)
    const button = container.querySelector('button')!
    expect(button.textContent).toBe('')
    expect(button.getAttribute('aria-label')).toBe('Delete record: Sample')
    expect(button.getAttribute('data-action-key')).toBe('delete-record')
    expect(button.hasAttribute('aria-haspopup')).toBe(false)
    expect(button.classList.contains('button-destructive')).toBe(true)
    expect(button.classList.contains('button-icon')).toBe(true)
    expect(button.disabled).toBe(true)
    act(() => button.click())
    expect(onClick).not.toHaveBeenCalled()

    render(false)
    act(() => button.focus())
    await waitForCondition(() => document.querySelector('[role="tooltip"]')?.textContent === 'Delete record: Sample', 'delete tooltip on focus')
    act(() => button.click())
    expect(onClick).toHaveBeenCalledOnce()
    expect(focusedWhenRun).toBe(button)

    render(true)
    await waitForCondition(() => document.querySelector('[role="tooltip"]') === null, 'tooltip closes while disabled')
    expect(container.querySelector('button')).toBe(button)
})

async function openMenu() {
    const trigger = container.querySelector<HTMLButtonElement>('button[aria-haspopup="menu"]')!
    await act(async () => trigger.click())
    await waitForCondition(() => document.querySelector('[role="menuitem"]') !== null, 'open menu')
    return document
}
const itemNamed = (menu: ParentNode, name: string) =>
    Array.from(menu.querySelectorAll<HTMLButtonElement>('[role="menuitem"]')).find((item) => item.textContent?.startsWith(name))!

it('keeps an unavailable item with a reason reachable by keyboard, but it does nothing', async () => {
    const send = vi.fn()
    await act(async () => root.render(createElement(MantineProvider, null,
        createElement(ActionMenu, {
            label: 'More',
            items: [
                { key: 'edit', label: 'Edit', onClick: () => {} },
                { key: 'send', label: 'Send link', disabled: true, hint: 'Add an email address under Edit.', onClick: send },
                { key: 'gone', label: 'Delete', disabled: true, onClick: () => {} },
            ],
        }))))
    const menu = await openMenu()
    const item = itemNamed(menu, 'Send link')
    expect(item.disabled).toBe(false)
    expect(item.getAttribute('aria-disabled')).toBe('true')
    expect(item.querySelector('.action-menu-item-hint')?.textContent).toBe('Add an email address under Edit.')
    // A disabled item without a reason keeps Mantine's disabled state.
    expect(itemNamed(menu, 'Delete').disabled).toBe(true)

    // Mantine's arrow keys move among `[data-menu-item]:not([data-disabled])` that are not `disabled`.
    expect(item.matches('[data-menu-item]:not([data-disabled])')).toBe(true)
    expect(itemNamed(menu, 'Delete').matches('[data-menu-item]:not([data-disabled])')).toBe(false)

    await act(async () => item.click())
    expect(send).not.toHaveBeenCalled()
    expect(document.querySelector('[role="menu"]')).not.toBeNull()
})

it('lets a menu whose only items are unavailable open, to show why', async () => {
    await act(async () => root.render(createElement(MantineProvider, null,
        createElement(ActionMenu, {
            label: 'More actions', iconOnly: true,
            icon: createElement(FontAwesomeIcon, { icon: faEllipsis }),
            items: [{ key: 'delete', label: 'Delete', disabled: true, hint: 'Remove this account from all communities.', onClick: () => {} }],
        }))))
    // A lone item with a reason does not collapse to a disabled button.
    const trigger = container.querySelector<HTMLButtonElement>('button[aria-haspopup="menu"]')!
    expect(trigger.disabled).toBe(false)
    const menu = await openMenu()
    expect(itemNamed(menu, 'Delete').textContent).toContain('Remove this account from all communities.')
})
