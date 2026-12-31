import { useQuery } from '@tanstack/react-query'
import { act, createElement } from 'react'
import { afterEach, expect, it, vi } from 'vitest'
import { SdatInboxPanel } from '../src/features/imports/SdatInboxPanel'
import { uploadSdat } from '../src/features/imports/sdatUpload'
import { queryKeys } from '../src/lib/api/queryKeys'
import { renderWithProviders, setInputValue } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'

const { fetchSdatInbox, sdatAction, createNonImportedMeterId } = vi.hoisted(() => ({
    fetchSdatInbox: vi.fn(), sdatAction: vi.fn(), createNonImportedMeterId: vi.fn(),
}))
vi.mock('../src/lib/api/sdatIntakes', () => ({ fetchSdatInbox, sdatAction }))
vi.mock('../src/features/imports/sdatUpload', async original => ({ ...await original(), uploadSdat: vi.fn() }))
vi.mock('../src/lib/api/zev', () => ({
    createNonImportedMeterId,
    fetchMeteringPoints: async () => [{ id: 'a', zev: 'local', meter_type: 'consumption', meter_id: 'CH9999901234500000000000000000001' }],
}))
vi.mock('../src/lib/appSettings', () => ({ useAppSettings: () => ({ settings: {} }) }))
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast: vi.fn() }) }))
vi.mock('react-i18next', () => ({
    useTranslation: () => ({ t: (key: string, values?: Record<string, string>) => key + (
        values?.reference ?? (values?.source ? values.source + ' ' + values.target : '')
    ) }),
}))
vi.mock('../src/components/CivilDateInput', () => ({
    CivilDateInput: ({ onChange }: { onChange: (date: string) => void }) =>
        createElement('input', { type: 'date', onChange: (e: React.ChangeEvent<HTMLInputElement>) => onChange(e.target.value) }),
}))

const cleanups: Array<() => void> = []
afterEach(() => {
    cleanups.splice(0).forEach(cleanup => cleanup())
    vi.useRealTimers()
    vi.resetAllMocks()
})

const history = vi.fn()
function Inbox() {
    const { data } = useQuery({ queryKey: queryKeys.metering.importLogs(), queryFn: history })
    return createElement(SdatInboxPanel, {
        canWrite: true, accountId: 1, zevId: 'local', importLogs: data ?? [], onOpenProtocol: vi.fn(),
    })
}

async function mount() {
    history.mockResolvedValue([])
    const { container } = await renderWithProviders(createElement(Inbox), cleanups)
    await waitForCondition(() => !!container.querySelector('details'), 'SDAT inbox')
    if (!container.querySelector('details')!.open) act(() => container.querySelector('summary')!.click())
    return container
}

it('identifies the selected upload and cancels only after confirmation', async () => {
    const items = ['aaaaaaaa-upload', 'bbbbbbbb-upload'].map(id => ({
        id, state: 'receiving', actions: ['cancel'], length: 100, offset: 50,
    }))
    fetchSdatInbox.mockResolvedValue({ items })
    const page = await mount()
    expect(page.textContent).toContain('#aaaaaaaa')
    const cancel = page.querySelectorAll<HTMLButtonElement>('.card button')[1]
    act(() => cancel.click())
    expect(page.querySelector('[role=dialog] h3')?.textContent).toContain('bbbbbbbb')
    act(() => page.querySelector<HTMLButtonElement>('[role=dialog] .button-secondary')!.click())
    expect(sdatAction).not.toHaveBeenCalled()
    act(() => cancel.click())
    await act(async () => page.querySelector<HTMLButtonElement>('[role=dialog] .button-danger')!.click())
    expect(sdatAction).toHaveBeenCalledExactlyOnceWith(items[1].id, 'cancel', expect.any(AbortSignal))
})

it('polls pending readings, refreshes the protocol once and stops for settlement', async () => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
    const pending = { id: 'a', state: 'stored', processing: true, actions: [] }
    const settlement = { ...pending, id: 'b', processing: false }
    fetchSdatInbox.mockResolvedValueOnce({ items: [pending, settlement] })
        .mockResolvedValue({ items: [{ ...pending, processing: false, consumed_at: 'now', result_id: 'log' }, settlement] })
    const page = await mount()
    expect(page.textContent).toContain('inbox.processing')
    history.mockResolvedValue([{ id: 'log' }])
    await act(async () => { await vi.advanceTimersByTimeAsync(3000) })
    await waitForCondition(() => !!page.textContent?.includes('actions.openProtocol'), 'completed import protocol')
    const calls = fetchSdatInbox.mock.calls.length
    await act(async () => { await vi.advanceTimersByTimeAsync(6000) })
    expect(fetchSdatInbox).toHaveBeenCalledTimes(calls)
    expect(history).toHaveBeenCalledTimes(2)
})

it.each([
    [400, { receipt_ref: ['private'] }, 'inbox.invalidProof'],
    [429, { code: 'capacity', detail: 'private' }, 'inbox.capacity'],
    [429, { code: 'throttled', detail: 'private', params: { wait_seconds: 30 } }, 'apiErrors.throttledWithWait'],
])('preserves the upload form on %i and shows %j safely', async (status, data, message) => {
    fetchSdatInbox.mockResolvedValue({ items: [], routes: [{ id: 'first' }, { id: 'second' }] })
    vi.mocked(uploadSdat).mockRejectedValue({ isAxiosError: true, response: { status, data } })
    const page = await mount()
    const form = page.querySelector('form')!
    const proof = form.querySelector<HTMLInputElement>('[name=proof]')!
    form.querySelector('select')!.value = 'second'
    act(() => {
        setInputValue(proof, 'reference')
        form.querySelectorAll<HTMLInputElement>('input[type=date]').forEach(date => setInputValue(date, '2026-07-01'))
    })
    await act(async () => { form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true })) })
    expect(page.querySelector('[role=alert]')?.textContent).toBe(message.startsWith('apiErrors') ? message : 'pages.imports.' + message)
    expect(proof.value).toBe('reference')
    expect(form.querySelector('select')!.value).toBe('second')
})

it('shows both full meter identifiers before confirming a mapping', async () => {
    const proposal = { id: 'p', source: 'CH9999901234500000000000000000007', direction: 'consumption' }
    fetchSdatInbox.mockResolvedValue({ items: [{ id: 'r', state: 'needs_mapping', actions: ['map'], proposals: [proposal] }] })
    const page = await mount()
    await waitForCondition(() => !!page.querySelector('option[value=a]'), 'local metering point')
    page.querySelector('select')!.value = 'a'
    act(() => { page.querySelector('form')!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true })) })
    const dialog = page.querySelector('[role=dialog]')!
    expect(dialog.textContent).toContain(proposal.source)
    expect(dialog.textContent).toContain('CH9999901234500000000000000000001')
    expect(sdatAction).not.toHaveBeenCalled()
    await act(async () => dialog.querySelector<HTMLButtonElement>('.button-primary')!.click())
    expect(sdatAction).toHaveBeenCalledExactlyOnceWith('r', 'mappings', expect.any(AbortSignal), { proposal_id: 'p', point_id: 'a' })
})

it('records an ID as not imported only after confirmation', async () => {
    const proposal = { id: 'p', source: 'CH9999901234500000000000000000091', direction: 'consumption' }
    fetchSdatInbox.mockResolvedValue({ items: [{ id: 'r', state: 'needs_mapping', actions: ['map'], proposals: [proposal] }] })
    const page = await mount()
    const skip = [...page.querySelectorAll('button')].find(button => button.textContent === 'pages.imports.inbox.skip')!
    act(() => skip.click())
    const dialog = page.querySelector('[role=dialog]')!
    expect(dialog.textContent).toContain(proposal.source)
    expect(createNonImportedMeterId).not.toHaveBeenCalled()
    const calls = fetchSdatInbox.mock.calls.length
    await act(async () => dialog.querySelector<HTMLButtonElement>('.button-primary')!.click())
    expect(createNonImportedMeterId).toHaveBeenCalledExactlyOnceWith('local', proposal.source)
    expect(fetchSdatInbox.mock.calls.length).toBeGreaterThan(calls)
    expect(sdatAction).not.toHaveBeenCalled()
})
