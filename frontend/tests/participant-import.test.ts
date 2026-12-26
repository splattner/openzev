import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { readFileSync } from 'node:fs'
import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { ParticipantImportModal } from '../src/features/participants/ParticipantImportModal'
import i18n from '../src/i18n'
import { queryKeys } from '../src/lib/api/queryKeys'

const { post, download, close } = vi.hoisted(() => ({ post: vi.fn(), download: vi.fn(), close: vi.fn() }))
vi.mock('../src/lib/api/client', () => ({ api: { post }, API_BASE_URL: '/api/v1' }))
vi.mock('../src/lib/downloadBlob', () => ({ downloadBlob: download }))
vi.mock('../src/lib/appSettings', async importOriginal => ({
    ...await importOriginal<typeof import('../src/lib/appSettings')>(),
    useAppSettings: () => ({ settings: { date_format_short: 'dd/MM/yyyy' } }),
}))

let container: HTMLDivElement
let root: ReturnType<typeof createRoot>
let client: QueryClient
let current: boolean
const file = new File(['Meyer'], 'people.csv')
const preview = { data: { token: 'ticket', rows: [{ line: 2, values: { last_name: 'Meyer' }, issues: [] }] } }
const submit = () => container.querySelector<HTMLButtonElement>('button[type=submit]')!
const confirm = () => container.querySelector<HTMLInputElement>('input[type=checkbox]')
const list = queryKeys.managementList(queryKeys.zev.participants('A'), { accountId: 1, canWrite: true, role: 'manager' })
const choose = (csv = file) => {
    const input = container.querySelector<HTMLInputElement>('input[type=file]')!
    Object.defineProperty(input, 'files', { value: [csv], configurable: true })
    act(() => { input.dispatchEvent(new Event('change', { bubbles: true })) })
}

beforeEach(async () => {
    vi.resetAllMocks()
    await i18n.changeLanguage('en')
    current = true
    container = document.createElement('div')
    document.body.append(container)
    root = createRoot(container)
    client = new QueryClient()
    await act(async () => root.render(createElement(MemoryRouter, null,
        createElement(QueryClientProvider, { client }, createElement(ParticipantImportModal, {
            zev: { id: 'A', name: 'Alps' }, isCurrent: () => current, sessionActive: () => true, onClose: close,
        })),
    )))
})
afterEach(() => {
    act(() => root.unmount())
    client.clear()
    container.remove()
})

it('downloads a template and requires a checked preview before posting the original file once', async () => {
    const button = [...container.querySelectorAll('button')].find(node => node.textContent === 'Download example CSV')!
    act(() => button.click())
    expect(download).toHaveBeenCalledWith(expect.any(Blob), 'participants.csv')
    expect(post).not.toHaveBeenCalled()
    choose()
    post.mockResolvedValueOnce(preview)
    await act(async () => submit().click())
    expect(post).toHaveBeenCalledWith('/zev/participants/import-preview/', expect.any(FormData), { params: { zev_id: 'A' } })
    expect(container.textContent).toContain('Meyer')
    expect(submit().disabled).toBe(true)
    act(() => confirm()!.click())
    const saved = Promise.withResolvers<{ data: { created: number } }>()
    post.mockReturnValueOnce(saved.promise)
    act(() => { submit().click(); submit().click() })
    expect(post).toHaveBeenCalledTimes(2)
    expect(post).toHaveBeenLastCalledWith('/zev/participants/import-confirm/', expect.any(FormData), {
        params: { zev_id: 'A' }, skipAuthReplay: true,
    })
    const body = post.mock.calls[1][1] as FormData
    expect(body.get('file')).toBe(file)
    expect(body.get('token')).toBe('ticket')
    await act(async () => saved.resolve({ data: { created: 1 } }))
    expect(container.textContent).toContain('Participants created in Alps: 1')
    expect(submit()).toBeFalsy()
})

it('offers an example with every column the importer accepts', async () => {
    const button = [...container.querySelectorAll('button')].find(node => node.textContent === 'Download example CSV')!
    act(() => button.click())
    const header = (await (download.mock.calls[0][0] as Blob).text()).replace('\uFEFF', '').split('\r\n')[0].split(';')
    const accepted = readFileSync('../backend/zev/participant_import.py', 'utf8').match(/^COLUMNS = \{([^}]*)\}/m)![1]
    expect([...header].sort()).toEqual([...accepted.matchAll(/"(\w+)"/g)].map(match => match[1]).sort())
})

it('keeps a valid preview while the file picker is open and asks before discarding it', async () => {
    choose()
    post.mockResolvedValueOnce(preview)
    await act(async () => submit().click())
    act(() => container.querySelector<HTMLInputElement>('input[type=file]')!.click())
    expect(confirm()).toBeTruthy()
    act(() => container.querySelector<HTMLButtonElement>('.form-modal-close')!.click())
    expect(container.textContent).toContain('Discard changes?')
    expect(close).not.toHaveBeenCalled()
})

it('lists rows to fix before valid rows', async () => {
    choose()
    post.mockResolvedValueOnce({ data: { token: null, rows: [
        { line: 2, values: { email: 'ok@example.org' }, issues: [] },
        { line: 3, values: { email: 'bad' }, issues: [{ field: 'email', code: 'email' }] },
    ] } })
    await act(async () => submit().click())
    expect([...container.querySelectorAll('.participant-csv-rows li')].map(row => row.textContent!.match(/Line \d/)![0]))
        .toEqual(['Line 3', 'Line 2'])
})

it('formats dates in the summary and details but preserves invalid input for correction', async () => {
    choose()
    post.mockResolvedValueOnce({ data: { token: null, rows: [
        { line: 2, values: { valid_from: '2026-01-31', valid_to: '2026-02-30' }, issues: [{ field: 'valid_to', code: 'date' }] },
        { line: 3, values: { valid_from: '2026-04-12', valid_to: '2026-12-31' }, issues: [] },
        { line: 4, values: { valid_from: '2026-05-01', valid_to: '' }, issues: [] },
    ] } })
    await act(async () => submit().click())
    const rows = [...container.querySelectorAll('.participant-csv-rows li')]
    expect(rows.map(row => row.querySelector('.participant-csv-summary')!.textContent)).toEqual([
        '31/01/2026 – 2026-02-30', '12/04/2026 – 31/12/2026', '01/05/2026',
    ])
    expect(rows.map(row => [...row.querySelectorAll('dd')].map(cell => cell.textContent))).toEqual([
        ['31/01/2026', '2026-02-30'], ['12/04/2026', '31/12/2026'], ['01/05/2026'],
    ])
})

it.each([undefined, 504])('warns that an import without a clear answer (%s) may have finished', async status => {
    client.setQueryData(list, { rows: [] })
    choose()
    post.mockResolvedValueOnce(preview).mockRejectedValueOnce({ isAxiosError: true, response: status && { status } })
    await act(async () => submit().click())
    act(() => confirm()!.click())
    await act(async () => submit().click())
    expect(container.textContent).toContain('may already have been created')
    expect(client.getQueryData(list)).toEqual({ rows: [] })
})

it('blocks oversized input and invalid rows, and changing a file discards old consent', async () => {
    choose(new File(['a'.repeat(256 * 1024 + 1)], 'large.csv'))
    expect(submit().disabled).toBe(true)
    expect(container.textContent).toContain('256 KiB')
    choose()
    post.mockResolvedValueOnce(preview)
    await act(async () => submit().click())
    act(() => confirm()!.click())
    choose(new File(['bad'], 'other.csv'))
    expect(confirm()).toBeNull()
    post.mockResolvedValueOnce({ data: {
        token: null, rows: [{ line: 4, values: { email: 'bad' }, issues: [{ field: 'email', code: 'email' }] }],
    } })
    await act(async () => submit().click())
    expect(container.textContent).toContain('Line 4')
    expect(container.textContent).toContain('Enter a valid email address.')
    expect(submit().disabled).toBe(true)
    expect(confirm()).toBeNull()
})

it('requires a new preview after a stale confirmation', async () => {
    choose()
    post.mockResolvedValueOnce(preview).mockRejectedValueOnce({
        isAxiosError: true, response: { status: 409, data: { code: 'participant_csv_stale', detail: 'stale' } },
    })
    await act(async () => submit().click())
    act(() => confirm()!.click())
    await act(async () => submit().click())
    expect(container.textContent).toContain('This preview is no longer valid.')
    expect(confirm()).toBeNull()
    expect(submit().textContent).toContain('Preview')
})

it('refreshes the original community without showing a late result elsewhere', async () => {
    choose()
    client.setQueryData(list, { rows: [] })
    client.setQueryData(queryKeys.zev.participants('A'), [])
    client.setQueryData(queryKeys.zev.participants('B'), [])
    post.mockResolvedValueOnce(preview)
    await act(async () => submit().click())
    act(() => confirm()!.click())
    const saved = Promise.withResolvers<{ data: { created: number } }>()
    post.mockReturnValueOnce(saved.promise)
    act(() => submit().click())
    current = false
    await act(async () => saved.resolve({ data: { created: 1 } }))
    expect(container.textContent).not.toContain('Participants created')
    expect(client.getQueryState(queryKeys.zev.participants('A'))?.isInvalidated).toBe(true)
    expect(client.getQueryState(list)?.isInvalidated).toBe(true)
    expect(client.getQueryData(list)).toEqual({ rows: [], needsRefresh: true })
    expect(client.getQueryState(queryKeys.zev.participants('B'))?.isInvalidated).toBe(false)
})
