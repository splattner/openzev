import { MantineProvider } from '@mantine/core'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { ParticipantDataExportModal } from '../src/features/participants/ParticipantDataExportModal'
import i18n from '../src/i18n'
import { waitForCondition } from './helpers/waitForCondition'

const { get, post, save } = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), save: vi.fn() }))
vi.mock('../src/lib/api/client', () => ({ api: { get, post } }))
vi.mock('../src/lib/downloadBlob', () => ({ downloadBlob: save }))
vi.mock('../src/lib/appSettings', () => ({
    useAppSettings: () => ({ settings: {} }),
    formatDateTime: (date: string) => date,
    formatShortDate: (date: string) => date,
}))

const member = {
    id: 'member', zev: 'community', user: null, first_name: 'Jo', last_name: 'Example', email: '',
    valid_from: '2025-01-01', valid_to: '2025-12-31', allocation_weight: '1',
}
const queued = {
    id: 'job', zev_id: member.zev, export_type: 'participant_data', params: { participant_id: member.id }, status: 'queued',
}
const ready = () => ({
    ...queued, status: 'completed', completed_at: new Date().toISOString(), omitted_count: 2,
    file_expires_at: new Date(Date.now() + 60_000).toISOString(), expired: false,
})
const label = (key: string) => i18n.t(`pages.participants.dataExport.${key}`)
let container: HTMLDivElement
let root: ReturnType<typeof createRoot>
let client: QueryClient
let current: boolean

beforeEach(async () => {
    vi.resetAllMocks()
    await i18n.changeLanguage('en')
    container = document.createElement('div')
    document.body.append(container)
    root = createRoot(container)
    client = new QueryClient()
    current = true
})
afterEach(() => {
    act(() => root.unmount())
    client.clear()
    container.remove()
})

async function render() {
    await act(async () => root.render(createElement(MantineProvider, null,
        createElement(MemoryRouter, null, createElement(QueryClientProvider, { client },
            createElement(ParticipantDataExportModal, {
                participant: member, displayName: 'Jo Example', accountId: 42,
                isCurrent: () => current, onClose: vi.fn(),
            }),
        )),
    )))
}

function button(key: string) {
    return [...container.querySelectorAll('button')].find(node => node.textContent === label(key))
}

it('restores by exact membership, queues explicitly, polls the job and downloads the ZIP', async () => {
    const completed = ready()
    const blob = new Blob()
    get.mockImplementation(async (url: string) => {
        if (url.endsWith('/download/')) return { data: blob }
        if (url.endsWith('/job/')) return { data: completed }
        return { data: post.mock.calls.length ? [completed] : [] }
    })
    post.mockResolvedValue({ data: { job: queued } })
    await render()
    await waitForCondition(() => !!button('prepare'), 'ready to prepare')
    expect(get).toHaveBeenCalledWith('/exports/jobs/', expect.objectContaining({
        params: { export_type: 'participant_data', zev_id: 'community', participant_id: 'member', limit: 1 },
    }))
    expect(post).not.toHaveBeenCalled()
    await act(async () => button('prepare')!.click())
    await waitForCondition(() => !!button('download'), 'download ready', 4000)
    expect(post).toHaveBeenCalledWith('/exports/jobs/', {
        export_type: 'participant_data', zev_id: 'community', params: { participant_id: 'member' },
    }, expect.anything())
    expect(get).toHaveBeenCalledWith('/exports/jobs/job/', expect.anything())
    expect(container.textContent).toContain(label('omissions'))
    await act(async () => button('download')!.click())
    expect(save).toHaveBeenCalledWith(blob, 'participant-data-member.zip')
})

it('never presents a different membership’s latest job', async () => {
    get.mockResolvedValue({ data: [{ ...ready(), params: { participant_id: 'other' } }] })
    await render()
    await waitForCondition(() => !!container.querySelector('[role="alert"]'), 'invalid scope warning')
    expect(button('download')).toBeUndefined()
    expect(button('prepare')).toBeUndefined()
})

it('allows a status retry and a fresh attempt after a failed job', async () => {
    get.mockRejectedValueOnce(new Error('network'))
        .mockResolvedValue({ data: [{ ...queued, status: 'failed', error_message: 'internal detail' }] })
    await render()
    const retry = () => [...container.querySelectorAll('button')].find(node => node.textContent === i18n.t('common.retry'))
    await waitForCondition(() => !!retry(), 'status retry')
    await act(async () => retry()!.click())
    await waitForCondition(() => !!button('prepareAgain'), 'new attempt')
    expect(container.textContent).toContain(label('failed'))
    expect(container.textContent).not.toContain('internal detail')
    expect(button('download')).toBeUndefined()
})

it.each([403, 404])('removes both actions when access or the membership is lost before download (%s)', async status => {
    get.mockResolvedValue({ data: [ready()] })
    await render()
    await waitForCondition(() => !!button('download'), 'restored download')
    get.mockRejectedValueOnce({ isAxiosError: true, response: { status } })
    await act(async () => button('download')!.click())
    await waitForCondition(() => !!container.textContent?.includes(label('access')), 'permission loss notice')
    expect(button('download')).toBeUndefined()
    expect(button('prepareAgain')).toBeUndefined()
    expect(container.querySelector('a')).toBeNull()
    expect(save).not.toHaveBeenCalled()
})

it('offers a fresh export after a download expires between polling and clicking', async () => {
    get.mockResolvedValue({ data: [ready()] })
    await render()
    await waitForCondition(() => !!button('download'), 'restored download')
    get.mockRejectedValueOnce({ isAxiosError: true, response: { status: 410 } })
    await act(async () => button('download')!.click())
    await waitForCondition(() => !!container.textContent?.includes(label('expired')), 'expiry notice')
    expect(button('download')).toBeUndefined()
    expect(button('prepareAgain')).toBeTruthy()
    expect(save).not.toHaveBeenCalled()
})

it('discards a late download when the session or selected community changes', async () => {
    get.mockResolvedValue({ data: [ready()] })
    await render()
    await waitForCondition(() => !!button('download'), 'restored download')
    const download = Promise.withResolvers<{ data: Blob }>()
    get.mockReturnValueOnce(download.promise)
    await act(async () => button('download')!.click())
    current = false
    await act(async () => download.resolve({ data: new Blob() }))
    expect(save).not.toHaveBeenCalled()
})

it('warns about withheld fields even if all documents are present', async () => {
    get.mockResolvedValue({ data: [{ ...ready(), omitted_count: 0, redacted_count: 1 }] })
    await render()
    await waitForCondition(() => !!button('download'), 'restored download')
    expect(container.textContent).toContain(label('redactions'))
    expect(container.textContent).not.toContain(label('omissions'))
})

it.each([
    [400, undefined, 'prepareFailed'],
    [400, 'participant_unavailable', 'access'],
    [403, undefined, 'access'],
] as const)('reports prepare HTTP %s with code %s as %s', async (status, code, message) => {
    get.mockResolvedValue({ data: [] })
    post.mockRejectedValue({ isAxiosError: true, response: { status, data: { code } } })
    await render()
    await waitForCondition(() => !!button('prepare'), 'ready to prepare')
    await act(async () => button('prepare')!.click())
    await waitForCondition(() => !!container.textContent?.includes(label(message)), message)
    expect(!!button('prepare')).toBe(message === 'prepareFailed')
})

it.each([
    ['overlap', 'overlap', '/metering/points'],
    ['invalid_reading', 'invalidReading', '/metering/chart'],
    ['size_limit', 'sizeLimit', undefined],
    ['unknown', 'failed', undefined],
] as const)('gives safe recovery advice for %s', async (code, message, destination) => {
    get.mockResolvedValue({ data: [{ ...queued, status: 'failed', error_code: code, error_message: 'internal' }] })
    await render()
    await waitForCondition(() => !!button('prepareAgain'), 'failed job')
    expect(container.textContent).toContain(label(message))
    expect(container.querySelector('[role="alert"] a')?.getAttribute('href')).toBe(destination)
    expect(container.textContent).not.toContain('internal')
})
