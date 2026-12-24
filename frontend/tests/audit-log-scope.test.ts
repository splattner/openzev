import { describe, it, expect, vi, beforeEach } from 'vitest'
import { createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { act } from 'react'
import { MantineProvider } from '@mantine/core'
import { MemoryRouter, useLocation, useNavigate } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { retryTransient } from '../src/lib/api/retryTransient'
import { AuditLogsPage } from '../src/pages/AdminAuditLogsPage'
import { waitForCondition } from './helpers/waitForCondition'

vi.mock('react-i18next', () => ({
    useTranslation: () => ({
        t: (k: string, options?: { defaultValue?: string }) => options?.defaultValue ?? k,
        i18n: { language: 'en', changeLanguage: vi.fn() },
    }),
}))

const mockAuth = vi.fn()
const mockManagedZev = vi.fn()

vi.mock('../src/lib/auth', () => ({
    useAuth: () => mockAuth(),
}))

vi.mock('../src/lib/managedZev', () => ({
    ManagedZevProvider: (props: { children: unknown }) => props.children,
    useManagedZev: () => mockManagedZev(),
    useOptionalManagedZev: () => mockManagedZev(),
}))

vi.mock('../src/lib/appSettings', () => ({
    useAppSettings: () => ({ settings: {}, isLoading: false }),
    formatShortDate: (d: string) => d,
    formatDateTime: (d: string) => d,
    toDayJsDateFormat: () => 'YYYY-MM-DD',
}))

const fetchAuditEvents = vi.fn()
const fetchAuditExport = vi.fn()
const downloadBlob = vi.fn()
const fetchAuditEvent = vi.fn()
const fetchAuditFilterOptions = vi.fn().mockResolvedValue({ zevs: [{ id: 'z1', name: 'Z1' }, { id: 'z2', name: 'Z2' }], actors: [] })

vi.mock('../src/lib/api/audit', () => ({
    fetchAuditEvents: (...args: unknown[]) => fetchAuditEvents(...args),
    fetchAuditExport: (...args: unknown[]) => fetchAuditExport(...args),
    fetchAuditEvent: (...args: unknown[]) => fetchAuditEvent(...args),
    fetchAuditFilterOptions: () => fetchAuditFilterOptions(),
}))

vi.mock('../src/lib/downloadBlob', () => ({
    downloadBlob: (...args: unknown[]) => downloadBlob(...args),
}))

const emptyPage = { results: [], count: 0, next: null, previous: null }

const exportFile = { events: [{ id: 'e1' }, { id: 'e2' }], filename: 'audit-log-20261222T112233Z.json' }

const sampleEvent = {
    id: 'e1',
    created_at: '2026-01-01',
    summary: 'Did something',
    zev: 'z1',
    action_category: 'metering',
    action_type: 'metering_point.update',
    target_display: 'meter',
    target_type: 'zev.MeteringPoint',
    target_id: 'm1',
    actor_display: 'owner',
    status: 'success',
}

const matchingPage = { ...emptyPage, results: [sampleEvent], count: 1 }

function mockOwner() {
    mockAuth.mockReturnValue({
        isAuthenticated: true,
        isLoading: false,
        isImpersonating: false,
        impersonator: null,
        user: {
            id: 9,
            username: 'owner@example.com',
            email: 'owner@example.com',
            first_name: '',
            last_name: '',
            role: 'user',
            must_change_password: false,
            preferred_zev: null,
        },
    })
}

function mockAdmin() {
    mockAuth.mockReturnValue({
        isAuthenticated: true,
        isLoading: false,
        isImpersonating: false,
        impersonator: null,
        user: {
            id: 1,
            username: 'admin@example.com',
            email: 'admin@example.com',
            first_name: '',
            last_name: '',
            role: 'admin',
            must_change_password: false,
            preferred_zev: null,
        },
    })
}

function mockSelection(selectedZevId: string | null, relation = 'manager') {
    mockManagedZev.mockReturnValue({
        managedZevs: selectedZevId ? [{ id: selectedZevId }] : [],
        selectedZevId,
        selectedZev: selectedZevId ? { id: selectedZevId, name: selectedZevId === 'z1' ? 'Z1' : 'Z2' } : null,
        isSelectable: false,
        isLoading: false,
        relation: selectedZevId ? relation : undefined,
        setSelectedZevId: vi.fn(),
    })
}

function renderAuditLogs(scope: 'admin' | 'owner', initialEntries: string[] = ['/']) {
    const container = document.createElement('div')
    document.body.appendChild(container)
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const root = createRoot(container)
    let navigate: ReturnType<typeof useNavigate>
    let path = ''
    function RouteProbe() {
        navigate = useNavigate()
        const location = useLocation()
        path = `${location.pathname}${location.search}${location.hash}`
        return null
    }
    const ui = () =>
        createElement(
            MantineProvider,
            null,
            createElement(
                MemoryRouter,
                { initialEntries },
                createElement(QueryClientProvider, { client }, createElement(AuditLogsPage, { scope }), createElement(RouteProbe)),
            ),
        )
    return {
        client,
        container,
        location: () => path,
        navigate: async (to: string) => {
            await act(async () => { navigate(to) })
        },
        mount: async () => {
            await act(async () => {
                root.render(ui())
            })
            for (let i = 0; i < 100 && !container.querySelector('h1'); i += 1) {
                await act(async () => {
                    await new Promise((r) => setTimeout(r, 50))
                })
            }
            await act(async () => {
                await new Promise((r) => setTimeout(r, 0))
            })
        },
        rerender: async () => {
            await act(async () => {
                root.render(ui())
            })
            await act(async () => {
                await new Promise((r) => setTimeout(r, 0))
            })
        },
        unmount: () => {
            act(() => root.unmount())
            container.remove()
        },
    }
}

async function click(element: Element) {
    await act(async () => {
        ;(element as HTMLElement).click()
    })
    await act(async () => {
        await new Promise((r) => setTimeout(r, 0))
    })
}

function buttonByText(container: HTMLElement, text: string) {
    const buttons = Array.from(container.querySelectorAll('button'))
    const found = buttons.find((b) => b.textContent === text)
    if (!found) throw new Error(`button "${text}" not found`)
    return found
}

async function waitForButton(container: HTMLElement, text: string) {
    for (let i = 0; i < 100; i += 1) {
        const found = Array.from(container.querySelectorAll('button')).find((b) => b.textContent === text)
        if (found) return found
        await act(async () => {
            await new Promise((r) => setTimeout(r, 50))
        })
    }
    throw new Error(`button "${text}" not found`)
}

function filterInput(container: HTMLElement, name: string) {
    const named = container.querySelector<HTMLInputElement>(`input[aria-label="pages.auditLogs.filters.${name}"]`)
    if (named) return named
    const label = Array.from(container.querySelectorAll('label'))
        .find(label => label.textContent?.includes(`pages.auditLogs.filters.${name}`))
    return label!.querySelector('input')!
}

async function typeValue(input: HTMLInputElement, value: string) {
    await act(async () => {
        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(input, value)
        input.dispatchEvent(new Event('input', { bubbles: true }))
    })
}

async function pressEnter(input: HTMLInputElement) {
    await act(async () => { input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true })) })
}

async function mountOwnerAudit() {
    mockOwner()
    mockSelection('z1')
    const page = renderAuditLogs('owner')
    await page.mount()
    return page
}

describe('audit log community scope', () => {
    it.each(['manager', 'viewer', 'admin'])('enables %s community search and download', async relation => {
        fetchAuditEvents.mockResolvedValue(matchingPage)
        if (relation === 'admin') mockAdmin()
        else mockOwner()
        mockSelection('z1', relation)
        const page = renderAuditLogs('owner')
        await page.mount()
        const download = buttonByText(page.container, 'pages.auditLogs.actions.download')
        await waitForCondition(() => !download.disabled, 'community matches')
        expect(filterInput(page.container, 'search').disabled).toBe(false)
        expect(fetchAuditEvents).toHaveBeenCalled()
        expect(fetchAuditFilterOptions).toHaveBeenCalled()
        page.unmount()
    })

    it('keeps search local until Enter or blur', async () => {
        const page = await mountOwnerAudit()
        const input = filterInput(page.container, 'search')
        const beforeTyping = fetchAuditEvents.mock.calls.length
        await typeValue(input, '  invoice  ')
        expect(fetchAuditEvents).toHaveBeenCalledTimes(beforeTyping)
        await pressEnter(input)
        await waitForCondition(() => fetchAuditEvents.mock.calls.at(-1)?.[0].q === 'invoice', 'applied search')
        expect(fetchAuditEvents).toHaveBeenLastCalledWith(expect.objectContaining({ zev: 'z1', q: 'invoice', page: 1 }))
        await typeValue(input, 'new search')
        await act(async () => { input.dispatchEvent(new FocusEvent('focusout', { bubbles: true })) })
        await waitForCondition(() => fetchAuditEvents.mock.calls.at(-1)?.[0].q === 'new search', 'blur search')
        page.unmount()
    })

    it('clears applied and draft search before requesting a new community', async () => {
        const page = await mountOwnerAudit()
        const input = filterInput(page.container, 'search')
        await typeValue(input, 'invoice')
        await pressEnter(input)
        await typeValue(input, 'unfinished')
        const beforeSwitch = fetchAuditEvents.mock.calls.length
        mockSelection('z2')
        await page.rerender()
        await waitForCondition(() => fetchAuditEvents.mock.calls.length > beforeSwitch, 'new community')
        expect(fetchAuditEvents.mock.calls.slice(beforeSwitch).every(([filters]) => filters.zev === 'z2' && filters.q === undefined && filters.page === 1)).toBe(true)
        expect(input.value).toBe('')
        page.unmount()
    })

    it('preserves page 2 when unchanged search is submitted or blurred', async () => {
        mockOwner()
        mockSelection('z1')
        fetchAuditEvents.mockResolvedValue({ results: [sampleEvent], count: 150, next: 'next', previous: 'previous' })
        const page = renderAuditLogs('owner')
        await page.mount()
        const input = filterInput(page.container, 'search')
        await typeValue(input, 'invoice')
        await pressEnter(input)
        await click(await waitForButton(page.container, 'pages.auditLogs.pagination.next'))
        await waitForCondition(() => fetchAuditEvents.mock.calls.at(-1)?.[0].page === 2, 'page 2')
        const before = fetchAuditEvents.mock.calls.length
        await act(async () => {
            input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }))
            input.dispatchEvent(new FocusEvent('focusout', { bubbles: true }))
        })
        expect(fetchAuditEvents).toHaveBeenCalledTimes(before)
        expect(fetchAuditEvents).toHaveBeenLastCalledWith(expect.objectContaining({ q: 'invoice', page: 2 }))
        page.unmount()
    })

    it('clears a focused dirty draft without first searching it', async () => {
        const page = await mountOwnerAudit()
        const input = filterInput(page.container, 'search')
        await typeValue(input, 'invoice')
        await pressEnter(input)
        await act(async () => { input.focus() })
        await typeValue(input, 'dirty draft')
        const before = fetchAuditEvents.mock.calls.length
        const clear = buttonByText(page.container, 'pages.auditLogs.actions.clearFilters')
        await act(async () => {
            const down = new MouseEvent('pointerdown', { bubbles: true, cancelable: true })
            if (clear.dispatchEvent(down)) clear.focus()
        })
        await click(clear)
        expect(fetchAuditEvents.mock.calls.slice(before).map(([filters]) => filters.q)).toEqual([undefined])
        expect(input.value).toBe('')
        page.unmount()
    })

    it('applies search when keyboard focus leaves for Clear without activating it', async () => {
        const page = await mountOwnerAudit()
        const input = filterInput(page.container, 'search')
        await act(async () => { input.focus() })
        await typeValue(input, 'invoice')
        await act(async () => { buttonByText(page.container, 'pages.auditLogs.actions.clearFilters').focus() })
        expect(fetchAuditEvents).toHaveBeenLastCalledWith(expect.objectContaining({ q: 'invoice' }))
        page.unmount()
    })

    it.each([400, 401, 403, 429])('shows HTTP %i feedback without automatically retrying', async status => {
        mockOwner()
        mockSelection('z1')
        const detail = status === 429 ? 'Try again in 60 seconds.' : 'Invalid request.'
        fetchAuditEvents.mockRejectedValue(Object.assign(new Error(detail), {
            isAxiosError: true, response: { status, data: { detail } },
        }))
        const page = renderAuditLogs('owner')
        page.client.setDefaultOptions({ queries: { retry: retryTransient } })
        vi.useFakeTimers()
        try {
            const mounting = page.mount()
            await vi.advanceTimersByTimeAsync(100)
            await mounting
            await act(async () => { await vi.advanceTimersByTimeAsync(10_000) })
            expect(page.container.textContent).toContain(detail)
            expect(fetchAuditEvents).toHaveBeenCalledTimes(1)
        } finally {
            page.unmount()
            vi.useRealTimers()
        }
    })

    it.each(['no selection', 'loading', 'participant', 'stale selection'])('blocks refresh and export with %s', async state => {
        mockOwner()
        mockSelection(state === 'no selection' ? null : 'z1', state === 'participant' ? 'participant' : 'manager')
        if (state === 'loading') mockManagedZev.mockReturnValue({ ...mockManagedZev(), isLoading: true })
        if (state === 'stale selection') mockManagedZev.mockReturnValue({ ...mockManagedZev(), selectedZevId: 'z2' })
        const page = renderAuditLogs('owner')
        await page.mount()
        const refresh = page.container.querySelector<HTMLButtonElement>('button[aria-label="pages.auditLogs.actions.refresh"]')!
        expect(refresh.disabled).toBe(true)
        await click(refresh)
        const download = buttonByText(page.container, 'pages.auditLogs.actions.download')
        expect(download.disabled).toBe(true)
        await click(download)
        expect(fetchAuditExport).not.toHaveBeenCalled()
        expect(fetchAuditEvents).not.toHaveBeenCalled()
        expect(fetchAuditFilterOptions).not.toHaveBeenCalled()
        page.unmount()
    })

    it.each([undefined, 500])('retries transient failures with status %s', async status => {
        mockOwner()
        mockSelection('z1')
        fetchAuditEvents.mockRejectedValue(Object.assign(new Error('Temporarily unavailable'), {
            isAxiosError: true, response: status === undefined ? undefined : { status },
        }))
        const page = renderAuditLogs('owner')
        page.client.setDefaultOptions({ queries: { retry: retryTransient, retryDelay: 0 } })
        try {
            await page.mount()
            await waitForCondition(() => fetchAuditEvents.mock.calls.length === 4, 'three transient retries')
            expect(fetchAuditEvents).toHaveBeenCalledTimes(4)
        } finally {
            page.unmount()
        }
    })

    it('guards error retry when community access is lost', async () => {
        fetchAuditEvents.mockRejectedValue(Object.assign(new Error('Invalid request'), {
            isAxiosError: true, response: { status: 400, data: { detail: 'Invalid request' } },
        }))
        const page = await mountOwnerAudit()
        await waitForCondition(() => page.container.textContent?.includes('Invalid request') === true, 'error feedback')
        mockSelection('z1', 'participant')
        await page.rerender()
        const before = fetchAuditEvents.mock.calls.length
        await click(buttonByText(page.container, 'common.retry'))
        expect(fetchAuditEvents).toHaveBeenCalledTimes(before)
        page.unmount()
    })

    it('validates 50 Unicode characters and keeps oversized search local', async () => {
        mockAdmin()
        mockSelection(null)
        const page = renderAuditLogs('admin')
        await page.mount()
        const input = filterInput(page.container, 'search')
        await typeValue(input, '😀'.repeat(50))
        await pressEnter(input)
        await waitForCondition(() => fetchAuditEvents.mock.calls.at(-1)?.[0].q === '😀'.repeat(50), 'Unicode boundary')
        const beforeOversized = fetchAuditEvents.mock.calls.length
        await typeValue(input, 'x'.repeat(51))
        await pressEnter(input)
        expect(input.getAttribute('aria-invalid')).toBe('true')
        expect(page.container.textContent).toContain('pages.auditLogs.filters.searchTooLong')
        expect(fetchAuditEvents).toHaveBeenCalledTimes(beforeOversized)
        page.unmount()
    })

    it('does not request events or filter options for participant-only access', async () => {
        mockOwner()
        mockSelection('z1', 'participant')
        const page = renderAuditLogs('owner')
        await page.mount()
        expect(filterInput(page.container, 'search').disabled).toBe(true)
        expect(fetchAuditEvents).not.toHaveBeenCalled()
        expect(fetchAuditFilterOptions).not.toHaveBeenCalled()
        expect(page.container.querySelector('#audit-search-hint')).toBeNull()
        page.unmount()
    })

    it('renders audit markup as text', async () => {
        mockOwner()
        mockSelection('z1')
        fetchAuditEvents.mockResolvedValue({ ...emptyPage, count: 1, results: [{ ...sampleEvent, summary: '<script>alert(1)</script>' }] })
        const page = renderAuditLogs('owner')
        await page.mount()
        await waitForCondition(() => page.container.textContent?.includes('<script>alert(1)</script>') === true, 'literal markup')
        expect(page.container.querySelector('script')).toBeNull()
        page.unmount()
    })

    it('applies source activity links as visible target filters from the first request', async () => {
        mockAdmin()
        mockSelection('z1')
        const page = renderAuditLogs('admin', ['/admin/audit?target_type=tariffs.DynamicTariffSource&target_id=source-1&from=tariff#activity'])
        await page.mount()
        expect(fetchAuditEvents).toHaveBeenCalledWith(expect.objectContaining({ target_type: 'tariffs.DynamicTariffSource', target_id: 'source-1' }))
        expect(fetchAuditEvents.mock.calls.every(([filters]) => filters.target_id === 'source-1')).toBe(true)
        const targetLabel = Array.from(page.container.querySelectorAll('label'))
            .find(label => label.textContent?.includes('pages.auditLogs.filters.targetId'))
        expect(targetLabel?.querySelector('input')?.value).toBe('source-1')
        await click(buttonByText(page.container, 'pages.auditLogs.actions.clearFilters'))
        expect(fetchAuditEvents).toHaveBeenLastCalledWith(expect.objectContaining({ target_type: undefined, target_id: undefined }))
        expect(page.location()).toBe('/admin/audit?from=tariff#activity')
        page.unmount()
    })

    beforeEach(() => {
        // jsdom has no layout: the pane restores the log's scroll position when it closes.
        window.scrollTo = vi.fn()
        document.body.innerHTML = ''
        vi.clearAllMocks()
        fetchAuditEvents.mockResolvedValue(emptyPage)
        fetchAuditExport.mockResolvedValue(exportFile)
        fetchAuditEvent.mockResolvedValue({ id: 'e1' })
    })

    it('exports applied search and community without page even if the current page is empty', async () => {
        fetchAuditEvents.mockResolvedValue({ results: [sampleEvent], count: 51, next: 'next', previous: null })
        const page = await mountOwnerAudit()
        const button = buttonByText(page.container, 'pages.auditLogs.actions.download')
        const input = filterInput(page.container, 'search')
        await typeValue(input, ' invoice ')
        expect(button.disabled).toBe(true)
        await pressEnter(input)
        await waitForCondition(() => !button.disabled, 'search results')
        fetchAuditEvents.mockResolvedValueOnce({ ...emptyPage, count: 51, previous: 'previous' })
        await click(buttonByText(page.container, 'pages.auditLogs.pagination.next'))
        await waitForCondition(() => !button.disabled && !page.container.querySelector('.audit-event-row'), 'empty page')
        expect(buttonByText(page.container, 'pages.auditLogs.pagination.previous').disabled).toBe(false)
        expect(page.container.textContent).not.toContain('pages.auditLogs.emptyTitle')
        await click(button)
        expect(fetchAuditExport).toHaveBeenCalledTimes(1)
        const [filters] = fetchAuditExport.mock.calls[0]
        expect(filters).toMatchObject({ zev: 'z1', q: 'invoice' })
        expect(filters).not.toHaveProperty('page')
        expect(downloadBlob).toHaveBeenCalledWith(expect.any(Blob), exportFile.filename)
        expect(downloadBlob.mock.calls[0][0].type).toBe('application/json')
        page.unmount()
    })

    it('recovers from an out-of-range page and allows download during a background refresh', async () => {
        fetchAuditEvents.mockResolvedValueOnce({ ...matchingPage, count: 51, next: 'next' })
            .mockRejectedValueOnce({ isAxiosError: true, response: { status: 404 } })
            .mockResolvedValue(matchingPage)
        const page = await mountOwnerAudit()
        await click(await waitForButton(page.container, 'pages.auditLogs.pagination.next'))
        await waitForCondition(() => fetchAuditEvents.mock.calls.length === 3, 'reload first page')
        expect(fetchAuditEvents.mock.calls.map(([filters]) => filters.page)).toEqual([1, 2, 1])
        const button = buttonByText(page.container, 'pages.auditLogs.actions.download')
        await waitForCondition(() => !button.disabled && !page.client.isFetching(), 'recovered')
        const pending = Promise.withResolvers<typeof matchingPage>()
        fetchAuditEvents.mockReturnValueOnce(pending.promise)
        await click(page.container.querySelector('button[aria-label="pages.auditLogs.actions.refresh"]')!)
        expect(page.client.isFetching()).toBe(1)
        await click(button)
        expect(downloadBlob).toHaveBeenCalledOnce()
        await act(async () => pending.resolve(matchingPage))
        page.unmount()
    })

    it('exports admin activity using the applied technical, actor and platform community filters', async () => {
        mockAdmin()
        mockSelection('z1')
        fetchAuditEvents.mockResolvedValue(matchingPage)
        const page = renderAuditLogs('admin', ['/admin/audit?actor=42&target_id=m1&action_category=metering'])
        await page.mount()
        const button = buttonByText(page.container, 'pages.auditLogs.actions.download')
        await waitForCondition(() => !button.disabled, 'admin matches')
        await click(button)
        expect(fetchAuditExport.mock.calls[0][0]).toMatchObject({
            actor_user: 42, target_id: 'm1', action_category: 'metering', zev: undefined,
        })
        const zev = page.container.querySelector<HTMLSelectElement>('select[aria-label="pages.auditLogs.filters.zev"]')!
        await act(async () => {
            zev.value = 'z2'
            zev.dispatchEvent(new Event('change', { bubbles: true }))
        })
        await waitForCondition(() => !button.disabled, 'selected community matches')
        await click(button)
        expect(fetchAuditExport.mock.calls[1][0]).toMatchObject({ zev: 'z2', actor_user: 42, target_id: 'm1' })
        await typeValue(filterInput(page.container, 'targetId'), 'pending')
        expect(button.disabled).toBe(true)
        page.unmount()
    })

    it('disables the download with no matches', async () => {
        const page = await mountOwnerAudit()
        const button = buttonByText(page.container, 'pages.auditLogs.actions.download')
        expect(button.disabled).toBe(true)
        await click(button)
        expect(fetchAuditExport).not.toHaveBeenCalled()
        page.unmount()
    })

    async function startCommunityExport() {
        fetchAuditEvents.mockResolvedValue(matchingPage)
        const page = await mountOwnerAudit()
        const button = buttonByText(page.container, 'pages.auditLogs.actions.download')
        await waitForCondition(() => !button.disabled, 'matches')
        await click(button)
        return { page, button }
    }

    it.each(['account', 'community', 'applied search'])('blocks duplicate and late downloads on a change of %s', async change => {
        const pending = Promise.withResolvers<typeof exportFile>()
        fetchAuditExport.mockReturnValueOnce(pending.promise)
        const { page, button } = await startCommunityExport()
        expect(button.disabled).toBe(true)
        await click(button)
        expect(fetchAuditExport).toHaveBeenCalledTimes(1)
        const signal = fetchAuditExport.mock.calls[0][1]
        if (change === 'applied search') {
            const input = filterInput(page.container, 'search')
            await typeValue(input, 'invoice')
            expect(signal.aborted).toBe(false)
            await pressEnter(input)
        } else {
            if (change === 'account') mockAdmin()
            else mockSelection('z2')
            await page.rerender()
        }
        expect(signal.aborted).toBe(true)
        await act(async () => pending.resolve(exportFile))
        expect(downloadBlob).not.toHaveBeenCalled()
        page.unmount()
    })

    it.each([
        { events: [], message: 'empty' },
        { events: '<html>', message: 'exportError' },
    ])('skips the file and shows $message if the export response changes', async ({ events, message }) => {
        fetchAuditExport.mockResolvedValueOnce({ ...exportFile, events })
        const { page } = await startCommunityExport()
        expect(downloadBlob).not.toHaveBeenCalled()
        expect(page.container.querySelector('[role="alert"]')?.textContent).toContain(`pages.auditLogs.${message}`)
        page.unmount()
    })

    it('keeps the log visible on a limit error and clears the error with new filters', async () => {
        fetchAuditExport.mockRejectedValueOnce({
            isAxiosError: true,
            response: { status: 422, data: { code: 'audit_export_limit_exceeded', detail: 'Limit', params: { limit: 5000 } } },
        })
        const { page } = await startCommunityExport()
        expect(page.container.querySelector('[role="alert"]')?.textContent).toContain('apiErrors.auditExportLimit')
        expect(page.container.querySelector('.audit-event-row')).not.toBeNull()
        expect(downloadBlob).not.toHaveBeenCalled()
        await typeValue(filterInput(page.container, 'search'), 'invoice')
        expect(page.container.textContent).not.toContain('apiErrors.auditExportLimit')
        page.unmount()
    })

    it.each([
        ['actionType', 'action_type', 'source.fetch'],
        ['targetType', 'target_type', 'tariffs.DynamicTariffSource'],
        ['targetId', 'target_id', 'source-2'],
    ])('keeps %s typing local and commits one request on Enter or blur', async (name, param, value) => {
        mockAdmin()
        mockSelection(null)
        const page = renderAuditLogs('admin', ['/admin/audit?from=bookmark#activity'])
        await page.mount()
        const input = filterInput(page.container, name)
        const before = fetchAuditEvents.mock.calls.length
        for (let length = 1; length <= value.length; length += 1) {
            await typeValue(input, value.slice(0, length))
            expect(input.value).toBe(value.slice(0, length))
        }
        expect(fetchAuditEvents).toHaveBeenCalledTimes(before)
        expect(page.location()).toBe('/admin/audit?from=bookmark#activity')
        await pressEnter(input)
        await waitForCondition(() => fetchAuditEvents.mock.calls.length > before, 'committed audit text')
        expect(fetchAuditEvents.mock.calls.slice(before)).toHaveLength(1)
        expect(fetchAuditEvents).toHaveBeenLastCalledWith(expect.objectContaining({ [param]: value, page: 1 }))
        expect(page.location()).toContain(`${param}=${encodeURIComponent(value)}`)
        expect(page.location()).toContain('from=bookmark')
        expect(page.location()).toContain('#activity')

        await typeValue(input, `${value}-updated`)
        const beforeBlur = fetchAuditEvents.mock.calls.length
        await act(async () => { input.dispatchEvent(new FocusEvent('focusout', { bubbles: true })) })
        await waitForCondition(() => fetchAuditEvents.mock.calls.length > beforeBlur, 'blurred audit text')
        expect(fetchAuditEvents.mock.calls.slice(beforeBlur)).toHaveLength(1)
        expect(fetchAuditEvents).toHaveBeenLastCalledWith(expect.objectContaining({ [param]: `${value}-updated` }))
        page.unmount()
    })

    it('synchronizes text drafts with external filters and clears unapplied typing', async () => {
        mockAdmin()
        mockSelection(null)
        const page = renderAuditLogs('admin', ['/admin/audit?target_id=source-1'])
        await page.mount()
        const input = filterInput(page.container, 'targetId')
        await typeValue(input, 'unapplied')
        await page.navigate('/admin/audit?target_id=source-1&from=bookmark#activity')
        expect(input.value).toBe('unapplied')
        await page.navigate('/admin/audit?target_id=source-2&from=bookmark#activity')
        expect(input.value).toBe('source-2')
        await typeValue(input, 'another draft')
        await click(buttonByText(page.container, 'pages.auditLogs.actions.clearFilters'))
        expect(input.value).toBe('')
        expect(page.location()).toBe('/admin/audit?from=bookmark#activity')
        page.unmount()
    })

    it('closes the previous event when a new actor intent arrives', async () => {
        mockAdmin()
        mockSelection(null)
        fetchAuditEvents.mockResolvedValue({ results: [sampleEvent], count: 150, next: 'next', previous: 'previous' })
        const page = renderAuditLogs('admin', ['/admin/audit?actor=41&actorUsername=first'])
        await page.mount()
        await click(await waitForButton(page.container, 'pages.auditLogs.pagination.next'))
        await click(buttonByText(page.container, sampleEvent.summary))
        await waitForCondition(() => document.querySelector('.detail-pane') !== null, 'actor event pane')
        await page.navigate('/admin/audit?actor=42&actorUsername=second&from=account#activity')
        await waitForCondition(() => fetchAuditEvents.mock.calls.at(-1)?.[0].actor_user === 42, 'new actor filter')
        expect(fetchAuditEvents).toHaveBeenLastCalledWith(expect.objectContaining({ actor_user: 42, page: 1 }))
        await waitForCondition(() => document.querySelector('.detail-pane') === null, 'closed actor pane')
        expect(page.location()).toBe('/admin/audit?from=account#activity')
        expect(page.container.querySelector('option[value="42"]')?.textContent).toBe('second')
        page.unmount()
    })

    it.each([
        ['target_id', 'source-2'],
        ['target_type', 'accounts.User'],
        ['action_category', 'system'],
        ['action_type', 'source.fetch'],
    ])('resets pagination and closes the pane before requesting a changed %s', async (key, value) => {
        mockAdmin()
        mockSelection('z1')
        fetchAuditEvents.mockResolvedValue({ results: [sampleEvent], count: 150, next: 'next', previous: 'previous' })
        const initial = '/admin/audit?target_type=tariffs.DynamicTariffSource&target_id=source-1'
        const page = renderAuditLogs('admin', [initial])
        await page.mount()
        await click(await waitForButton(page.container, 'pages.auditLogs.pagination.next'))
        await click(await waitForButton(page.container, 'pages.auditLogs.pagination.next'))
        expect(fetchAuditEvents).toHaveBeenLastCalledWith(expect.objectContaining({ page: 3 }))
        await click(page.container.querySelector('tbody tr')!)
        await waitForCondition(() => document.querySelector('.detail-pane') !== null, 'audit pane')

        await page.navigate(`${initial}&from=bookmark#activity`)
        expect(fetchAuditEvents).toHaveBeenLastCalledWith(expect.objectContaining({ page: 3 }))
        expect(document.querySelector('.detail-pane')).not.toBeNull()

        const callsBeforeChange = fetchAuditEvents.mock.calls.length
        const url = new URL(initial, 'https://openzev.test')
        url.searchParams.set(key, value)
        await page.navigate(`${url.pathname}${url.search}`)
        await waitForCondition(() => fetchAuditEvents.mock.calls.length > callsBeforeChange, 'new contextual audit request')
        expect(fetchAuditEvents.mock.calls.slice(callsBeforeChange).map(([filters]) => filters.page)).toEqual([1])
        await waitForCondition(() => document.querySelector('.detail-pane') === null, 'closed audit pane')
        page.unmount()
    })

    it('owner request is scoped to the global selection', async () => {
        const page = await mountOwnerAudit()
        expect(fetchAuditEvents).toHaveBeenCalled()
        const arg = fetchAuditEvents.mock.calls.at(-1)?.[0] as Record<string, unknown>
        expect(arg.zev).toBe('z1')
        expect(arg.page).toBe(1)
        page.unmount()
    })

    it('owner view has no independent community selector', async () => {
        const page = await mountOwnerAudit()
        const labels = Array.from(page.container.querySelectorAll('label')).map((l) => l.textContent)
        expect(labels.some((text) => text?.includes('pages.auditLogs.filters.zev'))).toBe(false)
        page.unmount()
    })

    it('switching communities rescopes the request and resets the page', async () => {
        mockOwner()
        mockSelection('z1')
        fetchAuditEvents.mockResolvedValue({ results: [sampleEvent], count: 150, next: 'next', previous: 'previous' })
        const page = renderAuditLogs('owner')
        await page.mount()
        await click(await waitForButton(page.container, 'pages.auditLogs.pagination.next'))
        await click(await waitForButton(page.container, 'pages.auditLogs.pagination.next'))
        expect(fetchAuditEvents).toHaveBeenLastCalledWith(expect.objectContaining({ page: 3 }))
        const before = fetchAuditEvents.mock.calls.length

        mockSelection('z2')
        await page.rerender()
        const arg = fetchAuditEvents.mock.calls.at(-1)?.[0] as Record<string, unknown>
        expect(arg.zev).toBe('z2')
        expect(arg.page).toBe(1)
        expect(fetchAuditEvents.mock.calls.slice(before).map(([filters]) => filters.page)).toEqual([1])
        page.unmount()
    })

    it('switching communities closes the open event pane', async () => {
        mockOwner()
        mockSelection('z1')
        fetchAuditEvents.mockResolvedValue({
            results: [sampleEvent],
            count: 1,
            next: null,
            previous: null,
        })
        const page = renderAuditLogs('owner')
        await page.mount()
        const row = page.container.querySelector('tbody tr')
        expect(row).toBeTruthy()
        await click(row!)
        expect(fetchAuditEvent).toHaveBeenCalledTimes(1)

        mockSelection('z2')
        await page.rerender()
        expect(fetchAuditEvent).toHaveBeenCalledTimes(1)
        page.unmount()
    })

    it('shows the event in a pane, and closing it returns focus to its row', async () => {
        mockOwner()
        mockSelection('z1')
        fetchAuditEvents.mockResolvedValue({ results: [sampleEvent], count: 1, next: null, previous: null })
        const page = renderAuditLogs('owner')
        await page.mount()
        const opener = buttonByText(page.container, sampleEvent.summary)
        await click(opener)

        const pane = page.container.querySelector('section.detail-pane')!
        expect(pane).not.toBeNull()
        // In flow, not an overlay: a region named by its title, nothing modal.
        expect(pane.getAttribute('aria-labelledby')).toBe(pane.querySelector('h2')?.id)
        expect(document.querySelector('[role="dialog"], [aria-modal]')).toBeNull()
        // jsdom measures no width, so the split is narrow: the pane replaces the log until it is closed.
        expect(page.container.querySelector('.detail-split')?.getAttribute('data-layout')).toBe('narrow')
        expect(page.container.querySelector('.detail-split-list')?.hasAttribute('hidden')).toBe(true)
        expect(opener.getAttribute('aria-current')).toBe('true')
        expect(document.activeElement).toBe(pane.querySelector('h2'))

        await act(async () => {
            pane.querySelector('h2')!.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
        })
        expect(page.container.querySelector('.detail-pane')).toBeNull()
        expect(page.container.querySelector('.detail-split-list')?.hasAttribute('hidden')).toBe(false)
        expect(document.activeElement).toBe(buttonByText(page.container, sampleEvent.summary))
        page.unmount()
    })

    it('clearing filters keeps the community scope', async () => {
        mockOwner()
        mockSelection('z1')
        fetchAuditEvents.mockResolvedValue({ results: [sampleEvent], count: 2, next: 'page-2', previous: null })
        const page = renderAuditLogs('owner')
        await page.mount()
        const search = filterInput(page.container, 'search')
        await typeValue(search, 'invoice')
        await pressEnter(search)
        await click(await waitForButton(page.container, 'pages.auditLogs.pagination.next'))
        await click(buttonByText(page.container, 'pages.auditLogs.actions.clearFilters'))
        const arg = fetchAuditEvents.mock.calls.at(-1)?.[0] as Record<string, unknown>
        expect(arg.zev).toBe('z1')
        expect(arg.page).toBe(1)
        page.unmount()
    })

    it('no request fires without a valid selection', async () => {
        mockOwner()
        mockSelection(null)
        const page = renderAuditLogs('owner')
        await page.mount()
        expect(fetchAuditEvents).not.toHaveBeenCalled()
        expect(page.container.textContent).toContain('pages.auditLogs.empty')
        page.unmount()
    })

    it('a deep-linked actor pre-fills the filter, is consumed once, and clears the URL', async () => {
        mockAdmin()
        mockSelection(null)
        const page = renderAuditLogs('admin', ['/admin/audit?actor=42&actorUsername=alice'])
        await page.mount()

        const arg = fetchAuditEvents.mock.calls.at(-1)?.[0] as Record<string, unknown>
        expect(arg.actor_user).toBe(42)

        const selects = Array.from(page.container.querySelectorAll('select'))
        const actorSelect = selects.find((s) => Array.from(s.options).some((o) => o.value === '42')) as HTMLSelectElement
        expect(actorSelect).toBeTruthy()
        expect(actorSelect.value).toBe('42')
        expect(Array.from(actorSelect.options).find((o) => o.value === '42')?.textContent).toBe('alice')

        // Consumed once: clearing filters afterward must not bring it back.
        await click(buttonByText(page.container, 'pages.auditLogs.actions.clearFilters'))
        const afterClear = fetchAuditEvents.mock.calls.at(-1)?.[0] as Record<string, unknown>
        expect(afterClear.actor_user).toBeUndefined()
        page.unmount()
    })

    it('without a deep link the actor filter starts unset', async () => {
        mockAdmin()
        mockSelection(null)
        const page = renderAuditLogs('admin')
        await page.mount()

        const arg = fetchAuditEvents.mock.calls.at(-1)?.[0] as Record<string, unknown>
        expect(arg.actor_user).toBeUndefined()
        page.unmount()
    })

    it('admin view keeps its community selector and sends the chosen zev', async () => {
        mockAdmin()
        mockSelection(null)
        const page = renderAuditLogs('admin')
        await page.mount()
        const selects = Array.from(page.container.querySelectorAll('select'))
        const zevSelect = selects.find((s) =>
            Array.from(s.options).some((o) => o.value === 'z2'),
        ) as HTMLSelectElement
        expect(zevSelect).toBeTruthy()
        await act(async () => {
            zevSelect.value = 'z2'
            zevSelect.dispatchEvent(new Event('change', { bubbles: true }))
        })
        await act(async () => {
            await new Promise((r) => setTimeout(r, 0))
        })
        const arg = fetchAuditEvents.mock.calls.at(-1)?.[0] as Record<string, unknown>
        expect(arg.zev).toBe('z2')
        page.unmount()
    })
    it('shows no action code in the list and flags only events that did not succeed', async () => {
        mockOwner()
        mockSelection('z1')
        fetchAuditEvents.mockResolvedValue({
            results: [
                sampleEvent,
                { ...sampleEvent, id: 'e2', action_type: 'invoice.approve', status: 'denied', actor_display: '', source: 'celery', target_display: '' },
            ],
            count: 2, next: null, previous: null,
        })
        const page = renderAuditLogs('owner')
        await page.mount()
        const rows = Array.from(page.container.querySelectorAll('tbody tr'))
        expect(rows).toHaveLength(2)
        expect(page.container.querySelector('tbody code')).toBeNull()
        expect(rows[0].querySelector('.badge')).toBeNull()
        expect(rows[1].querySelector('.badge')?.textContent).toBe('pages.auditLogs.statuses.denied')
        expect(rows[1].querySelector('.audit-row-actor')?.textContent).toBe('pages.auditLogs.actorSystem')
        // One community: the log does not repeat its name on every row.
        expect(page.container.querySelector('.audit-row-zev')).toBeNull()
        page.unmount()
    })

    it('keeps the code filters to the platform log', async () => {
        mockOwner()
        mockSelection('z1')
        const owner = renderAuditLogs('owner')
        await owner.mount()
        expect(owner.container.querySelector('details.disclosure')).toBeNull()
        owner.unmount()
        mockAdmin()
        mockSelection(null)
        const admin = renderAuditLogs('admin')
        await admin.mount()
        expect(admin.container.querySelector('details.disclosure input')).not.toBeNull()
        admin.unmount()
    })

    it('applies a paused search without Enter', async () => {
        const page = await mountOwnerAudit()
        const input = filterInput(page.container, 'search')
        await typeValue(input, 'OZV-00025')
        await waitForCondition(() => fetchAuditEvents.mock.calls.at(-1)?.[0].q === 'OZV-00025', 'debounced search')
        page.unmount()
    })
})
