import { act, createElement, useLayoutEffect } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router-dom'
import { MantineProvider } from '@mantine/core'
import { QueryClient, QueryClientProvider, QueryObserver } from '@tanstack/react-query'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { setInputValue } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'
import type { Participant, ParticipantInput } from '../src/types/api'
import type { ParticipantFormModal } from '../src/features/participants/ParticipantFormModal'
import type { ParticipantCardsSection } from '../src/features/participants/ParticipantCardsSection'
import type { ParticipantToolbar } from '../src/features/participants/ParticipantToolbar'
import type { ComponentProps } from 'react'

const state = vi.hoisted(() => ({
    zevId: 'A', userId: 1, session: 0, relation: 'manager', write: vi.fn(), remove: vi.fn(), anonymize: vi.fn(), onboardingWrite: vi.fn(), toast: vi.fn(),
    fetchParticipants: vi.fn(), fetchParties: vi.fn(), mapTiles: vi.fn().mockResolvedValue(null),
    fetchExport: vi.fn(), download: vi.fn(), saveBlob: vi.fn(),
    issueContract: vi.fn(), advisory: vi.fn(), hasSite: false,
    unlinked: null as ((id: string) => void) | null,
    form: null as ComponentProps<typeof ParticipantFormModal> | null,
    cards: null as ComponentProps<typeof ParticipantCardsSection> | null,
    toolbar: null as ComponentProps<typeof ParticipantToolbar> | null,
}))
vi.mock('../src/lib/auth', () => ({ useAuth: () => {
    const session = state.session
    return { user: { id: state.userId, role: 'user' }, isCurrentSession: () => session === state.session }
} }))
vi.mock('../src/lib/managedZev', () => {
    const useManagedZev = () => ({
        selectedZevId: state.zevId, relation: state.relation, isLoading: false,
        selectedZev: { id: state.zevId, name: state.zevId, ...(state.hasSite && { grid_operator_elcom_id: 625, postal_code: '3110' }) },
    })
    return { useManagedZev, useOptionalManagedZev: useManagedZev }
})
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast: state.toast }) }))
vi.mock('react-i18next', async importOriginal => ({
    ...await importOriginal<typeof import('react-i18next')>(), useTranslation: () => ({ t: (key: string) => key, i18n: { resolvedLanguage: 'en' } }),
}))
vi.mock('../src/lib/appSettings', () => ({
    toDayJsDateFormat: () => 'YYYY-MM-DD',
    useAppSettings: () => ({ settings: {} }), formatShortDate: (date: string) => date, formatDateTime: (date: string) => date,
}))
vi.mock('../src/lib/api/exports', () => ({ fetchParticipantDataExport: state.fetchExport, downloadExportJob: state.download }))
vi.mock('../src/lib/api/tariffs', async importOriginal => ({
    ...await importOriginal(), fetchElcomAdvisory: state.advisory,
}))
vi.mock('../src/lib/downloadBlob', () => ({ downloadBlob: state.saveBlob }))
vi.mock('../src/lib/api/zev', async importOriginal => ({
    ...await importOriginal(), createParticipant: state.write, updateParticipant: state.write, deleteParticipant: state.remove, anonymizeParticipant: state.anonymize,
    downloadParticipantContractPdf: state.issueContract,
    sendOnboardingLink: state.onboardingWrite, getOnboardingLink: state.onboardingWrite, revokeOnboardingLink: state.onboardingWrite,
    fetchParticipants: state.fetchParticipants, fetchBuildingMapTiles: state.mapTiles, fetchBuildings: async () => [], fetchParties: state.fetchParties,
}))
vi.mock('../src/features/participants/BuildingsMap', () => ({
    BuildingsMap: ({ tiles }: { tiles: { host: string } }) => createElement('div', { 'data-host': tiles.host }),
}))
vi.mock('../src/features/participants/useParticipantAccountLinking', () => ({
    useParticipantAccountLinking: ({ onUnlinked }: { onUnlinked: (id: string) => void }) => {
        state.unlinked = onUnlinked
        return {}
    },
}))
vi.mock('../src/features/participants/ParticipantFormModal', async importOriginal => {
    const { ParticipantFormModal: Form } = await importOriginal<typeof import('../src/features/participants/ParticipantFormModal')>()
    return {
        ParticipantFormModal: (props: ComponentProps<typeof ParticipantFormModal>) => {
            useLayoutEffect(() => { state.form = props }, [props])
            return createElement(Form, props)
        },
    }
})
vi.mock('../src/features/participants/ParticipantToolbar', async importOriginal => {
    const { ParticipantToolbar: Toolbar } = await importOriginal<typeof import('../src/features/participants/ParticipantToolbar')>()
    return {
        ParticipantToolbar: (props: ComponentProps<typeof ParticipantToolbar>) => {
            useLayoutEffect(() => { state.toolbar = props }, [props])
            return createElement(Toolbar, props)
        },
    }
})
vi.mock('../src/features/participants/ParticipantCardsSection', () => ({
    ParticipantCardsSection: (props: ComponentProps<typeof ParticipantCardsSection>) => {
        useLayoutEffect(() => { state.cards = props }, [props])
        return null
    },
}))
import { ParticipantsPage } from '../src/pages/ParticipantsPage'
import { queryKeys } from '../src/lib/api/queryKeys'

const managerList = (zev: string) => queryKeys.managementList(queryKeys.zev.participants(zev), {
    accountId: 1, canWrite: true, role: 'manager',
})
const seedParticipants = (rows: Participant[], zev = 'A') => client.setQueryData(managerList(zev), { rows })
const participants = ['A', 'B'].map(zev => ({ id: `p${zev}`, zev, first_name: 'Name', last_name: zev, valid_from: '2026-01-01' } as Participant))
let root: ReturnType<typeof createRoot>
let client: QueryClient
let container: HTMLDivElement
const firstName = () => container.querySelector<HTMLInputElement>('input[name="first_name"]')
function participantRoute(path = '/participants') {
    return createElement(MantineProvider, null, createElement(MemoryRouter, { initialEntries: [path] },
        createElement(QueryClientProvider, { client }, createElement(ParticipantsPage)),
    ))
}
async function render(path?: string) {
    await act(async () => root.render(participantRoute(path)))
}
beforeEach(async () => {
    vi.clearAllMocks()
    state.zevId = 'A'
    state.userId = 1
    state.session = 0
    state.hasSite = false
    state.relation = 'manager'
    state.fetchParticipants.mockImplementation(async (zev: string) => participants.filter(row => row.zev === zev))
    state.fetchParties.mockResolvedValue([])
    container = document.createElement('div')
    document.body.append(container)
    root = createRoot(container)
    client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity }, mutations: { retry: false } } })
    for (const participant of participants) seedParticipants([participant], participant.zev)
    await render()
})
afterEach(() => { act(() => root.unmount()); client.clear(); container.remove() })

it('patches a cleared allocation weight with the default', async () => {
    const saved = { ...participants[0], allocation_weight: '2.0000', email: 'a@example.test' }
    act(() => { seedParticipants([saved]) })
    await waitForCondition(() => state.cards!.participantCards[0].participant.allocation_weight === '2.0000', 'saved weight')
    state.write.mockResolvedValueOnce({ ...saved, allocation_weight: '1.0000' })
    act(() => state.cards!.onStartEdit(saved))
    const weight = container.querySelector<HTMLInputElement>('input[name="allocation_weight"]')!
    act(() => setInputValue(weight, ''))
    await act(async () => container.querySelector<HTMLButtonElement>('form button[type="submit"]')!.click())
    expect(state.write).toHaveBeenCalledWith('pA', expect.objectContaining({ allocation_weight: '1' }))
})

async function openContactPicker() {
    state.fetchParties.mockResolvedValue([
        { id: 'anna', display_name: 'Anna Consumer', first_name: 'Anna', email: 'anna@example.test', participations: [{ id: 'first' }] },
        { id: 'otto', display_name: 'Otto Vorbesitzer', email: '', requires_independent_login: true, participations: [] },
    ])
    act(() => state.toolbar!.onOpenCreateModal())
    await waitForCondition(() => !!container.querySelector('option[value="anna"]'), 'contact options')
    const select = container.querySelector('option[value="anna"]')!.closest('select')!
    const pick = (id: string) => act(() => {
        select.value = id
        select.dispatchEvent(new Event('change', { bubbles: true }))
    })
    return { pick, select, submit: container.querySelector<HTMLButtonElement>('form button[type="submit"]')! }
}

it('restores the new contact draft after multiple picks and never submits it with an existing party', async () => {
    const { pick, submit } = await openContactPicker()
    act(() => {
        setInputValue(firstName()!, 'Draft')
        setInputValue(container.querySelector('input[name="email"]')!, 'unfinished')
        setInputValue(container.querySelector('input[name="allocation_weight"]')!, '2')
    })
    pick('anna')
    expect(container.textContent).toContain('anna@example.test')
    expect(firstName()).toBeNull()
    pick('otto')
    act(() => setInputValue(container.querySelector('input[name="party_email_if_missing"]')!, 'other@example.test'))
    pick('')
    expect(firstName()!.value).toBe('Draft')
    expect(container.querySelector<HTMLInputElement>('input[name="email"]')!.value).toBe('unfinished')
    pick('anna')
    state.write.mockResolvedValueOnce(participants[0])
    await act(async () => submit.click())
    expect(state.write).toHaveBeenCalledExactlyOnceWith({
        zev: 'A', party: 'anna', valid_from: expect.any(String), valid_to: null, notes: '', allocation_weight: '2',
    })
})

it('adds an email explicitly to the selected shared contact without sending draft details', async () => {
    const { pick, submit } = await openContactPicker()
    pick('otto')
    const email = container.querySelector<HTMLInputElement>('input[name="party_email_if_missing"]')!
    expect(document.getElementById(email.getAttribute('aria-describedby')!)?.textContent).toContain('pages.participants.form.partyNeedsEmail')
    expect(submit.textContent).toContain('pages.participants.form.addEmailAndCreate')
    await act(async () => submit.click())
    expect(state.write).not.toHaveBeenCalled()
    act(() => setInputValue(email, 'otto@example.test'))
    state.write.mockResolvedValueOnce(participants[0])
    await act(async () => submit.click())
    expect(state.write).toHaveBeenCalledExactlyOnceWith({
        zev: 'A', party: 'otto', party_email_if_missing: 'otto@example.test', valid_from: expect.any(String), valid_to: null, notes: '',
    })
})

it('explains the independent login requirement for a former issuer and retains the draft on refusal', async () => {
    const { pick, submit } = await openContactPicker()
    pick('otto')
    expect(container.textContent).toContain('pages.participants.form.independentLogin')
    const email = container.querySelector<HTMLInputElement>('input[name="party_email_if_missing"]')!
    act(() => setInputValue(email, 'otto@example.test'))
    state.write.mockRejectedValueOnce({ isAxiosError: true, response: { data: { user: ['Login required'] } } })
    await act(async () => submit.click())
    await waitForCondition(() => state.toast.mock.calls.length > 0, 'login guidance')
    expect(state.toast).toHaveBeenCalledWith('pages.participants.form.checkLogin', 'error')
    expect(email.value).toBe('otto@example.test')
})

it('offers a retry when loading contacts fails without losing the new contact draft', async () => {
    state.fetchParties.mockRejectedValueOnce(new Error('Offline')).mockResolvedValueOnce([{ id: 'anna', display_name: 'Anna' }])
    act(() => state.toolbar!.onOpenCreateModal())
    const retry = () => container.querySelector<HTMLButtonElement>('.notice--retry button')
    await waitForCondition(() => !!retry(), 'retry contact lookup')
    act(() => setInputValue(firstName()!, 'Draft'))
    await act(async () => retry()!.click())
    await waitForCondition(() => !!container.querySelector('option[value="anna"]'), 'contacts loaded')
    expect(firstName()!.value).toBe('Draft')
})

it('retries a failed refresh after a concurrent email change without resubmitting the stale address', async () => {
    const { pick, submit } = await openContactPicker()
    pick('otto')
    const email = () => container.querySelector<HTMLInputElement>('input[name="party_email_if_missing"]')
    act(() => {
        setInputValue(email()!, 'stale@example.test')
        setInputValue(container.querySelector('input[name="allocation_weight"]')!, '2')
    })
    state.write.mockRejectedValueOnce({ isAxiosError: true, response: { data: { code: 'participant_contact_changed' } } })
    state.fetchParties.mockRejectedValueOnce(new Error('Offline')).mockResolvedValueOnce([
        { id: 'otto', display_name: 'Otto Vorbesitzer', email: 'saved@example.test' },
    ])
    await act(async () => submit.click())
    const retry = () => container.querySelector<HTMLButtonElement>('.notice--retry button')
    await waitForCondition(() => !!retry(), 'retry failed contact refresh')
    expect(email()!.value).toBe('stale@example.test')
    expect(container.textContent).not.toContain('pages.participants.form.partyUnavailable')
    await act(async () => retry()!.click())
    await waitForCondition(() => !!container.textContent?.includes('saved@example.test'), 'updated contact address')
    expect(email()).toBeNull()
    state.write.mockResolvedValueOnce(participants[0])
    await act(async () => submit.click())
    expect(state.write).toHaveBeenNthCalledWith(2, {
        zev: 'A', party: 'otto', valid_from: expect.any(String), valid_to: null, notes: '', allocation_weight: '2',
    })
})

it('keeps a stale selection visible and blocks submission if the contact disappears', async () => {
    const { pick, select, submit } = await openContactPicker()
    pick('otto')
    state.fetchParties.mockRejectedValueOnce(new Error('Offline')).mockResolvedValueOnce([])
    await act(async () => { await client.invalidateQueries({ queryKey: queryKeys.zev.parties('A') }) })
    const retry = () => container.querySelector<HTMLButtonElement>('.notice--retry button')
    await waitForCondition(() => !!retry(), 'retry contact refresh')
    await act(async () => retry()!.click())
    await waitForCondition(() => select.selectedOptions[0]?.disabled, 'unavailable selection')
    expect(submit.disabled).toBe(true)
    expect(select.getAttribute('aria-invalid')).toBe('true')
    await act(async () => { select.form!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true })) })
    expect(state.write).not.toHaveBeenCalled()
    pick('')
    expect(submit.disabled).toBe(false)
})

it('preserves participant edits on refresh retry', async () => {
    act(() => state.cards!.onStartEdit(participants[0]))
    const field = firstName()!
    await act(async () => setInputValue(field, 'Unsaved'))
    state.fetchParticipants.mockRejectedValueOnce(new Error('Offline'))
    await act(async () => { await client.invalidateQueries({ queryKey: managerList('A') }) })
    const warning = () => container.querySelector('[role="dialog"] .warning-banner')
    await waitForCondition(() => !!warning(), 'refresh warning inside the open form')
    expect(warning()?.textContent).toContain('common.refreshError')
    expect(firstName()).toBe(field)
    expect(field.value).toBe('Unsaved')

    state.fetchParticipants.mockResolvedValueOnce([{ ...participants[0], email: 'new@example.test' }])
    await act(async () => warning()!.querySelector('button')!.click())
    await waitForCondition(() => !warning(), 'participant retry completed')
    expect(state.fetchParticipants).toHaveBeenLastCalledWith('A')
    expect(firstName()).toBe(field)
    expect(field.value).toBe('Unsaved')
    expect(container.querySelector<HTMLInputElement>('input[name="email"]')?.value).toBe('new@example.test')

    state.write.mockResolvedValueOnce({ ...participants[0], first_name: 'Unsaved', email: 'new@example.test' })
    state.fetchParticipants.mockRejectedValueOnce(new Error('Offline'))
    await act(async () => container.querySelector<HTMLButtonElement>('form button[type="submit"]')!.click())
    await waitForCondition(() => !!container.querySelector('.warning-banner') && !firstName(), 'post-save refresh failed')
    expect(state.write).toHaveBeenCalledWith('pA', expect.objectContaining({ first_name: 'Unsaved', email: 'new@example.test' }))
    expect(state.cards!.readOnly).toBe(true)
    state.fetchParticipants.mockResolvedValueOnce([{ ...participants[0], first_name: 'Unsaved' }])
    await act(async () => container.querySelector<HTMLButtonElement>('.warning-banner button')!.click())
    await waitForCondition(() => !state.cards!.readOnly, 'edits available again')
    expect(state.cards!.participantCards[0].participant.first_name).toBe('Unsaved')
})

it('does not ask to discard server-only updates after Retry', async () => {
    act(() => state.cards!.onStartEdit(participants[0]))
    state.fetchParticipants.mockRejectedValueOnce(new Error('Offline'))
    await act(async () => { await client.invalidateQueries({ queryKey: managerList('A') }) })
    await waitForCondition(() => !!container.querySelector('.warning-banner button'), 'retry')
    const retry = container.querySelector<HTMLButtonElement>('.warning-banner button')!
    state.fetchParticipants.mockResolvedValueOnce([{ ...participants[0], email: 'new@example.test' }])
    await act(async () => {
        retry.dispatchEvent(new Event('pointerdown', { bubbles: true }))
        retry.click()
    })
    await waitForCondition(() => !container.querySelector('.warning-banner'), 'retry completed')
    act(() => container.querySelector<HTMLButtonElement>('.form-modal-close')!.click())
    expect(firstName()).toBeNull()
    expect(container.querySelector('.confirm-dialog')).toBeNull()
})

it('rechecks submitted validity errors when the participant refreshes', async () => {
    const invalid = { ...participants[0], email: 'a@example.test', valid_to: '2025-12-31' }
    seedParticipants([invalid])
    await render()
    act(() => state.cards!.onStartEdit(invalid))
    await act(async () => container.querySelector<HTMLButtonElement>('form button[type="submit"]')!.click())
    expect(container.querySelector('.field-error')).not.toBeNull()
    state.fetchParticipants.mockResolvedValueOnce([{ ...invalid, first_name: 'Updated' }])
    await act(async () => { await client.invalidateQueries({ queryKey: managerList('A') }) })
    await waitForCondition(() => firstName()?.value === 'Updated', 'untouched name refreshed')
    expect(container.querySelector('.field-error')).not.toBeNull()
    state.fetchParticipants.mockResolvedValueOnce([{ ...invalid, valid_to: null }])
    await act(async () => { await client.invalidateQueries({ queryKey: managerList('A') }) })
    await waitForCondition(() => !container.querySelector('.field-error'), 'valid server dates')
    expect(state.write).not.toHaveBeenCalled()
})

it('blocks the previous list and draft when the first read after losing write access fails', async () => {
    act(() => state.cards!.onStartEdit(participants[0]))
    await act(async () => setInputValue(firstName()!, 'Unsaved'))
    state.relation = 'viewer'
    state.fetchParticipants.mockRejectedValueOnce(new Error('Offline'))
    await render()
    await waitForCondition(() => !!container.querySelector('.error-banner'), 'viewer list failed')
    expect(firstName()).toBeNull()
    expect(container.querySelector('.page-toolbar')).toBeNull()
    expect(container.querySelector('.warning-banner')).toBeNull()
})

it('closes an open ZIP and discards its late download when the membership refreshes as archived', async () => {
    state.fetchExport.mockResolvedValue({
        id: 'zip', status: 'completed', completed_at: new Date().toISOString(),
        file_expires_at: new Date(Date.now() + 60_000).toISOString(),
    })
    const download = Promise.withResolvers<Blob>()
    state.download.mockReturnValueOnce(download.promise)
    act(() => state.cards!.onExportData(participants[0]))
    const button = () => [...container.querySelectorAll('button')].find(node => node.textContent === 'pages.participants.dataExport.download')
    await waitForCondition(() => !!button(), 'ready ZIP')
    await act(async () => button()!.click())
    const signal = state.download.mock.calls[0][1] as AbortSignal
    act(() => {
        seedParticipants([{ ...participants[0], anonymized_at: new Date().toISOString() }])
    })
    await waitForCondition(() => signal.aborted, 'download aborted')
    expect(container.textContent).not.toContain('pages.participants.dataExport.action')
    await act(async () => download.resolve(new Blob()))
    expect(state.saveBlob).not.toHaveBeenCalled()
})

it('suspends a mounted map during refresh and respects a new provider or disabled map', async () => {
    const key = queryKeys.zev.buildingMapTiles()
    const host = () => container.querySelector<HTMLElement>('[data-host]')?.dataset.host
    state.mapTiles.mockResolvedValueOnce({ host: 'old.example' })
    await act(async () => { await client.invalidateQueries({ queryKey: key }) })
    await waitForCondition(() => host() === 'old.example', 'first provider')

    const refresh = Promise.withResolvers<{ host: string }>()
    state.mapTiles.mockReturnValueOnce(refresh.promise)
    act(() => { void client.invalidateQueries({ queryKey: key }) })
    await waitForCondition(() => !host(), 'old provider removed while refreshing')
    await act(async () => refresh.resolve({ host: 'new.example' }))
    await waitForCondition(() => host() === 'new.example', 'replacement provider')

    await act(async () => { await client.invalidateQueries({ queryKey: key }) })
    await waitForCondition(() => !host(), 'disabled map')
    expect(client.getQueryData(key)).toBeNull()
})

it('discards the contract preview across a community switch even if the comparison is still pending', async () => {
    state.hasSite = true
    const pending = Promise.withResolvers<unknown>()
    state.advisory.mockReturnValueOnce(pending.promise)
    await render()
    await act(async () => state.cards!.onDownloadContract(participants[0]))
    expect(state.advisory).toHaveBeenCalledWith('A', expect.any(String))
    expect(document.querySelector('.elcom-comparison')).not.toBeNull()
    state.zevId = 'B'
    await render()
    expect(document.querySelector('.elcom-comparison')).toBeNull()
    state.zevId = 'A'
    await render()
    await act(async () => pending.resolve({ status: 'unavailable', profiles: [] }))
    expect(document.querySelector('.elcom-comparison')).toBeNull()
    expect(state.issueContract).not.toHaveBeenCalled()
})

it('refreshes only the issued contract’s participation when its first history read is still pending', async () => {
    const queryKey = queryKeys.zev.participantHistory('A', 'pA')
    const other = queryKeys.zev.participantHistory('A', 'other')
    client.setQueryData(other, [])
    const pending = Promise.withResolvers<number[]>()
    const read = vi.fn().mockReturnValueOnce(pending.promise).mockResolvedValue([2, 1])
    const observer = new QueryObserver(client, { queryKey, queryFn: read })
    const unsubscribe = observer.subscribe(() => undefined)
    try {
        state.issueContract.mockResolvedValueOnce(undefined)
        await act(async () => state.cards!.onDownloadContract(participants[0]))
        pending.resolve([1])
        await vi.waitFor(() => expect(observer.getCurrentResult().data).toEqual([2, 1]))
        expect(read).toHaveBeenCalledTimes(2)
        expect(client.getQueryState(other)?.isInvalidated).toBe(false)
    } finally {
        unsubscribe()
    }
})

it.each([
    ['create', 'success'], ['update', 'success'], ['create', 'error'], ['update', 'error'],
])('keeps B’s replacement draft after A’s delayed %s %s', async (mode, outcome) => {
    let resolve!: (value: Participant) => void
    let reject!: (error: Error) => void
    state.write.mockReturnValue(new Promise<Participant>((done, fail) => { resolve = done; reject = fail }))
    const periodA = queryKeys.invoices.periodOverview('A', '2026-01-01', '2026-01-31')
    const periodB = queryKeys.invoices.periodOverview('B', '2026-01-01', '2026-01-31')
    client.setQueryData(periodA, { rows: [] })
    client.setQueryData(periodB, { rows: [] })
    act(() => {
        if (mode === 'create') state.toolbar!.onOpenCreateModal()
        else state.cards!.onStartEdit(participants[0])
    })
    act(() => state.form!.onSubmit({ first_name: 'Saved A' } as ParticipantInput))
    await waitForCondition(() => state.write.mock.calls.length > 0, 'participant write submitted')
    state.zevId = 'B'
    await render()
    act(() => {
        if (mode === 'create') state.toolbar!.onOpenCreateModal()
        else state.cards!.onStartEdit(participants[1])
    })
    const draft = firstName()!
    await act(async () => setInputValue(draft, 'B’s unsaved work'))
    await act(async () => {
        if (outcome === 'success') resolve(participants[0])
        else reject(new Error('Old failure'))
    })
    await waitForCondition(() => client.getMutationCache().getAll()[0].state.status === (outcome === 'success' ? 'success' : 'error'), 'participant write completion')
    expect(firstName()).toBe(draft)
    expect(draft.value).toBe('B’s unsaved work')
    expect(state.form!.initialParticipant?.id).toBe(mode === 'update' ? 'pB' : undefined)
    expect(state.toast).not.toHaveBeenCalled()
    expect(client.getQueryState(periodA)?.isInvalidated).toBe(outcome === 'success')
    expect(client.getQueryState(periodB)?.isInvalidated).toBe(false)
})

async function startDelete() {
    act(() => state.cards!.onConfirmDelete(participants[0], 'Name A'))
    await act(async () => container.querySelector<HTMLButtonElement>('.confirm-dialog .button-danger')!.click())
    await waitForCondition(() => state.remove.mock.calls.length > 0, 'participant delete submitted')
}

it('removes a deleted row before retrying a failed refresh', async () => {
    state.remove.mockResolvedValueOnce(undefined)
    state.fetchParticipants.mockRejectedValueOnce(new Error('Offline'))
    await startDelete()
    await waitForCondition(() => !!container.querySelector('.warning-banner'), 'failed refresh after delete')
    expect(state.cards!.participantCards).toEqual([])
})

it('refreshes A’s meters and shared assignments after a delayed delete while B is selected', async () => {
    const deletion = Promise.withResolvers<void>()
    state.remove.mockReturnValueOnce(deletion.promise)
    const metersA = queryKeys.metering.points('A')
    const metersB = queryKeys.metering.points('B')
    const assignments = queryKeys.metering.pointAssignments({ metering_point: 'meter' })
    for (const key of [metersA, metersB, assignments]) client.setQueryData(key, [])

    await startDelete()
    state.zevId = 'B'
    await render()
    await act(async () => deletion.resolve())
    expect(client.getQueryState(metersA)?.isInvalidated).toBe(true)
    expect(client.getQueryState(assignments)?.isInvalidated).toBe(true)
    expect(client.getQueryState(metersB)?.isInvalidated).toBe(false)
    expect(state.toast).not.toHaveBeenCalled()
})

it.each([
    { action: 'create', incomingUser: 2 },
    { action: 'update', incomingUser: 1 },
    { action: 'delete', incomingUser: 2 },
])('discards a delayed $action in the replacement session for user $incomingUser', async ({ action, incomingUser }) => {
    const save = Promise.withResolvers<Participant>()
    const deletion = Promise.withResolvers<void>()
    if (action === 'delete') {
        state.remove.mockReturnValueOnce(deletion.promise)
        await startDelete()
    } else {
        state.write.mockReturnValueOnce(save.promise)
        act(() => {
            if (action === 'create') state.toolbar!.onOpenCreateModal()
            else state.cards!.onStartEdit(participants[0])
        })
        act(() => state.form!.onSubmit({ first_name: 'Saved A' } as ParticipantInput))
        await waitForCondition(() => state.write.mock.calls.length > 0, 'participant save submitted')
    }
    const mutation = client.getMutationCache().getAll()[0]
    state.userId = incomingUser
    state.session += 1
    await act(async () => client.clear())
    const sharedKeys = [queryKeys.zev.list(), queryKeys.invoices.dashboard(), queryKeys.metering.pointAssignments({ metering_point: 'meter' })]
    for (const key of sharedKeys) client.setQueryData(key, [])
    await render()

    await act(async () => {
        if (action === 'delete') deletion.resolve()
        else save.resolve(participants[0])
    })
    await waitForCondition(() => mutation.state.status === 'success', 'outgoing mutation completed')
    for (const key of sharedKeys) expect(client.getQueryState(key)?.isInvalidated).toBe(false)
    expect(state.toast).not.toHaveBeenCalled()
})

it('closes a successful participant save in the submitting scope', async () => {
    state.write.mockResolvedValue(participants[0])
    act(() => state.toolbar!.onOpenCreateModal())
    act(() => state.form!.onSubmit({ first_name: 'Saved A' } as ParticipantInput))
    await waitForCondition(() => !firstName(), 'submitted dialog closes')
    expect(state.toast).toHaveBeenCalledWith('pages.participants.messages.created', 'success')
})

it('classifies membership inclusively using the Swiss civil date for card shares', async () => {
    // It is already 7 October in Zurich, while the UTC date is still 6 October.
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-10-06T22:30:00Z'))
    try {
        const membershipDates = [
            { id: 'starts-today', valid_from: '2026-10-07', valid_to: null },
            { id: 'ends-today', valid_from: '2026-01-01', valid_to: '2026-10-07' },
            { id: 'ended-yesterday', valid_from: '2026-01-01', valid_to: '2026-10-06' },
            { id: 'starts-tomorrow', valid_from: '2026-10-08', valid_to: null },
        ].map(dates => ({ ...participants[0], ...dates }))
        seedParticipants(membershipDates)
        await render()
        expect(Object.fromEntries(state.cards!.participantCards.map(({ participant, validityState }) => [
            participant.id, validityState,
        ]))).toEqual({
            'starts-today': 'current', 'ends-today': 'current',
            'ended-yesterday': 'ended', 'starts-tomorrow': 'upcoming',
        })
    } finally {
        vi.useRealTimers()
    }
})

it('counts and lists the same participants under No metering point', async () => {
    seedParticipants([
        { ...participants[0], id: 'metered', has_metering_point_assignment: true },
        { ...participants[0], id: 'unmetered', has_metering_point_assignment: false },
    ])
    await render()
    expect(state.toolbar!.noMeteringCount).toBe(1)
    act(() => state.toolbar!.onReadinessFilterChange('noMetering'))
    expect(state.cards!.filteredParticipants.map(({ participant }) => participant.id)).toEqual(['unmetered'])
})

it('hides ended participants until the Ended tab is chosen', async () => {
    seedParticipants([
        { ...participants[0], id: 'current', has_metering_point_assignment: false },
        { ...participants[0], id: 'ended', valid_to: '2026-03-31', has_metering_point_assignment: false },
    ])
    await render()
    expect(state.cards!.filteredParticipants.map(({ participant }) => participant.id)).toEqual(['current'])
    expect(state.toolbar!).toMatchObject({ activeCount: 1, endedCount: 1, noMeteringCount: 1 })
    act(() => state.toolbar!.onReadinessFilterChange('ended'))
    expect(state.cards!.filteredParticipants.map(({ participant }) => participant.id)).toEqual(['ended'])
})

it('shows and searches a single meter label only for repeated parties', async () => {
    const shared = { ...participants[0], party: 'shared' }
    const garage = { meter_id: 'CH-1', location_description: 'Garage 4' }
    const flat = { meter_id: 'CH-2', location_description: ' ' }
    seedParticipants([
        { ...shared, id: 'garage', metering_points: [garage] },
        { ...shared, id: 'flat', metering_points: [flat] },
        { ...shared, id: 'several', metering_points: [garage, flat] },
        { ...participants[0], id: 'other', party: 'unique', metering_points: [garage] },
    ])
    await render()
    expect(Object.fromEntries(state.cards!.participantCards.map(row => [row.participant.id, row.meterLabel])))
        .toStrictEqual({ garage: 'Garage 4', flat: 'CH-2', several: undefined, other: undefined })
    act(() => state.toolbar!.onSearchTermChange('garage name'))
    expect(state.cards!.filteredParticipants.map(row => row.participant.id)).toEqual(['garage'])
    act(() => state.toolbar!.onSearchTermChange('CH-2'))
    expect(state.cards!.filteredParticipants.map(row => row.participant.id)).toEqual(['flat'])
})

it('keeps the query when revealing a matching participant in another view', async () => {
    seedParticipants([
        { ...participants[0], id: 'current', first_name: 'Mélanie' },
        { ...participants[0], id: 'ended', first_name: 'Béatrice', city: 'Zürich', valid_to: '2020-03-31' },
        { ...participants[0], id: 'other', first_name: 'Anna', valid_to: '2020-03-31' },
        { ...participants[1], first_name: 'Jacques' },
    ])
    await render()
    const input = container.querySelector('input[type="search"]')
    expect(input).not.toBeNull()
    act(() => state.toolbar!.onSearchTermChange('  zurich   Beatrice  '))
    expect(state.cards!.filteredParticipants).toEqual([])
    expect(state.cards!.showMatches?.labelKey).toBe('pages.participants.noCurrent.showEnded')
    act(() => state.cards!.showMatches!.onClick())
    expect(document.activeElement).toBe(input)
    expect(state.toolbar!).toMatchObject({ readinessFilter: 'ended', searchTerm: '  zurich   Beatrice  ' })
    expect(state.cards!.filteredParticipants.map(({ participant }) => participant.id)).toEqual(['ended'])
    act(() => state.toolbar!.onSearchTermChange('melanie'))
    expect(state.cards!.showMatches?.labelKey).toBe('pages.participants.noResults.showActive')
    act(() => state.cards!.showMatches!.onClick())
    expect(state.cards!.filteredParticipants.map(({ participant }) => participant.id)).toEqual(['current'])
    act(() => state.toolbar!.onSearchTermChange('Jacques'))
    expect(state.cards!.showMatches).toBeUndefined()
})

it('prefers current matches when a narrower tab hides both current and ended matches', async () => {
    seedParticipants([
        { ...participants[0], has_metering_point_assignment: true },
        { ...participants[0], id: 'ended', valid_to: '2020-03-31' },
        { ...participants[0], id: 'other', first_name: 'Anna', has_metering_point_assignment: false },
    ])
    await render()
    act(() => state.toolbar!.onReadinessFilterChange('noMetering'))
    act(() => state.toolbar!.onSearchTermChange('Name'))
    expect(state.cards!.showMatches?.labelKey).toBe('pages.participants.noResults.showActive')
})

it('offers the Ended tab when every participation has ended', async () => {
    seedParticipants([
        { ...participants[0], id: 'ended', valid_to: '2026-03-31' },
    ])
    await render()
    expect(state.cards!.filteredParticipants).toEqual([])
    act(() => state.cards!.onShowEnded!())
    act(() => container.querySelector<HTMLInputElement>('input[type="search"]')!.blur())
    expect(state.cards!.filteredParticipants.map(({ participant }) => participant.id)).toEqual(['ended'])
    expect(state.cards!.onShowEnded).toBeUndefined()
    act(() => state.toolbar!.onSearchTermChange('absent'))
    act(() => state.cards!.onClearFilters())
    expect(document.activeElement).toBe(container.querySelector('input[type="search"]'))
    expect(state.toolbar!).toMatchObject({ readinessFilter: 'ended', searchTerm: '' })
    expect(state.cards!.filteredParticipants.map(({ participant }) => participant.id)).toEqual(['ended'])
})

it('opens a deep link to an ended participation on the Ended tab', async () => {
    seedParticipants([
        { ...participants[0], id: 'current' },
        { ...participants[0], id: 'ended', valid_to: '2026-03-31' },
    ])
    // A mounted router keeps its location, so start a fresh one on the link.
    act(() => root.unmount())
    root = createRoot(container)
    await render('/participants?focus=ended')
    await waitForCondition(() => state.cards?.focusParticipantId === 'ended', 'deep link consumed')
    expect(state.cards!.filteredParticipants.map(({ participant }) => participant.id)).toEqual(['ended'])
})

const onboarding = [
    { name: 'send', run: () => state.cards!.onSendOnboardingLink('pA'), confirmed: false },
    { name: 'copy', run: () => state.cards!.onCopyOnboardingLink('pA'), confirmed: false },
    { name: 'revoke', run: () => state.cards!.onRevokeOnboardingLink('pA', 'Name A'), confirmed: true },
]
const link = { onboarding_url: 'https://example.test/onboard/A', onboarding_expires_at: '2027-01-04T10:00:00.123456Z' }
/** Start an onboarding action; revoke must ask first, send and copy must not. */
async function start({ run, confirmed }: { run: () => void; confirmed: boolean }) {
    act(() => run())
    const accept = container.querySelector<HTMLButtonElement>('.confirm-dialog .button-danger')
    expect(accept !== null).toBe(confirmed)
    if (accept) await act(async () => accept.click())
}

it('refreshes the issued link after uncertain delivery without resending', async () => {
    state.onboardingWrite.mockRejectedValueOnce({
        isAxiosError: true,
        response: { status: 503, data: { code: 'onboarding_delivery_failed', detail: 'Delivery uncertain' } },
    })
    const invalidate = vi.spyOn(client, 'invalidateQueries')
    await start(onboarding[0])
    await waitForCondition(() => state.toast.mock.calls.length > 0, 'delivery error shown')
    expect(state.onboardingWrite).toHaveBeenCalledTimes(1)
    expect(invalidate).toHaveBeenCalledWith({ queryKey: queryKeys.zev.participants('A'), exact: true })
    expect(invalidate).toHaveBeenCalledWith({ queryKey: managerList('A'), exact: true })
})

it('asks before revoking an onboarding link, and revokes nothing when cancelled', async () => {
    state.onboardingWrite.mockResolvedValue(link)
    act(() => state.cards!.onRevokeOnboardingLink('pA', 'Name A'))
    const confirmation = container.querySelector('.confirm-dialog')!
    expect(confirmation.textContent).toContain('pages.participants.revokeOnboardingMessage')
    expect(confirmation.querySelector('h3')!.textContent).toBe('pages.participants.revokeOnboardingTitle')
    expect(confirmation.querySelector('.button-danger')!.textContent).toBe('pages.participants.revokeOnboardingConfirm')
    expect(state.onboardingWrite).not.toHaveBeenCalled()
    await act(async () => confirmation.querySelector<HTMLButtonElement>('.button-secondary')!.click())
    expect(container.querySelector('.confirm-dialog')).toBeNull()
    expect(state.onboardingWrite).not.toHaveBeenCalled()

    await start({ run: () => state.cards!.onRevokeOnboardingLink('pA', 'Name A'), confirmed: true })
    await waitForCondition(() => state.toast.mock.calls.length > 0, 'revoke toast')
    expect(state.onboardingWrite).toHaveBeenCalledTimes(1)
    expect(state.toast).toHaveBeenCalledWith('pages.participants.messages.onboardingLinkRevoked', 'success')
})

it.each(onboarding.slice(0, 2))('revocation clears only the matching $name notice on success, even if refresh fails', async action => {
    state.onboardingWrite.mockResolvedValue(link)
    await start(action)
    await waitForCondition(() => !!container.textContent?.includes(link.onboarding_url), 'link notice')
    await start({ run: () => state.cards!.onRevokeOnboardingLink('other', 'Other'), confirmed: true })
    expect(container.textContent).toContain(link.onboarding_url)
    state.onboardingWrite.mockRejectedValueOnce(new Error('Failed'))
    await start(onboarding[2])
    expect(container.textContent).toContain(link.onboarding_url)
    state.fetchParticipants.mockRejectedValueOnce(new Error('Offline'))
    await start(onboarding[2])
    await waitForCondition(() => !!container.querySelector('.warning-banner'), 'failed participant refresh')
    expect(container.textContent).not.toContain(link.onboarding_url)
})

it('keeps a newly issued link across a stale revoked row, then drops it when refreshed as revoked elsewhere', async () => {
    const revoked = { ...participants[0], onboarding_status: 'revoked' as const }
    act(() => { seedParticipants([revoked]) })
    const refresh = Promise.withResolvers<Participant[]>()
    state.fetchParticipants.mockReturnValueOnce(refresh.promise)
    state.onboardingWrite.mockResolvedValue(link)
    await start(onboarding[1])
    await waitForCondition(() => !!container.textContent?.includes(link.onboarding_url), 'new link notice')
    await act(async () => refresh.resolve([{ ...participants[0], onboarding_status: 'sent', onboarding_link_expires_at: '2027-01-04T11:00:00.123456+01:00' }]))
    await waitForCondition(() => state.cards!.participantCards[0].participant.onboarding_status === 'sent', 'updated status')
    expect(container.textContent).toContain(link.onboarding_url)
    state.fetchParticipants.mockResolvedValueOnce([revoked])
    await act(async () => { await client.invalidateQueries({ queryKey: managerList('A') }) })
    await waitForCondition(() => !container.textContent?.includes(link.onboarding_url), 'revoked notice removed')
})

it.each([null, '2027-01-04T10:00:00.123457Z'])('drops a replaced or missing link expiry (%s) only after a server read', async expiry => {
    state.onboardingWrite.mockResolvedValueOnce(link)
    state.fetchParticipants.mockRejectedValueOnce(new Error('Offline'))
    await start(onboarding[1])
    await waitForCondition(() => !!container.querySelector('.warning-banner'), 'failed participant refresh')
    const rows = [{ ...participants[0], onboarding_status: 'sent' as const, onboarding_link_expires_at: expiry }]
    act(() => { seedParticipants(rows) })
    await waitForCondition(() => state.cards!.participantCards[0].participant.onboarding_status === 'sent', 'manual cache update')
    expect(container.textContent).toContain(link.onboarding_url)
    state.fetchParticipants.mockResolvedValueOnce(rows)
    await act(async () => { await client.invalidateQueries({ queryKey: managerList('A') }) })
    await waitForCondition(() => !container.textContent?.includes(link.onboarding_url), 'stale notice removed')
})

it('names the organisation and clears the matching notice on unlink even when the list refresh fails', async () => {
    act(() => { seedParticipants([{ ...participants[0], kind: 'organisation', organisation_name: 'Solar AG' }]) })
    await waitForCondition(() => state.cards!.participantCards[0].participant.kind === 'organisation', 'organisation')
    state.onboardingWrite.mockResolvedValueOnce(link)
    await start(onboarding[1])
    await waitForCondition(() => !!container.textContent?.includes('Solar AG'), 'organisation notice')
    expect(container.textContent).toContain(link.onboarding_url)
    state.fetchParticipants.mockRejectedValueOnce(new Error('Offline'))
    await act(async () => {
        const refresh = client.invalidateQueries({ queryKey: managerList('A') })
        state.unlinked!('pA')
        await refresh
    })
    await waitForCondition(() => !!container.querySelector('.warning-banner'), 'failed participant refresh')
    expect(container.textContent).not.toContain(link.onboarding_url)
})

it('refreshes after a failed send and ignores a duplicate click while the request is in flight', async () => {
    const result = Promise.withResolvers<typeof link>()
    state.onboardingWrite.mockReturnValueOnce(result.promise)
    act(() => {
        state.cards!.onSendOnboardingLink('pA')
        state.cards!.onSendOnboardingLink('pA')
    })
    await waitForCondition(() => !!state.cards!.removalPending, 'removal disabled')
    expect(state.onboardingWrite).toHaveBeenCalledTimes(1)
    await act(async () => result.reject(new Error('Failed')))
    await waitForCondition(() => state.fetchParticipants.mock.calls.length > 0, 'refreshed after send error')
    expect(container.textContent).not.toContain(link.onboarding_url)
})

it('a delayed link response cannot restore a notice after revocation', async () => {
    let resolve!: (value: typeof link) => void
    state.onboardingWrite.mockReturnValueOnce(new Promise(done => { resolve = done })).mockResolvedValueOnce({})
    await start(onboarding[1])
    await start(onboarding[2])
    await waitForCondition(() => state.toast.mock.calls.length > 0, 'revoke completion')
    await act(async () => resolve(link))
    expect(container.textContent).not.toContain(link.onboarding_url)
})

it('ignores a copy result after the same account starts a new session', async () => {
    let resolve!: (value: typeof link) => void
    state.onboardingWrite.mockReturnValueOnce(new Promise(done => { resolve = done }))
    const invalidate = vi.spyOn(client, 'invalidateQueries')
    await start(onboarding[1])
    await waitForCondition(() => state.onboardingWrite.mock.calls.length > 0, 'copy request')
    state.session++
    await render()
    await act(async () => resolve(link))
    expect(container.textContent).not.toContain(link.onboarding_url)
    expect(invalidate).not.toHaveBeenCalled()
})

for (const change of ['community', 'permission', 'account'] as const) {
    for (const outcome of ['success', 'error'] as const) {
        it.each(onboarding)(`ignores an old $name onboarding ${outcome} after changing ${change}`, async (action) => {
            let resolve!: (value: typeof link) => void
            let reject!: (error: Error) => void
            state.onboardingWrite.mockReturnValue(new Promise((done, fail) => { resolve = done; reject = fail }))
            const invalidate = vi.spyOn(client, 'invalidateQueries')
            await start(action)
            await waitForCondition(() => state.onboardingWrite.mock.calls.length > 0, 'onboarding request sent')
            if (change === 'community') state.zevId = 'B'
            if (change === 'permission') state.relation = 'viewer'
            if (change === 'account') state.userId = 2
            await render()
            await act(async () => {
                if (outcome === 'success') resolve(link)
                else reject(new Error('Old failure'))
            })
            await waitForCondition(() => client.getMutationCache().getAll()[0].state.status === outcome, 'onboarding request completion')
            expect(container.textContent).not.toContain(link.onboarding_url)
            expect(state.toast).not.toHaveBeenCalled()
            if (outcome === 'success') {
                expect(invalidate).toHaveBeenCalledWith({ queryKey: queryKeys.zev.participants('A'), exact: true })
                expect(invalidate).toHaveBeenCalledWith({ queryKey: managerList('A'), exact: true })
            }
            expect(invalidate).not.toHaveBeenCalledWith(expect.objectContaining({ queryKey: queryKeys.zev.participants('B') }))
            expect(invalidate).not.toHaveBeenCalledWith(expect.objectContaining({ queryKey: managerList('B') }))
        })
    }
    it(`drops an open revoke confirmation after changing ${change}`, async () => {
        state.onboardingWrite.mockResolvedValue(link)
        act(() => state.cards!.onRevokeOnboardingLink('pA', 'Name A'))
        expect(container.querySelector('.confirm-dialog')).not.toBeNull()
        if (change === 'community') state.zevId = 'B'
        if (change === 'permission') state.relation = 'viewer'
        if (change === 'account') state.userId = 2
        await render()
        expect(container.querySelector('.confirm-dialog')).toBeNull()
        expect(state.onboardingWrite).not.toHaveBeenCalled()
    })
    it(`clears an existing onboarding URL after changing ${change}`, async () => {
        state.onboardingWrite.mockResolvedValue(link)
        act(() => state.cards!.onCopyOnboardingLink('pA'))
        await waitForCondition(() => !!container.textContent?.includes(link.onboarding_url), 'onboarding notice visible')
        if (change === 'community') state.zevId = 'B'
        if (change === 'permission') state.relation = 'viewer'
        if (change === 'account') state.userId = 2
        await render()
        expect(container.textContent).not.toContain(link.onboarding_url)
    })
    it(`rejects a retained participant submit after changing ${change}`, async () => {
        act(() => state.toolbar!.onOpenCreateModal())
        const previousSubmit = state.form!.onSubmit
        if (change === 'community') state.zevId = 'B'
        if (change === 'permission') state.relation = 'viewer'
        if (change === 'account') state.userId = 2
        await render()
        await act(async () => previousSubmit({ first_name: 'Old draft' } as ParticipantInput))
        expect(state.write).not.toHaveBeenCalled()
        expect(state.toast).not.toHaveBeenCalled()
    })
}

it('shows an onboarding result without refetching open history', async () => {
    const key = queryKeys.zev.participantHistory('A', 'pA')
    client.setQueryData(key, { assignments: [], contracts: [] })
    state.onboardingWrite.mockResolvedValue(link)
    act(() => state.cards!.onSendOnboardingLink('pA'))
    await waitForCondition(() => !!container.textContent?.includes(link.onboarding_url), 'onboarding notice visible')
    expect(state.toast).toHaveBeenCalledWith('pages.participants.messages.onboardingLinkSent', 'success')
    expect(client.getQueryState(key)?.isInvalidated).toBe(false)
})

it('rejects a participant write queued before its scope changes', async () => {
    act(() => state.toolbar!.onOpenCreateModal())
    act(() => {
        state.form!.onSubmit({ first_name: 'Queued A' } as ParticipantInput)
        state.zevId = 'B'
        root.render(participantRoute())
    })
    await act(async () => undefined)
    expect(state.write).not.toHaveBeenCalled()
    expect(state.toast).not.toHaveBeenCalled()
})

it.each(onboarding.filter(action => action.name !== 'revoke').flatMap(action => [
    { ...action, code: 'own_login_required', message: 'ownLoginRequired' },
    { ...action, code: 'login_setup_required', message: 'loginSetupRequired' },
]))('localizes $code for $name', async ({ code, message, ...action }) => {
    state.onboardingWrite.mockRejectedValue({ isAxiosError: true, response: { data: { code, error: 'Server fallback' } } })
    await start(action)
    await waitForCondition(() => state.toast.mock.calls.length > 0, 'refusal toast')
    expect(state.toast).toHaveBeenCalledWith(`pages.participants.messages.${message}`, 'error')
})

it.each(onboarding)('keeps ordinary $name error messages', async (action) => {
    state.onboardingWrite.mockRejectedValue({ isAxiosError: true, response: { data: { detail: 'Network failure' } } })
    await start(action)
    await waitForCondition(() => state.toast.mock.calls.length > 0, 'failure toast')
    expect(state.toast).toHaveBeenCalledWith('Network failure', 'error')
})

const ended = { ...participants[0], full_name: 'Name A', valid_to: '2026-01-02' }

it('requires the current full name for irreversible anonymisation and reports retained shared data', async () => {
    state.fetchParticipants.mockRejectedValueOnce(new Error('Offline'))
    state.anonymize.mockResolvedValueOnce({ shared_party_preserved: true })
    act(() => state.cards!.onConfirmAnonymize(ended))
    const dialog = container.querySelector('.confirm-dialog')!
    expect(dialog.textContent).toContain('pages.participants.anonymize.retained')
    const button = dialog.querySelector<HTMLButtonElement>('.button-danger')!
    const input = dialog.querySelector('input')!
    const type = (value: string) => act(() => {
        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(input, value)
        input.dispatchEvent(new Event('input', { bubbles: true }))
    })
    type('Name B')
    expect(button.disabled).toBe(true)
    expect(state.anonymize).not.toHaveBeenCalled()
    type('Name A')
    expect(button.disabled).toBe(false)
    await act(async () => button.click())
    await waitForCondition(() => state.toast.mock.calls.length > 0, 'anonymisation toast')
    await waitForCondition(() => !!container.querySelector('.warning-banner'), 'failed refresh after anonymisation')
    expect(state.cards!.participantCards).toEqual([])
    expect(state.anonymize).toHaveBeenCalledWith('pA', 'Name A')
    expect(state.remove).not.toHaveBeenCalled()
    expect(state.toast).toHaveBeenCalledWith('pages.participants.anonymize.shared', 'success')
})

it('drops the name confirmation when switching communities', async () => {
    act(() => state.cards!.onConfirmAnonymize(ended))
    expect(container.querySelector('.confirm-dialog input')).not.toBeNull()
    state.zevId = 'B'
    await render()
    expect(container.querySelector('.confirm-dialog')).toBeNull()
    expect(state.anonymize).not.toHaveBeenCalled()
})

it('localises a server refusal when an invoice appeared after the list was loaded', async () => {
    state.remove.mockRejectedValueOnce({ isAxiosError: true, response: { data: { code: 'accounting_history', detail: 'Retained' } } })
    await startDelete()
    await waitForCondition(() => state.toast.mock.calls.length > 0, 'retention toast')
    expect(state.toast).toHaveBeenCalledWith('pages.participants.blockers.accounting_history', 'error')
})

it('offers CSV from either entry point only to writers and drops a preview on scope changes', async () => {
    expect(state.cards!.onOpenImport).toBe(state.toolbar!.onOpenImport)
    act(() => state.cards!.onOpenImport!())
    expect(container.querySelector('input[type=file]')).toBeTruthy()
    state.zevId = 'B'
    await render()
    expect(container.querySelector('input[type=file]')).toBeNull()
    state.zevId = 'A'
    await render()
    expect(container.querySelector('input[type=file]')).toBeNull()
    act(() => state.toolbar!.onOpenImport!())
    state.relation = 'viewer'
    await render()
    expect(container.querySelector('input[type=file]')).toBeNull()
    await waitForCondition(() => !!state.cards?.readOnly && !!state.toolbar?.readOnly, 'viewer participant controls')
    expect(state.cards!.onOpenImport).toBeUndefined()
    expect(state.toolbar!.onOpenImport).toBeUndefined()
    expect(container.querySelector('input[type=file]')).toBeNull()
})
