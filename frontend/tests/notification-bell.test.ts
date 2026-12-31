import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MantineProvider } from '@mantine/core'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'

vi.mock('react-i18next', async importOriginal => ({
    ...await importOriginal<typeof import('react-i18next')>(),
    useTranslation: () => ({ t: (key: string, options?: Record<string, unknown>) => (options?.count !== undefined ? `${key}:${options.count}` : key) }),
}))

vi.mock('../src/lib/appSettings', async () => {
    const actual = await vi.importActual<typeof import('../src/lib/appSettings')>('../src/lib/appSettings')
    return { ...actual, useOptionalAppSettings: () => actual.DEFAULT_APP_SETTINGS }
})

vi.mock('../src/lib/api/notifications', () => ({
    fetchNotifications: vi.fn(),
    fetchUnreadNotificationCount: vi.fn(),
    markNotificationRead: vi.fn(() => Promise.resolve({})),
    markAllNotificationsRead: vi.fn(() => Promise.resolve(0)),
}))

import { NotificationBell } from '../src/components/NotificationBell'
import * as api from '../src/lib/api/notifications'
import { queryKeys } from '../src/lib/api/queryKeys'
import type { Notification } from '../src/types/api'
import { waitForCondition } from './helpers/waitForCondition'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

function note(overrides: Partial<Notification> = {}): Notification {
    return {
        id: 'n1', type: 'import.failed', audience: 'manager', zev: 'z1', zev_name: 'ZEV One',
        payload: { import_log_id: 'log-1', rows_skipped: 3, issues: 1 }, target_type: 'import_log', target_id: 'log-1',
        created_at: '2026-03-01T10:00:00Z', read_at: null, ...overrides,
    }
}

let container: HTMLDivElement
let root: ReturnType<typeof createRoot>
let client: QueryClient

function Location() {
    return createElement('output', { 'data-testid': 'location' }, useLocation().pathname)
}

async function mount() {
    await act(async () => root.render(
        createElement(QueryClientProvider, { client },
            createElement(MemoryRouter, { initialEntries: ['/start'] },
                createElement(MantineProvider, null, createElement(NotificationBell)),
                createElement(Routes, null, createElement(Route, { path: '*', element: createElement(Location) })))),
    ))
}

const trigger = () => container.querySelector<HTMLButtonElement>('.notification-bell-trigger')!

beforeEach(() => {
    client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    container = document.createElement('div')
    document.body.append(container)
    root = createRoot(container)
    vi.mocked(api.fetchNotifications).mockResolvedValue({ count: 0, next: null, previous: null, results: [] })
    vi.mocked(api.fetchUnreadNotificationCount).mockResolvedValue(0)
})

afterEach(() => {
    act(() => root.unmount())
    container.remove()
    vi.clearAllMocks()
})

describe('NotificationBell', () => {
    it('shows the unread count on the bell and names it for assistive technology', async () => {
        vi.mocked(api.fetchUnreadNotificationCount).mockResolvedValue(3)
        await mount()
        await waitForCondition(() => container.querySelector('.notification-bell-badge') !== null, 'badge')
        expect(container.querySelector('.notification-bell-badge')!.textContent).toBe('3')
        expect(trigger().getAttribute('aria-label')).toBe('notifications.triggerUnread:3')
    })

    it('shows no badge when everything is read', async () => {
        await mount()
        await act(async () => { await Promise.resolve() })
        expect(container.querySelector('.notification-bell-badge')).toBeNull()
        expect(trigger().getAttribute('aria-label')).toBe('notifications.trigger')
    })

    it('opens a panel with an empty state', async () => {
        await mount()
        await act(async () => trigger().click())
        await waitForCondition(() => container.querySelector('.notification-panel-empty')?.textContent === 'notifications.empty', 'empty state')
        expect(container.querySelector('.notification-panel-empty')!.textContent).toBe('notifications.empty')
        expect(container.querySelector('.notification-panel-header button')).toBeNull()
    })

    it.each(['empty', 'forbidden', 'offline', 'populated'])('polls only a populated, healthy page (%s)', async state => {
        vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
        try {
            const fetch = vi.mocked(api.fetchNotifications)
            if (state === 'forbidden') fetch.mockRejectedValue({ isAxiosError: true, response: { status: 403 } })
            if (state === 'offline') fetch.mockRejectedValue(new Error('offline'))
            if (state === 'populated') fetch.mockResolvedValue({ count: 1, next: null, previous: null, results: [note()] })
            await mount()
            await act(async () => trigger().click())
            await waitForCondition(() => !!container.querySelector('.notification-item, [role=alert], .notification-panel-empty:not([role])'), 'loaded panel')
            const retry = container.querySelector<HTMLButtonElement>('[role=alert] button')
            retry?.focus()
            await act(async () => { await vi.advanceTimersByTimeAsync(60_000) })
            expect(fetch).toHaveBeenCalledTimes(state === 'populated' ? 2 : 1)
            if (retry) expect(document.activeElement).toBe(retry)
        } finally {
            vi.useRealTimers()
        }
    })

    it('keeps read notifications with unknown targets out of the tab order', async () => {
        vi.mocked(api.fetchNotifications).mockResolvedValue({
            count: 1, next: null, previous: null, results: [note({ type: 'future.type', read_at: '2026-03-02T00:00:00Z' })],
        })
        await mount()
        await act(async () => trigger().click())
        await waitForCondition(() => !!container.querySelector('.notification-item'), 'item')
        expect(container.querySelector('.notification-item')?.tagName).toBe('DIV')
        expect(container.querySelector('.notification-panel button')).toBeNull()
    })

    it.each(['success', 'failure'])('keeps focus on the heading during retry and after %s', async (outcome) => {
        if (outcome === 'failure') {
            client.setQueryData(queryKeys.notifications.list(), { count: 0, next: null, previous: null, results: [] })
        }
        const retry = Promise.withResolvers<Awaited<ReturnType<typeof api.fetchNotifications>>>()
        vi.mocked(api.fetchNotifications).mockRejectedValueOnce(new Error('offline')).mockReturnValueOnce(retry.promise)
        await mount()
        await act(async () => trigger().click())
        await waitForCondition(() => !!container.querySelector('.notification-panel [role=alert] button'), 'retry')
        const button = container.querySelector<HTMLButtonElement>('.notification-panel [role=alert] button')!
        const heading = container.querySelector('.notification-panel-header h2')
        button.focus()
        await act(async () => button.click())
        await waitForCondition(() => !!container.querySelector('.notification-panel [role=status]'), 'pending retry')
        expect(container.querySelector('.notification-panel [role=alert]')).toBeNull()
        expect(document.activeElement).toBe(heading)
        if (outcome === 'success') retry.resolve({ count: 0, next: null, previous: null, results: [] })
        else retry.reject(new Error('still offline'))
        const message = outcome === 'success' ? 'notifications.empty' : 'notifications.loadError'
        await waitForCondition(() => !!container.textContent?.includes(message), 'retried list')
        expect(document.activeElement).toBe(heading)
    })

    it.each([false, true])('keeps only actual rows on refresh failure (cached rows: %s)', async (populated) => {
        const results = populated ? [note()] : []
        client.setQueryData(queryKeys.notifications.list(), { count: results.length, next: null, previous: null, results })
        vi.mocked(api.fetchUnreadNotificationCount).mockResolvedValue(1)
        vi.mocked(api.fetchNotifications).mockRejectedValueOnce(new Error('offline'))
        await mount()
        await act(async () => trigger().click())
        const message = populated ? 'common.refreshError' : 'notifications.loadError'
        await waitForCondition(() => !!container.textContent?.includes(message), 'failed refresh')
        expect(container.textContent).toContain('common.retry')
        expect(container.textContent).not.toContain('notifications.empty')
        expect(container.querySelectorAll('.notification-item')).toHaveLength(results.length)
    })

    it('moves focus when the unread count removes the focused mark-all button', async () => {
        vi.mocked(api.fetchUnreadNotificationCount).mockResolvedValue(1)
        await mount()
        await act(async () => trigger().click())
        await waitForCondition(() => !!container.querySelector('.notification-panel-header button'), 'mark all')
        expect(container.textContent).not.toContain('notifications.empty')
        container.querySelector<HTMLButtonElement>('.notification-panel-header button')!.focus()
        await act(async () => { client.setQueryData(queryKeys.notifications.unreadCount(), 0) })
        await waitForCondition(() => !container.querySelector('.notification-panel-header button'), 'count update')
        expect(document.activeElement).toBe(container.querySelector('.notification-panel-header h2'))
    })

    it('reports a failed mark-all action and leaves it available', async () => {
        vi.mocked(api.fetchUnreadNotificationCount).mockResolvedValue(1)
        vi.mocked(api.fetchNotifications).mockResolvedValue({ count: 1, next: null, previous: null, results: [note()] })
        vi.mocked(api.markAllNotificationsRead).mockRejectedValueOnce(new Error('offline'))
        await mount()
        await act(async () => trigger().click())
        await waitForCondition(() => !!container.querySelector('.notification-panel-header button'), 'mark all')
        const button = container.querySelector<HTMLButtonElement>('.notification-panel-header button')!
        await act(async () => button.click())
        await waitForCondition(() => container.querySelector('[role=alert]')?.textContent === 'notifications.markAllReadError', 'action error')
        expect(button.disabled).toBe(false)
        expect(container.querySelector('.notification-item.is-unread')).not.toBeNull()
    })

    it('marks a notification read and goes to its target when it is opened', async () => {
        vi.mocked(api.fetchUnreadNotificationCount).mockResolvedValue(1)
        vi.mocked(api.fetchNotifications).mockResolvedValue({ count: 1, next: null, previous: null, results: [note()] })
        await mount()
        await act(async () => trigger().click())
        await waitForCondition(() => container.querySelector('.notification-item') !== null, 'item')
        expect(container.querySelector('.notification-item.is-unread')).not.toBeNull()
        await act(async () => container.querySelector<HTMLButtonElement>('.notification-item')!.click())
        expect(vi.mocked(api.markNotificationRead).mock.calls[0][0]).toBe('n1')
        expect(container.querySelector('[data-testid="location"]')!.textContent).toBe('/metering/imports')
        expect(container.querySelector('.notification-panel')).toBeNull()
    })

    it('does not mark an already read notification again', async () => {
        vi.mocked(api.fetchNotifications).mockResolvedValue({ count: 1, next: null, previous: null, results: [note({ read_at: '2026-03-02T00:00:00Z' })] })
        await mount()
        await act(async () => trigger().click())
        await waitForCondition(() => container.querySelector('.notification-item') !== null, 'item')
        await act(async () => container.querySelector<HTMLButtonElement>('.notification-item')!.click())
        expect(api.markNotificationRead).not.toHaveBeenCalled()
    })

    it('marks all read from the panel header', async () => {
        vi.mocked(api.fetchUnreadNotificationCount).mockResolvedValue(2)
        vi.mocked(api.fetchNotifications).mockResolvedValue({ count: 1, next: null, previous: null, results: [note()] })
        await mount()
        await waitForCondition(() => container.querySelector('.notification-bell-badge') !== null, 'badge')
        await act(async () => trigger().click())
        await waitForCondition(() => container.querySelector('.notification-panel .button') !== null, 'header button')
        await act(async () => container.querySelector<HTMLButtonElement>('.notification-panel .button')!.click())
        expect(api.markAllNotificationsRead).toHaveBeenCalled()
        expect(document.activeElement).toBe(container.querySelector('.notification-panel-header h2'))
    })

    it('can reach older unread rows by page or by filter and starts on the newest page on reopen', async () => {
        const older = note({ id: 'older' })
        const recent = Array.from({ length: 20 }, (_, index) => note({ id: String(index), read_at: '2026-03-02T00:00:00Z' }))
        vi.mocked(api.fetchUnreadNotificationCount).mockResolvedValue(1)
        vi.mocked(api.fetchNotifications).mockImplementation(async params => params?.unread
            ? { count: 1, results: [older], next: null, previous: null }
            : params?.page === 2
                ? { count: 21, results: [older], next: null, previous: '?page=1' }
                : { count: 21, results: recent, next: '?page=2', previous: null })
        await mount()
        await act(async () => trigger().click())
        const next = () => container.querySelector<HTMLButtonElement>('[aria-label="common.pagination.next"]')
        await waitForCondition(() => !!next(), 'older page available')
        expect(container.querySelector('.is-unread')).toBeNull()
        await act(async () => next()!.click())
        await waitForCondition(() => !!container.querySelector('.is-unread'), 'older unread row')
        expect(document.activeElement).toBe(container.querySelector('.notification-panel h2'))
        await act(async () => container.querySelector<HTMLInputElement>('.notification-filter input')!.click())
        await waitForCondition(() => !!container.querySelector('.is-unread') && !next(), 'unread filter')
        expect(api.fetchNotifications).toHaveBeenLastCalledWith({ page: undefined, unread: true })
        await act(async () => { document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })) })
        await act(async () => trigger().click())
        await waitForCondition(() => container.querySelectorAll('.notification-item').length === 20, 'newest page')
        expect(container.querySelector<HTMLInputElement>('.notification-filter input')!.checked).toBe(false)
    })

    it('offers retry after an older page fails, retaining focus', async () => {
        vi.mocked(api.fetchNotifications)
            .mockResolvedValueOnce({ count: 21, results: [note()], next: '?page=2', previous: null })
            .mockRejectedValueOnce(new Error('offline'))
            .mockResolvedValueOnce({ count: 21, results: [note({ id: 'older' })], next: null, previous: '?page=1' })
        await mount()
        await act(async () => trigger().click())
        const next = () => container.querySelector<HTMLButtonElement>('[aria-label="common.pagination.next"]')
        await waitForCondition(() => !!next(), 'next')
        await act(async () => next()!.click())
        await waitForCondition(() => !!container.querySelector('[role=alert] button'), 'retry')
        await act(async () => container.querySelector<HTMLButtonElement>('[role=alert] button')!.click())
        await waitForCondition(() => !!container.querySelector('.notification-item'), 'recovered page')
        expect(api.fetchNotifications).toHaveBeenLastCalledWith({ page: 2, unread: undefined })
        expect(document.activeElement).toBe(container.querySelector('.notification-panel h2'))
    })

    it('retains controls during page turns and returns to page one when a page vanishes', async () => {
        const pending = Promise.withResolvers<Awaited<ReturnType<typeof api.fetchNotifications>>>()
        vi.mocked(api.fetchNotifications)
            .mockResolvedValueOnce({ count: 21, results: [note()], next: '?page=2', previous: null })
            .mockReturnValueOnce(pending.promise)
            .mockResolvedValueOnce({ count: 1, results: [note()], next: null, previous: null })
        await mount()
        await act(async () => trigger().click())
        const next = () => container.querySelector<HTMLButtonElement>('[aria-label="common.pagination.next"]')
        await waitForCondition(() => !!next(), 'next')
        await act(async () => next()!.click())
        expect(next()).not.toBeNull()
        expect(container.querySelector('.notification-filter')).not.toBeNull()
        expect(container.querySelector('.notification-item')).toBeNull()
        await act(async () => pending.reject({ isAxiosError: true, response: { status: 404 } }))
        await waitForCondition(() => !!container.querySelector('.notification-item') && !next(), 'first page')
        expect(container.querySelector('[role=alert]')).toBeNull()
        expect(document.activeElement).toBe(container.querySelector('.notification-panel h2'))
    })

    it('names the community when the list spans more than one', async () => {
        vi.mocked(api.fetchNotifications).mockResolvedValue({
            count: 2, next: null, previous: null,
            results: [note(), note({ id: 'n2', zev: 'z2', zev_name: 'ZEV Two' })],
        })
        await mount()
        await act(async () => trigger().click())
        await waitForCondition(() => container.querySelectorAll('.notification-item').length === 2, 'items')
        expect(container.textContent).toContain('ZEV Two')
    })

    it('keeps focus inside the panel when polling replaces a focused row or page input', async () => {
        const unknown = note({ type: 'future.type' })
        const initial = { count: 41, results: [unknown], next: '?page=2', previous: null }
        vi.mocked(api.fetchNotifications).mockResolvedValue(initial)
        await mount()
        await act(async () => trigger().click())
        await waitForCondition(() => !!container.querySelector('button.notification-item'), 'unread row')
        const heading = container.querySelector('.notification-panel h2')
        const read = { ...initial, results: [{ ...unknown, read_at: '2026-03-03T12:00:00Z' }] }
        container.querySelector<HTMLElement>('.notification-item')!.focus()
        await act(async () => { client.setQueryData(queryKeys.notifications.list(), read) })
        await waitForCondition(() => !!container.querySelector('div.notification-item'), 'static row')
        expect(document.activeElement).toBe(heading)
        container.querySelector<HTMLInputElement>('.notification-pages input')!.focus()
        await act(async () => { client.setQueryData(queryKeys.notifications.list(), { ...read, count: 40 }) })
        await waitForCondition(() => !container.querySelector('.notification-pages input'), 'two-page controls')
        expect(document.activeElement).toBe(heading)
    })

    it('discards an unavailable page through an offline retry and restores focus during refetch', async () => {
        const page = { count: 21, results: [note()], next: null, previous: '?page=1' }
        vi.mocked(api.fetchNotifications)
            .mockResolvedValueOnce({ ...page, next: '?page=2', previous: null })
            .mockResolvedValueOnce(page)
            .mockRejectedValueOnce({ isAxiosError: true, response: { status: 403 } })
        await mount()
        await act(async () => trigger().click())
        const next = () => container.querySelector<HTMLButtonElement>('[aria-label="common.pagination.next"]')
        await waitForCondition(() => !!next(), 'next page')
        await act(async () => next()!.click())
        await waitForCondition(() => !!next()?.disabled, 'cached page two')
        const refresh = () => client.refetchQueries({ queryKey: queryKeys.notifications.list(2) })
        await act(refresh)
        await waitForCondition(() => !!container.querySelector('[role=alert] button'), 'unavailable page')
        expect(container.querySelector('.notification-item')).toBeNull()
        container.querySelector<HTMLButtonElement>('[role=alert] button')!.focus()
        const pending = Promise.withResolvers<Awaited<ReturnType<typeof api.fetchNotifications>>>()
        vi.mocked(api.fetchNotifications).mockReturnValueOnce(pending.promise)
        let request!: Promise<void>
        await act(async () => { request = refresh() })
        await waitForCondition(() => !!container.querySelector('[role=status]'), 'refreshing')
        expect(document.activeElement).toBe(container.querySelector('.notification-panel h2'))
        await act(async () => {
            pending.reject(new Error('offline'))
            await request
        })
        await waitForCondition(() => !!container.querySelector('[role=alert] button'), 'offline')
        expect(container.querySelector('.notification-item')).toBeNull()
    })

    it('preserves the filter on mark-all failure and retires unfinished list requests on success', async () => {
        const unreadPage = { count: 21, results: [note()], next: '?page=2', previous: null }
        const empty = { count: 0, results: [], next: null, previous: null }
        vi.mocked(api.fetchUnreadNotificationCount).mockResolvedValue(21)
        vi.mocked(api.fetchNotifications).mockResolvedValue(unreadPage)
        vi.mocked(api.markAllNotificationsRead).mockRejectedValueOnce(new Error('offline'))
        await mount()
        await act(async () => trigger().click())
        const filter = () => container.querySelector<HTMLInputElement>('.notification-filter input')
        const mark = () => container.querySelector<HTMLButtonElement>('.notification-panel-header button')!
        await waitForCondition(() => !!filter() && !!mark(), 'filter')
        await act(async () => filter()!.click())
        await waitForCondition(() => !!container.querySelector('.notification-item'), 'unread only')
        await act(async () => mark().click())
        await waitForCondition(() => !!container.querySelector('[role=alert]'), 'mark-all failure')
        expect(filter()?.checked).toBe(true)

        await act(async () => container.querySelector<HTMLButtonElement>('[aria-label="common.pagination.next"]')!.click())
        await waitForCondition(() => !!container.querySelector('.notification-item'), 'second unread page')
        const pending = Promise.withResolvers<typeof unreadPage>()
        const queryKey = queryKeys.notifications.list()
        client.removeQueries({ queryKey })
        const olderRequest = client.prefetchQuery({ queryKey, queryFn: () => pending.promise })
        vi.mocked(api.fetchUnreadNotificationCount).mockResolvedValue(0)
        vi.mocked(api.fetchNotifications).mockClear().mockResolvedValue(empty)
        await act(async () => mark().click())
        await waitForCondition(() => container.textContent?.includes('notifications.empty') === true, 'all read')
        await act(async () => {
            pending.resolve(unreadPage)
            await olderRequest
        })
        expect(client.getQueryData(queryKey)).toEqual(empty)
        expect(vi.mocked(api.fetchNotifications).mock.calls).toEqual([[{ page: undefined, unread: undefined }]])
        expect(container.querySelector('.notification-item')).toBeNull()
        expect(filter()).toBeNull()
    })

    it('closes on Escape and returns focus to the bell', async () => {
        await mount()
        await act(async () => trigger().click())
        expect(container.querySelector('.notification-panel')).not.toBeNull()
        await act(async () => { document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })) })
        expect(container.querySelector('.notification-panel')).toBeNull()
        expect(document.activeElement).toBe(trigger())
    })
})
