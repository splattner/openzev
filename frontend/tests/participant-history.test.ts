import { act } from 'react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import i18n from '../src/i18n'
import { api } from '../src/lib/api/client'
import { queryKeys } from '../src/lib/api/queryKeys'
import { downloadBlob } from '../src/lib/downloadBlob'
import type { ParticipantHistory } from '../src/types/api'
import { card, participantCards } from './helpers/participantCards'
import { renderWithProviders } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'

vi.mock('../src/lib/downloadBlob', () => ({ downloadBlob: vi.fn() }))

const history: ParticipantHistory = {
    assignments: [
        { id: 'meter-a', meter_id: 'CH+42', location_description: 'Garage', valid_from: '2020-01-02', valid_to: '2020-05-31', allocation_mode: 'community' },
    ],
    contracts: [
        { version: 2, document_number: 'CTR-2', rendered_on: '2026-02-04' },
        { version: 1, document_number: 'CTR-1', rendered_on: '2026-01-04' },
    ],
}
const cleanups: Array<() => void> = []
beforeEach(async () => { await i18n.changeLanguage('en') })
afterEach(() => {
    cleanups.splice(0).forEach(cleanup => cleanup())
    vi.restoreAllMocks()
    vi.mocked(downloadBlob).mockClear()
})

function button(parent: ParentNode, name: string) {
    const match = [...parent.querySelectorAll('button')].find(b => (b.getAttribute('aria-label') ?? b.textContent) === name)
    if (!match) throw new Error(`Missing button: ${name}`)
    return match
}

function disclosure(id = 'anna') {
    return button(document.getElementById(`participant-row-${id}`)!, i18n.t('pages.participants.history.show', { name: 'Anna Example' }))
}

async function openHistory() {
    const toggle = disclosure()
    await act(async () => toggle.click())
    const details = document.getElementById(toggle.getAttribute('aria-controls')!)!
    await waitForCondition(() => !!details.textContent?.includes('CTR-1'), 'issued contracts')
    return { toggle, details }
}

it('loads assignment windows on demand for a viewer without exposing the row menu', async () => {
    const get = vi.spyOn(api, 'get').mockResolvedValueOnce({ data: history })
    const { container } = await renderWithProviders(participantCards(card(), { readOnly: true }), cleanups)
    expect(get).not.toHaveBeenCalled()
    expect(container.querySelector('[aria-haspopup="menu"]')).toBeNull()
    expect(disclosure().getAttribute('aria-expanded')).toBe('false')
    const { toggle, details } = await openHistory()
    expect(get).toHaveBeenCalledWith('/zev/participants/anna/history/', expect.objectContaining({ params: { zev_id: 'zev-1' } }))
    expect(details.querySelector('h3')?.textContent).toBe('Meter assignments')
    expect(details.querySelector('a')?.getAttribute('href')).toBe('/metering/points?search=CH%2B42')
    expect(details.textContent).toContain('Garage')
    expect(details.textContent).toContain('2020-01-02 – 2020-05-31')
    expect(details.textContent).toContain(i18n.t('pages.meteringPoints.assignmentState.ended'))
    expect(details.textContent).toContain(i18n.t('pages.meteringPoints.communityBadge'))
    expect(details.textContent).toContain(i18n.t('pages.participants.history.currentDetails'))
    await act(async () => toggle.click())
    expect(details.isConnected).toBe(false)
    expect(toggle.hasAttribute('aria-controls')).toBe(false)
})

it('toggles from the row while leaving actions and text selection alone', async () => {
    const get = vi.spyOn(api, 'get').mockResolvedValueOnce({ data: history })
    const edit = vi.fn()
    const issue = vi.fn()
    const entry = { ...card({ address_line1: 'Sonnenweg 2' }), meterLabel: 'Garage 2' }
    const { container } = await renderWithProviders(participantCards(entry, { onStartEdit: edit, onDownloadContract: issue }), cleanups)
    const row = container.querySelector('tbody tr')!
    const toggle = disclosure()
    const address = [...row.querySelectorAll('span')].find(span => span.textContent === 'Sonnenweg 2')!
    expect(row.textContent).toContain('Garage 2')
    act(() => {
        button(row, 'Anna Example').click()
        button(row, i18n.t('pages.participants.downloadContract')).click()
        window.getSelection()!.selectAllChildren(address)
        address.click()
        window.getSelection()!.removeAllRanges()
    })
    expect(edit).toHaveBeenCalledWith(entry.participant)
    expect(issue).toHaveBeenCalledWith(entry.participant)
    expect(get).not.toHaveBeenCalled()
    await act(async () => address.click())
    await waitForCondition(() => !!container.textContent?.includes('CTR-1'), 'expanded row')
    expect(toggle.getAttribute('aria-expanded')).toBe('true')
    act(() => address.click())
    expect(toggle.getAttribute('aria-expanded')).toBe('false')
    expect(issue).toHaveBeenCalledTimes(1)
})

it('retries only the selected PDF and never invokes issuance', async () => {
    const blob = new Blob(['first'])
    const get = vi.spyOn(api, 'get').mockResolvedValueOnce({ data: history })
        .mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce({ data: blob })
    const issue = vi.fn()
    await renderWithProviders(participantCards(card(), { readOnly: true, onDownloadContract: issue }), cleanups)
    const { details } = await openHistory()
    await act(async () => button(details, 'Download CTR-1, version 1 (PDF)').click())
    await waitForCondition(() => !!details.querySelector('[role="alert"]'), 'download error')
    expect(downloadBlob).not.toHaveBeenCalled()
    await act(async () => button(details, 'Retry').click())
    await waitForCondition(() => !details.querySelector('[role="alert"]'), 'successful retry')
    for (const attempt of [2, 3]) {
        expect(get).toHaveBeenNthCalledWith(attempt, '/zev/participants/anna/contract-versions/1/', {
            params: { zev_id: 'zev-1' }, responseType: 'blob',
        })
    }
    expect(downloadBlob).toHaveBeenCalledWith(blob, 'CTR-1_v1.pdf')
    expect(issue).not.toHaveBeenCalled()
})

it('marks the pending version and skips saving a PDF that arrives after collapse', async () => {
    const pending = Promise.withResolvers<{ data: Blob }>()
    vi.spyOn(api, 'get').mockResolvedValueOnce({ data: history }).mockReturnValueOnce(pending.promise)
    await renderWithProviders(participantCards(), cleanups)
    const { toggle, details } = await openHistory()
    const older = button(details, 'Download CTR-1, version 1 (PDF)')
    await act(async () => older.click())
    await waitForCondition(() => older.getAttribute('aria-busy') === 'true', 'version download')
    expect(button(details, 'Download CTR-2, version 2 (PDF)').getAttribute('aria-busy')).toBe('false')
    await act(async () => toggle.click())
    await act(async () => pending.resolve({ data: new Blob(['first']) }))
    expect(downloadBlob).not.toHaveBeenCalled()
})

it('keeps same-name rows independent and retries an empty history in place', async () => {
    const get = vi.spyOn(api, 'get').mockResolvedValueOnce({ data: history }).mockRejectedValueOnce(new Error('offline'))
        .mockResolvedValueOnce({ data: { assignments: [], contracts: [] } })
    const rows = [card(), card({ id: 'second' })]
    const { container } = await renderWithProviders(participantCards(rows[0], { participantCards: rows, filteredParticipants: rows }), cleanups)
    const { toggle } = await openHistory()
    const second = disclosure('second')
    await act(async () => second.click())
    await waitForCondition(() => !!container.querySelector('[role="alert"]'), 'row error')
    expect(container.textContent).toContain('CTR-1')
    await act(async () => button(container, 'Retry').click())
    await waitForCondition(() => !!container.textContent?.includes('No assignments recorded.'), 'empty assignments')
    expect(container.textContent).toContain('No contract issued yet.')
    expect(get.mock.calls.at(-1)?.[0]).toBe('/zev/participants/second/history/')
    await act(async () => toggle.click())
    expect(container.textContent).not.toContain('CTR-1')
    expect(second.getAttribute('aria-expanded')).toBe('true')
})

it.each([401, 403, 404])('keeps history on a transient failure and clears it on %i', async status => {
    vi.spyOn(api, 'get').mockResolvedValueOnce({ data: history }).mockRejectedValueOnce(new Error('offline'))
        .mockRejectedValueOnce({ isAxiosError: true, response: { status } }).mockRejectedValueOnce(new Error('offline'))
    const { client } = await renderWithProviders(participantCards(), cleanups)
    const { details } = await openHistory()
    const queryKey = queryKeys.zev.participantHistory('zev-1', 'anna')
    const refresh = () => act(async () => { await client.invalidateQueries({ queryKey }) })
    await refresh()
    await waitForCondition(() => !!details.textContent?.includes(i18n.t('common.refreshError')), 'refresh warning')
    expect(details.textContent).toContain('CTR-1')
    await refresh()
    await waitForCondition(() => !!details.querySelector('[role="alert"]'), 'access error')
    expect(details.textContent).not.toContain('CTR-1')
    await refresh()
    expect(client.getQueryState(queryKey)?.error?.message).toBe('offline')
    expect(client.getQueryData(queryKey)).toBeNull()
    expect(details.textContent).not.toContain('CTR-1')
})
