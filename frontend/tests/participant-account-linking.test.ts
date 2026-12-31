import { act, createElement, useLayoutEffect } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ConfirmDialog, useConfirmDialog } from '../src/components/ConfirmDialog'
import { useParticipantAccountLinking } from '../src/features/participants/useParticipantAccountLinking'
import { queryKeys } from '../src/lib/api/queryKeys'
import type { Participant } from '../src/types/api'

const mocks = vi.hoisted(() => ({ toast: vi.fn(), unlink: vi.fn(), link: vi.fn(), onUnlinked: vi.fn() }))
vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast: mocks.toast }) }))
vi.mock('../src/lib/api/zev', async importOriginal => ({
    ...await importOriginal<typeof import('../src/lib/api/zev')>(),
    unlinkParticipantAccount: mocks.unlink,
    linkParticipantAccount: mocks.link,
}))

let container: HTMLDivElement, root: ReturnType<typeof createRoot>, client: QueryClient
let session = 0
let current: ReturnType<typeof useConfirmDialog>
let linking: ReturnType<typeof useParticipantAccountLinking>
const participant = { id: 'p42', zev: 'A' } as Participant

function Harness({ isAdmin = true, participants = [participant] }: { isAdmin?: boolean; participants?: Participant[] }) {
    const dialog = useConfirmDialog()
    const version = session
    const accounts = useParticipantAccountLinking({
        isAdmin, participants, isCurrent: () => isAdmin && version === session, sessionActive: () => version === session,
        confirm: dialog.confirm, onUnlinked: mocks.onUnlinked,
    })
    useLayoutEffect(() => { current = dialog; linking = accounts }, [dialog, accounts])
    return dialog.dialog && createElement(ConfirmDialog, {
        ...dialog.dialog, isLoading: dialog.isLoading,
        onConfirm: dialog.handleConfirm, onCancel: dialog.handleCancel,
    })
}

beforeEach(() => {
    vi.clearAllMocks()
    container = document.createElement('div')
    document.body.append(container)
    root = createRoot(container)
    client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } })
    client.setQueryData(queryKeys.auth.users(), [])
    act(() => root.render(createElement(QueryClientProvider, { client }, createElement(Harness))))
})

afterEach(() => { act(() => root.unmount()); client.clear(); container.remove() })

it.each([{ isAdmin: false }, { participants: [] }])('clears the link target when unavailable %o', props => {
    act(() => linking.openLink(participant, 'Participant A'))
    expect(linking.linkModal).not.toBeNull()
    act(() => root.render(createElement(QueryClientProvider, { client }, createElement(Harness, props))))
    expect(linking.linkModal).toBeNull()
    act(() => root.render(createElement(QueryClientProvider, { client }, createElement(Harness))))
    expect(linking.linkModal).toBeNull()
})

it.each(['link', 'unlink'])('marks only the affected community for refresh after account %s', async action => {
    const list = (zev: string) => queryKeys.managementList(queryKeys.zev.participants(zev), { accountId: 1, canWrite: true, role: 'admin' })
    client.setQueryData(list('A'), { rows: [participant] })
    client.setQueryData(list('B'), { rows: [] })
    if (action === 'link') {
        mocks.link.mockResolvedValueOnce({ ...participant, user: 5 })
        act(() => linking.openLink(participant, 'Participant A'))
        await act(async () => linking.linkModal!.props.onSubmit(5))
    } else {
        mocks.unlink.mockResolvedValueOnce(participant)
        act(() => linking.confirmUnlink(participant, 'Participant A', 'account@example.test'))
        await act(async () => { await current.handleConfirm() })
        expect(mocks.onUnlinked).toHaveBeenCalledExactlyOnceWith(participant.id)
    }
    expect(client.getQueryData(list('A'))).toEqual({ rows: [participant], needsRefresh: true })
    expect(client.getQueryData(list('B'))).toEqual({ rows: [] })
})

it('ignores a delayed unlink result after a new session starts', async () => {
    const result = Promise.withResolvers<Participant>()
    const invalidate = vi.spyOn(client, 'invalidateQueries')
    mocks.unlink.mockReturnValueOnce(result.promise)
    act(() => linking.confirmUnlink(participant, 'Participant A', 'account@example.test'))
    let submitted!: Promise<void>
    await act(async () => { submitted = current.handleConfirm() })
    session++
    await act(async () => { result.resolve(participant); await submitted })
    expect(invalidate).not.toHaveBeenCalled()
    expect(mocks.onUnlinked).not.toHaveBeenCalled()
    expect(mocks.toast).not.toHaveBeenCalled()
})

describe('participant account unlink feedback', () => {
    for (const dismiss of [false, true]) {
        it(`reports an unlink failure once, dismissed=${dismiss}`, async () => {
            let reject!: (reason: unknown) => void
            mocks.unlink.mockReturnValue(new Promise((_, no) => { reject = no }))
            act(() => linking.confirmUnlink(participant, 'Participant A', 'account@example.test'))
            let submitted!: Promise<void>
            await act(async () => { submitted = current.handleConfirm() })
            expect(mocks.unlink).toHaveBeenCalledExactlyOnceWith('p42')
            expect(current.isLoading).toBe(true)
            if (dismiss) act(() => current.handleCancel())
            await act(async () => {
                reject({ isAxiosError: true, response: { data: { detail: 'Unlink failed' } } })
                await submitted
            })
            expect(mocks.toast).toHaveBeenCalledExactlyOnceWith('Unlink failed', 'error')
            expect(mocks.onUnlinked).not.toHaveBeenCalled()
            expect(current.dialog).toBeNull()
            expect(current.isLoading).toBe(false)
        })
    }
})
