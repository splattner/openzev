import { state, root, client, container, NavigationProbe, render, renderRoute, resetRoot } from './meteringPointHarness'
import { act, createElement } from 'react'
import { MemoryRouter } from 'react-router-dom'
import { onlineManager, QueryClientProvider } from '@tanstack/react-query'
import { describe, expect, it, vi } from 'vitest'
import { queryKeys } from '../src/lib/api/queryKeys'
import { useMeteringPointActions } from '../src/features/meteringPoints/useMeteringPointActions'
import { waitForCondition } from './helpers/waitForCondition'

async function openDraft(mode: 'create' | 'edit' | 'assignment' | 'delete') {
    act(() => {
        const button = mode === 'create'
            ? container.querySelector<HTMLButtonElement>('.metering-toolbar .toolbar-actions .button-primary')!
            : mode === 'assignment'
                ? container.querySelector<HTMLButtonElement>('.metering-point-holder .button-outline')!
                : container.querySelector<HTMLButtonElement>('.metering-point-actions [aria-haspopup="menu"]')!
        button.click()
    })
    if (mode === 'edit' || mode === 'delete') {
        await waitForCondition(() => !!document.querySelector('[role="menuitem"]'), 'meter actions')
        act(() => Array.from(document.querySelectorAll<HTMLButtonElement>('[role="menuitem"]'))
            .find(button => button.textContent?.includes(mode === 'edit' ? 'common.edit' : 'common.delete'))!.click())
    }
    expect(document.querySelector('[role="dialog"]')).not.toBeNull()
}

describe('metering draft context', () => {
    it('offers participant management when there is nobody available to assign', async () => {
        await openDraft('assignment')
        const dialog = document.querySelector('[role="dialog"]')!
        await waitForCondition(() => !!dialog.querySelector('a[href="/participants"]'), 'manage participants')
        expect(dialog.querySelector('select, button[type="submit"]')).toBeNull()
    })

    it('explains an offline participant lookup and resumes when reconnected', async () => {
        await waitForCondition(() => state.actions!.participantsQuery.isSuccess, 'initial participants')
        act(() => {
            onlineManager.setOnline(false)
            void client.resetQueries({ queryKey: queryKeys.zev.participants('42') })
        })
        await openDraft('assignment')
        const dialog = document.querySelector('[role="dialog"]')!
        await waitForCondition(() => !!dialog.textContent?.includes('common.offlineSave'), 'offline lookup')
        expect(dialog.querySelector('a[href="/participants"]')).toBeNull()
        act(() => onlineManager.setOnline(true))
        await waitForCondition(() => !!dialog.querySelector('a[href="/participants"]'), 'resumed lookup')
    })

    it('treats a successful participant retry as clean and a subsequent selection as a draft', async () => {
        await waitForCondition(() => state.actions!.participantsQuery.isSuccess, 'initial participants')
        state.participants.mockRejectedValueOnce(new Error('lookup failed'))
        await act(async () => { await state.actions!.participantsQuery.refetch() })
        await openDraft('assignment')
        const dialog = document.querySelector('[role="dialog"]')!
        await waitForCondition(() => !!dialog.querySelector('.notice--retry button'), 'participant retry')
        state.participants.mockResolvedValue([{ id: 'p42', zev: '42', first_name: 'Eva' }])
        const retry = dialog.querySelector<HTMLButtonElement>('.notice--retry button')!
        act(() => {
            retry.dispatchEvent(new Event('pointerdown', { bubbles: true }))
            retry.click()
        })
        await waitForCondition(() => !!dialog.querySelector('select'), 'participant options')
        act(() => dialog.querySelector<HTMLButtonElement>('.form-modal-close')!.click())
        expect(document.querySelector('[role="dialog"]')).toBeNull()

        await openDraft('assignment')
        const participant = document.querySelector<HTMLSelectElement>('[role="dialog"] select')!
        act(() => {
            participant.value = 'p42'
            participant.dispatchEvent(new Event('change', { bubbles: true }))
        })
        act(() => document.querySelector<HTMLButtonElement>('.form-modal-close')!.click())
        expect(document.body.textContent).toContain('common.unsavedChanges.title')
        expect(state.write).not.toHaveBeenCalled()
    })

    const assignmentKey = queryKeys.metering.pointAssignments({ zev_id: '42' })
    const existing = {
        id: 'a42', metering_point: 'mp42', participant: 'p42',
        valid_from: '2020-01-01', valid_to: null, allocation_mode: 'personal',
        updated_at: '2026-01-01T00:00:00Z',
    }

    async function openHandover() {
        act(() => {
            client.setQueryData(queryKeys.zev.participants('42'), [
                { id: 'p42', zev: '42', first_name: 'Eva' },
                { id: 'p43', zev: '43', first_name: 'Other community' },
                { id: 'archived', zev: '42', anonymized_at: '2025-01-01' },
            ])
            client.setQueryData(assignmentKey, [existing])
        })
        await waitForCondition(() => state.actions!.assignParticipants.length === 1
            && !!state.actions!.assignmentsByMeteringPoint.get('mp42'), 'assignment and scoped participants')
        act(() => {
            container.querySelector<HTMLButtonElement>('.metering-point-actions [aria-haspopup="menu"]')!.focus()
            state.actions!.openCreateAssignModal('mp42')
        })
        return document.querySelector<HTMLButtonElement>('[role="dialog"] .warning-banner button')!
    }

    function submitAssignment() {
        act(() => { document.querySelector('[role="dialog"] form')!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true })) })
    }

    it('opens the existing assignment and restores focus without submitting the draft', async () => {
        const edit = await openHandover()
        expect(edit.textContent).toBe('pages.meteringPoints.editAssignTitle')
        act(() => edit.click())
        expect(state.actions!.editingAssignId).toBe('a42')
        expect(document.querySelector<HTMLSelectElement>('[role="dialog"] select')?.value).toBe('p42')
        expect(document.querySelector('[role="dialog"] .warning-banner')).toBeNull()
        expect(document.activeElement?.closest('label')?.textContent).toContain('pages.meteringPoints.assignForm.validTo')
        act(() => document.querySelector<HTMLButtonElement>('.form-modal-close')!.click())
        expect(document.activeElement).toBe(container.querySelector('.metering-point-actions [aria-haspopup="menu"]'))
        expect(state.write).not.toHaveBeenCalled()
    })

    it('keeps a dirty handover if the original assignment changes during confirmation', async () => {
        const edit = await openHandover()
        act(() => state.actions!.setAssignForm(form => ({ ...form, participant: 'p42' })))
        act(() => edit.click())
        act(() => document.querySelector<HTMLButtonElement>('.confirm-dialog .button-secondary')!.click())
        expect(state.actions!.assignForm.participant).toBe('p42')
        act(() => edit.click())
        act(() => { client.setQueryData(assignmentKey, [{ ...existing, allocation_mode: 'community', updated_at: '2026-02-01T00:00:00Z' }]) })
        act(() => document.querySelector<HTMLButtonElement>('.confirm-dialog .button-danger')!.click())
        expect(state.actions!.editingAssignId).toBeUndefined()
        expect(state.actions!.assignForm.participant).toBe('p42')
        expect(document.body.textContent).toContain('pages.meteringPoints.assignForm.changed')
        expect(state.write).not.toHaveBeenCalled()
    })

    it('patches only the end date and suggests the next day before the list refresh finishes', async () => {
        const edit = await openHandover()
        act(() => edit.click())
        act(() => state.actions!.setAssignForm(form => ({ ...form, valid_to: '2026-03-31' })))
        state.write.mockResolvedValue({ ...existing, valid_to: '2026-03-31' })
        state.assignments.mockReturnValue(new Promise(() => {}))
        submitAssignment()
        await waitForCondition(() => !document.querySelector('[role="dialog"]'), 'assignment saved')
        expect(state.write).toHaveBeenCalledWith('a42', { valid_to: '2026-03-31' })
        act(() => state.actions!.openCreateAssignModal('mp42'))
        expect(state.actions!.assignForm.valid_from).toBe('2026-04-01')
        expect(document.querySelector('[role="dialog"] .warning-banner')).toBeNull()
    })

    it('keeps an offline edit and rechecks the version on retry', async () => {
        const edit = await openHandover()
        act(() => edit.click())
        act(() => state.actions!.setAssignForm(form => ({ ...form, valid_to: '2026-03-31' })))
        onlineManager.setOnline(false)
        submitAssignment()
        expect(document.querySelector('[role="dialog"]')?.textContent).toContain('common.offlineSave')
        act(() => {
            onlineManager.setOnline(true)
            client.setQueryData(assignmentKey, [])
        })
        submitAssignment()
        expect(document.body.textContent).toContain('pages.meteringPoints.assignForm.changed')
        expect(state.actions!.assignForm.valid_to).toBe('2026-03-31')
        expect(state.write).not.toHaveBeenCalled()
    })

    it('omits a handover for a backfill ending before the open assignment starts', async () => {
        await openHandover()
        act(() => state.actions!.setAssignForm(form => ({ ...form, valid_from: '2019-01-01', valid_to: '2019-12-31' })))
        expect(document.querySelector('[role="dialog"] .warning-banner')).toBeNull()
    })

    it('connects the counted attention tab to the scoped list and URL state', () => {
        const attention = Array.from(container.querySelectorAll<HTMLButtonElement>('.filter-tab')).find(button => button.textContent?.includes('common.needsAttention'))!
        expect(attention.textContent).toContain('1')
        act(() => attention.click())
        expect(state.actions!.view).toBe('attention')
        expect(state.actions!.meteringPoints.map(point => point.id)).toEqual(['mp42'])
        act(() => attention.click())
        expect(state.actions!.view).toBe('all')
    })

    for (const mode of ['create', 'edit'] as const) {
        for (const change of ['community', 'write access', 'account']) {
            it(`closes a ${mode} draft when ${change} changes`, async () => {
                await openDraft(mode)
                if (change === 'community') state.zevId = '43'
                else if (change === 'account') {
                    state.userId = 2
                    client.clear() // AuthProvider resets both query and mutation caches at session boundaries.
                } else state.relation = 'viewer'
                await render()
                expect(document.querySelector('[role="dialog"]')).toBeNull()
                expect(container.textContent).toContain(`MP-${state.zevId}`)
                if (change === 'write access') {
                    expect(container.querySelector('.metering-toolbar .toolbar-actions')).toBeNull()
                }
            })
        }
    }
})

const writes = [
    { name: 'meter create', run: (actions: ReturnType<typeof useMeteringPointActions>) => actions.saveMpMutation.mutateAsync({
        scope: actions.scope,
        payload: { zev: '42', meter_id: 'draft', meter_type: 'consumption', is_active: true, has_behind_meter_generation: false },
    }) },
    { name: 'meter edit', run: (actions: ReturnType<typeof useMeteringPointActions>) => actions.saveMpMutation.mutateAsync({
        scope: actions.scope,
        id: 'mp42', payload: { zev: '42', meter_id: 'edited', meter_type: 'consumption', is_active: true, has_behind_meter_generation: false },
    }) },
    { name: 'meter delete', run: (actions: ReturnType<typeof useMeteringPointActions>) => actions.deleteMpMutation.mutateAsync({ id: 'mp42', scope: actions.scope }) },
    { name: 'assignment save', run: (actions: ReturnType<typeof useMeteringPointActions>) => actions.saveAssignMutation.mutateAsync({
        scope: actions.scope,
        payload: { metering_point: 'mp42', participant: 'p42', valid_from: '2026-01-01', valid_to: null, allocation_mode: 'normal' },
    }) },
    { name: 'assignment delete', run: (actions: ReturnType<typeof useMeteringPointActions>) => actions.deleteAssignMutation.mutateAsync({ id: 'assignment42', scope: actions.scope }) },
    { name: 'reading delete', run: (actions: ReturnType<typeof useMeteringPointActions>) => actions.deleteMeteringDataMutation.mutateAsync({
        scope: actions.scope,
        meteringPointId: 'mp42', payload: { delete_all: true },
    }) },
]

describe('meter form response ownership', () => {
    it.each(['success', 'error'])('keeps a replacement draft after an older save %s', async outcome => {
        await openDraft('edit')
        let resolve!: (value: unknown) => void
        let reject!: (error: unknown) => void
        state.write.mockReturnValue(new Promise((yes, no) => { resolve = yes; reject = no }))
        let operation!: Promise<unknown>
        act(() => { operation = state.actions!.saveMpMutation.mutateAsync({
            scope: state.actions!.scope, id: 'mp42', payload: state.actions!.mpForm,
        }) })
        const settled = operation.catch(() => undefined)
        await waitForCondition(() => state.write.mock.calls.length === 1, 'original meter save')
        act(() => state.actions!.closeMpModal())
        await openDraft('create')
        await act(async () => {
            if (outcome === 'success') resolve({})
            else reject({ response: { status: 400, data: { secondary_meter_id: ['Old alias collision'] } } })
            await settled
        })
        expect(state.actions!.showMpModal).toBe(true)
        expect(state.actions!.mpFieldErrors).toEqual({})
        expect(state.toast).not.toHaveBeenCalled()
    })
})

describe('metering write ownership', () => {
    it.each(['create', 'edit', 'assignment', 'delete'] as const)('closes the %s dialog when the community is disabled', async mode => {
        await openDraft(mode)
        state.disabled = true
        await render()
        expect(document.querySelector('[role="dialog"]')).toBeNull()
        expect(container.querySelector('.toolbar-actions')).toBeNull()
        expect(container.querySelector('.metering-point-actions .button-primary')).toBeNull()
    })

    it.each(['create', 'edit', 'assignment', 'delete'] as const)('keeps the %s dialog mounted during a failed scope refresh', async mode => {
        await openDraft(mode)
        const dialog = document.querySelector('[role="dialog"]')
        state.scopeFailed = true
        await render()
        expect(document.querySelector('[role="dialog"]')).toBe(dialog)
        expect(container.querySelector('.warning-banner')).not.toBeNull()
    })

    it('closes reading deletion when the admin override is lost', async () => {
        state.role = 'admin'
        await render()
        act(() => container.querySelector<HTMLButtonElement>('.metering-point-actions [aria-haspopup="menu"]')!.click())
        await waitForCondition(() => !!document.querySelector('[role="menuitem"]'), 'admin meter actions')
        act(() => Array.from(document.querySelectorAll<HTMLButtonElement>('[role="menuitem"]'))
            .find(button => button.textContent?.includes('pages.meteringPoints.deleteData.button'))!.click())
        expect(document.querySelector('[role="dialog"]')).not.toBeNull()
        state.role = 'user'
        await render()
        expect(document.querySelector('[role="dialog"]')).toBeNull()
        expect(container.querySelector('.toolbar-actions')).not.toBeNull()
    })

    it('keeps the admin override for a disabled community', async () => {
        state.role = 'admin'
        state.disabled = true
        await render()
        await openDraft('create')
        expect(document.querySelector('[role="dialog"]')).not.toBeNull()
    })

    it.each(writes)('rejects a retained $name callback after losing write access', async ({ name, run }) => {
        if (name === 'reading delete') { state.role = 'admin'; await render() }
        const previous = state.actions!
        state.relation = 'viewer'
        state.role = 'user'
        await render()
        await act(async () => { await expect(run(previous)).rejects.toThrow() })
        expect(state.write).not.toHaveBeenCalled()
        expect(state.toast).not.toHaveBeenCalled()
    })

    for (const change of ['account', 'community'] as const) {
        for (const outcome of ['success', 'failure'] as const) {
            it.each(writes)(`ignores an obsolete $name ${outcome} after changing ${change}`, async ({ name, run }) => {
                state.role = 'admin'
                await render()
                let resolve!: (value: { deleted_count: number }) => void
                let reject!: (error: Error) => void
                const pending = new Promise<{ deleted_count: number }>((yes, no) => { resolve = yes; reject = no })
                state.write.mockReturnValue(pending)
                let operation!: Promise<unknown>
                act(() => { operation = run(state.actions!) })
                const settled = operation.catch(() => undefined)
                await waitForCondition(() => state.write.mock.calls.length === 1, 'original write')
                const submitted = state.write.mock.calls[0]
                if (change === 'account') {
                    state.userId = 2
                    client.clear() // AuthProvider resets both query and mutation caches at session boundaries.
                } else state.zevId = '43'
                await render()
                const invalidate = vi.spyOn(client, 'invalidateQueries')
                await openDraft('create')
                const replacement = document.querySelector('[role="dialog"]')
                await act(async () => {
                    if (outcome === 'success') resolve({ deleted_count: 1 })
                    else reject(new Error('Old write failed'))
                    await settled
                })
                expect(state.write.mock.calls).toEqual([submitted])
                expect(state.toast).not.toHaveBeenCalled()
                if (change === 'community' && outcome === 'success') {
                    // Building counts and the map's current participants follow
                    // metering points and assignments (#890). The grid check
                    // follows the original community’s meter inventory too.
                    const keys = name.includes('assignment')
                        ? [queryKeys.metering.pointAssignmentsRoot, queryKeys.metering.points('42'), queryKeys.zev.participants('42'), queryKeys.zev.buildings('42')]
                        : name === 'meter delete'
                            ? [['metering'], queryKeys.zev.buildings('42')]
                            : name === 'reading delete'
                                ? [['metering'], ['invoices']]
                                : [queryKeys.metering.points('42'), queryKeys.metering.gridBalance('42'), queryKeys.zev.buildings('42')]
                    expect(invalidate.mock.calls.map(([filters]) => filters?.queryKey)).toEqual(keys)
                } else {
                    expect(invalidate).not.toHaveBeenCalled()
                }
                expect(document.querySelector('[role="dialog"]')).toBe(replacement)
            })
        }
    }
})

it.each(writes)('refreshes the original caches after a successful $name while another page is open', async ({ run }) => {
    state.role = 'admin'
    await render()
    let resolve!: (value: { deleted_count: number }) => void
    state.write.mockReturnValue(new Promise(done => { resolve = done }))
    let operation!: Promise<unknown>
    act(() => { operation = run(state.actions!) })
    await waitForCondition(() => state.write.mock.calls.length === 1, 'original write')
    act(() => root.render(createElement(QueryClientProvider, { client }, createElement('p', null, 'Another page'))))
    const invalidate = vi.spyOn(client, 'invalidateQueries')
    await act(async () => { resolve({ deleted_count: 1 }); await operation })
    expect(invalidate).toHaveBeenCalled()
    expect(container.textContent).toBe('Another page')
    expect(state.toast).not.toHaveBeenCalled()
})


// Keep one observer mounted so React Query replaces pending mutation options.
// The keyed page tests above cover remounts, which otherwise hide this race.
function UnkeyedHarness() {
    useMeteringPointActions({ selectedZevId: state.zevId, isManagedScope: true, canWrite: true, canDeleteData: true })
    return null
}
async function renderUnkeyed() {
    await act(async () => root.render(createElement(MemoryRouter, null,
        createElement(NavigationProbe),
        createElement(QueryClientProvider, { client }, createElement(UnkeyedHarness)),
    )))
}

it.each(writes)('rejects offline queued $name after a community switch on the same observer', async ({ run }) => {
    await renderUnkeyed()
    onlineManager.setOnline(false)
    let operation!: Promise<unknown>
    act(() => { operation = run(state.actions!) })
    const settled = operation.catch(error => error)
    await waitForCondition(() => client.getMutationCache().getAll().some(mutation => mutation.state.isPaused), 'offline write')
    state.zevId = '43'
    await renderUnkeyed()
    await act(async () => { onlineManager.setOnline(true); await client.resumePausedMutations(); await settled })
    expect(await settled).toBeInstanceOf(Error)
    expect(state.write).not.toHaveBeenCalled()
    expect(state.toast).not.toHaveBeenCalled()
})

it.each(writes)('suppresses delayed $name failure after a community switch on the same observer', async ({ run }) => {
    await renderUnkeyed()
    let reject!: (error: Error) => void
    state.write.mockReturnValue(new Promise((_, no) => { reject = no }))
    let operation!: Promise<unknown>
    act(() => { operation = run(state.actions!) })
    const settled = operation.catch(() => undefined)
    await waitForCondition(() => state.write.mock.calls.length === 1, 'original write')
    state.zevId = '43'
    await renderUnkeyed()
    await act(async () => { reject(new Error('A failed')); await settled })
    expect(state.toast).not.toHaveBeenCalled()
})

async function healthyPoint() {
    await waitForCondition(() => !!state.actions!.assignmentsQuery.data && !!state.actions!.dataQualityQuery.data, 'dependent queries')
    act(() => {
        client.setQueryData(queryKeys.metering.points('42'), [{ id: 'mp42', zev: '42', meter_id: 'MP-42', meter_type: 'consumption', is_active: true, reading_count: 10 }])
        client.setQueriesData({ queryKey: ['metering', 'quality-status'] }, { metering_points: [{ id: 'mp42', severity: 'green' }] })
        client.setQueryData(queryKeys.metering.pointAssignments({ zev_id: '42' }), [{ id: 'a42', metering_point: 'mp42', participant: 'p42', valid_from: '2020-01-01', valid_to: null }])
    })
    await waitForCondition(() => state.actions!.needsAttentionCount === 0, 'healthy point')
}

describe('metering status availability', () => {
    it('retains an assignment after failed removal, reports the error and allows retry', async () => {
        await healthyPoint()
        const earlier = { id: 'a41', metering_point: 'mp42', participant: 'p41', valid_from: '2019-01-01', valid_to: '2019-12-31' }
        state.assignments.mockResolvedValue([earlier])
        act(() => {
            client.setQueryData(queryKeys.metering.pointAssignments({ zev_id: '42' }), [
                earlier,
                { id: 'a42', metering_point: 'mp42', participant: 'p42', valid_from: '2020-01-01', valid_to: '2021-01-01' },
            ])
        })
        await waitForCondition(() => !!container.querySelector('.metering-history-link'), 'assignment history')
        act(() => container.querySelector<HTMLButtonElement>('.metering-history-link')!.click())
        const remove = () => container.querySelector<HTMLButtonElement>('.metering-assignment-actions .button-danger')!
        act(() => remove().click())
        act(() => Array.from(document.querySelectorAll<HTMLButtonElement>('[role="dialog"] button')).find(button => button.textContent === 'common.cancel')!.click())
        expect(state.write).not.toHaveBeenCalled()
        state.write.mockRejectedValueOnce(new Error('removal failed')).mockResolvedValueOnce(undefined)
        act(() => remove().click())
        act(() => Array.from(document.querySelectorAll<HTMLButtonElement>('[role="dialog"] button')).find(button => button.textContent === 'pages.meteringPoints.removeAssignConfirm')!.click())
        await waitForCondition(() => state.actions!.deleteAssignMutation.isError, 'failed removal')
        expect(container.querySelectorAll('.metering-assignment-row')).toHaveLength(2)
        expect(state.toast).toHaveBeenCalledWith(expect.any(String), 'error')
        act(() => remove().click())
        act(() => Array.from(document.querySelectorAll<HTMLButtonElement>('[role="dialog"] button')).find(button => button.textContent === 'pages.meteringPoints.removeAssignConfirm')!.click())
        await waitForCondition(() => container.querySelectorAll('.metering-assignment-row').length === 0, 'successful removal')
        expect(container.querySelector('.metering-history-link, .detail-pane')).toBeNull()
        expect(container.querySelector('.metering-previous')?.textContent).toContain('p41')
        expect(document.activeElement).toBe(container.querySelector('.metering-previous'))
        expect(state.url).not.toContain('history=')
        expect(state.write.mock.calls).toEqual([['a42'], ['a42']])
    })
    it('opens a linked history in the attention view once the delayed quality response shows the meter', async () => {
        await healthyPoint()
        let resolve!: (value: unknown) => void
        state.quality.mockImplementation(() => new Promise(done => { resolve = done }))
        act(() => {
            // mp41 has no readings, so the view already lists it while mp42 is still unknown.
            client.setQueryData(queryKeys.metering.points('42'), [['mp41', 0], ['mp42', 10]].map(([id, readings]) => ({
                id, zev: '42', meter_id: id, meter_type: 'consumption', is_active: true, reading_count: readings,
            })))
            client.setQueryData(queryKeys.metering.pointAssignments({ zev_id: '42' }), ['2018', '2019'].map(year => (
                { id: year, metering_point: 'mp42', participant: 'p42', valid_from: `${year}-01-01`, valid_to: `${year}-12-31` }
            )).concat({ id: 'now', metering_point: 'mp42', participant: 'p42', valid_from: '2020-01-01', valid_to: null as never }))
            void client.resetQueries({ queryKey: ['metering', 'quality-status'] })
        })
        act(() => state.navigate!('/metering/points?view=attention&history=mp42'))
        await waitForCondition(() => container.querySelectorAll('.metering-point-row').length === 1, 'unconfirmed attention view')
        expect(container.querySelector('.detail-pane')).toBeNull()
        await act(async () => resolve({ metering_points: [{ id: 'mp42', severity: 'yellow' }] }))
        await waitForCondition(() => !!container.querySelector('.detail-pane'), 'linked history')
        expect(state.url).toContain('history=mp42')
    })
    it('checks incomplete quality only for the selected community', async () => {
        await healthyPoint()
        act(() => {
            client.setQueryData(queryKeys.metering.points('42'), ['42', '43'].map(zev => ({
                id: `mp${zev}`, zev, meter_id: `MP-${zev}`, meter_type: 'consumption', is_active: true, reading_count: 10,
            })))
        })
        await waitForCondition(() => state.actions!.meteringPointHealthById.get('mp43') === 'unknown', 'other community quality')
        expect(container.textContent).not.toContain('pages.meteringPoints.qualityIncomplete')
    })

    it('uses the selected community assignments and quality after switching communities', async () => {
        await healthyPoint()
        state.quality.mockImplementation(({ zevId }: { zevId: string }) => Promise.resolve({ metering_points: [{ id: `mp${zevId}`, severity: 'green' }] }))
        state.zevId = '43'
        await render()
        await waitForCondition(() => state.actions!.dataQualityQuery.data?.metering_points[0]?.id === 'mp43' && !state.actions!.meteringPointsQuery.isFetching, 'new community responses')
        act(() => client.setQueryData(queryKeys.metering.points('43'), [{ id: 'mp43', zev: '43', meter_id: 'MP-43', meter_type: 'consumption', is_active: true, reading_count: 10 }]))
        await waitForCondition(() => state.actions!.meteringPointHealthById.get('mp43') === 'green', 'new community quality')
        expect(state.actions!.needsAttentionCount).toBe(1)
        expect(state.actions!.meteringPointHolderLessById.get('mp43')).toBe(true)
        act(() => client.setQueryData(queryKeys.metering.pointAssignments({ zev_id: '43' }), [{ id: 'a43', metering_point: 'mp43', participant: 'p43', valid_from: '2020-01-01', valid_to: null }]))
        await waitForCondition(() => state.actions!.needsAttentionCount === 0, 'new community assignment')
        expect(state.actions!.scopedMeteringPoints.map(point => point.id)).toEqual(['mp43'])
    })
    it('does not count pending quality, then updates when a confirmed problem arrives', async () => {
        await healthyPoint()
        let resolve!: (value: unknown) => void
        state.quality.mockImplementation(() => new Promise(done => { resolve = done }))
        act(() => { void client.resetQueries({ queryKey: ['metering', 'quality-status'] }) })
        await waitForCondition(() => state.actions!.dataQualityQuery.isFetching && state.actions!.meteringPointHealthById.get('mp42') === 'unknown', 'pending quality')
        expect(state.actions!.needsAttentionCount).toBe(0)
        expect(container.textContent).toContain('pages.meteringPoints.qualityLoading')
        resolve({ metering_points: [{ id: 'mp42', severity: 'red' }] })
        await waitForCondition(() => state.actions!.needsAttentionCount === 1, 'confirmed data problem')
    })

    it('does not count failed quality and offers a retry', async () => {
        await healthyPoint()
        state.quality.mockRejectedValue(new Error('quality unavailable'))
        await act(async () => { await client.resetQueries({ queryKey: ['metering', 'quality-status'] }) })
        await waitForCondition(() => state.actions!.dataQualityQuery.isError, 'failed quality')
        expect(state.actions!.needsAttentionCount).toBe(0)
        expect(container.textContent).toContain('pages.meteringPoints.qualityLoadFailed')
        state.quality.mockResolvedValue({ metering_points: [{ id: 'mp42', severity: 'green' }] })
        const notice = container.querySelector('.notice--retry')!
        act(() => notice.querySelector<HTMLButtonElement>('button')!.click())
        await waitForCondition(() => state.actions!.meteringPointHealthById.get('mp42') === 'green', 'retried quality')
    })

    it('keeps a missing quality entry unknown and preserves an independently known assignment problem', async () => {
        await healthyPoint()
        act(() => { client.setQueriesData({ queryKey: ['metering', 'quality-status'] }, { metering_points: [] }) })
        await waitForCondition(() => state.actions!.meteringPointHealthById.get('mp42') === 'unknown', 'missing quality entry')
        expect(state.actions!.needsAttentionCount).toBe(0)
        expect(container.textContent).toContain('pages.meteringPoints.qualityIncomplete')
        act(() => { client.setQueryData(queryKeys.metering.pointAssignments({ zev_id: '42' }), []) })
        await waitForCondition(() => state.actions!.needsAttentionCount === 1, 'confirmed missing assignment')
    })

    for (const failure of [false, true]) {
        it(`does not infer an absent assignment from ${failure ? 'failed' : 'pending'} assignments`, async () => {
            await healthyPoint()
            if (failure) state.assignments.mockRejectedValue(new Error('assignments unavailable'))
            else state.assignments.mockImplementation(() => new Promise(() => {}))
            act(() => { void client.resetQueries({ queryKey: queryKeys.metering.pointAssignments({ zev_id: '42' }) }) })
            await waitForCondition(() => failure ? state.actions!.assignmentsQuery.isError : state.actions!.assignmentsQuery.isFetching, 'assignment request')
            await waitForCondition(() => !state.actions!.meteringPointHolderLessById.has('mp42'), 'unknown assignment status')
            expect(state.actions!.needsAttentionCount).toBe(0)
            expect(state.actions!.unassignedCount).toBe(0)
            expect(state.actions!.inventoryExport?.status).toBe(failure ? 'unavailable' : 'loading')
            expect(container.querySelector('.metering-point-holder .button-outline')).toBeNull()
            expect(container.textContent).toContain(failure ? 'pages.meteringPoints.assignmentsLoadFailed' : 'pages.meteringPoints.assignmentsLoading')
            act(() => state.actions!.setView('unassigned'))
            expect(state.actions!.meteringPoints).toEqual([])
        })
    }

    it('retains the last confirmed status if a refresh fails', async () => {
        await healthyPoint()
        state.quality.mockRejectedValue(new Error('refresh failed'))
        await act(async () => { await state.actions!.dataQualityQuery.refetch() })
        await waitForCondition(() => state.actions!.dataQualityQuery.isError, 'failed refresh')
        expect(state.actions!.meteringPointHealthById.get('mp42')).toBe('green')
        expect(state.actions!.needsAttentionCount).toBe(0)
        expect(container.textContent).toContain('pages.meteringPoints.qualityLoadFailed')
    })

    it('updates all filters on same-page navigation and back navigation', () => {
        act(() => state.navigate!('/metering/points?view=inactive&search=roof&type=production&building=b1&sort=location'))
        expect(state.actions!).toMatchObject({ view: 'inactive', searchTerm: 'roof', typeFilter: 'production', buildingFilter: 'b1', sort: 'location' })
        expect(state.actions!.meteringPoints).toEqual([])
        act(() => state.navigate!(-1))
        expect(state.actions!).toMatchObject({ view: 'all', searchTerm: '', typeFilter: 'all', buildingFilter: 'all', sort: undefined })
        expect(state.actions!.meteringPoints.map(point => point.id)).toEqual(['mp42'])
        act(() => state.actions!.setSort('meter_id'))
        expect(state.actions!.sort).toBe('meter_id')
    })

    it('preserves both counted filters across an empty refresh, history and community changes', async () => {
        await healthyPoint()
        const filteredUrl = '/metering/points?view=active&type=consumption&search=mp&sort=location&source=bookmark#list'
        act(() => state.navigate!(filteredUrl))
        expect(state.actions!).toMatchObject({ view: 'active', typeFilter: 'consumption' })

        act(() => client.setQueryData(queryKeys.metering.points('42'), [{
            id: 'mp42', zev: '42', meter_id: 'MP-42', meter_type: 'production', is_active: false, reading_count: 10,
        }]))
        await waitForCondition(() => state.actions!.meteringPoints.length === 0, 'empty filtered list')
        expect(state.url).toBe(filteredUrl)
        act(() => state.navigate!(-1))
        expect(state.actions!.meteringPoints.map(point => point.id)).toEqual(['mp42'])
        act(() => state.navigate!(1))
        expect(state.url).toBe(filteredUrl)
        expect(state.actions!.meteringPoints).toEqual([])

        state.zevId = '43'
        await renderRoute()
        await waitForCondition(() => state.actions!.scopedMeteringPoints[0]?.id === 'mp43', 'new community')
        expect(state.url).toBe(filteredUrl)

        act(() => state.actions!.setView('all'))
        expect(state.url).toBe('/metering/points?type=consumption&search=mp&sort=location&source=bookmark#list')
        expect(state.actions!.typeFilter).toBe('consumption')
    })

    it('keeps the same status for positive and zero results and ignores combining marks alone', () => {
        const status = container.querySelector('[role="status"][aria-atomic="true"]')!
        expect(status.textContent).toBe('')
        for (const [query, shown] of [['MP', 1], ['missing', 0], ['42', 1]] as const) {
            act(() => state.actions!.setSearchTerm(query))
            expect(container.querySelector('[role="status"][aria-atomic="true"]')).toBe(status)
            expect(state.translate).toHaveBeenCalledWith('pages.meteringPoints.filteredCount', { shown, total: 1 })
            expect(container.querySelectorAll('.list-filter-summary button')).toHaveLength(shown)
        }
        act(() => state.actions!.setSearchTerm('\u0301'))
        expect(state.actions!.hasFilters).toBe(false)
        expect(status.textContent).toBe('')
    })

    it('reveals a scoped search match while keeping the query, sort, bookmark and keyboard focus', () => {
        act(() => state.navigate!('/metering/points?view=inactive&search=MP-42&type=production&building=b1&sort=location&source=bookmark#list'))
        const search = container.querySelector<HTMLInputElement>('input[type="search"]')!
        const show = container.querySelector<HTMLButtonElement>('.empty-state .button-primary')!
        expect(show.textContent).toBe('pages.meteringPoints.noResults.showMatches')
        act(() => show.click())
        expect(state.url).toBe('/metering/points?search=MP-42&sort=location&source=bookmark#list')
        expect(state.actions!.meteringPoints.map(point => point.id)).toEqual(['mp42'])
        expect(document.activeElement).toBe(search)
        const reset = container.querySelector<HTMLButtonElement>('.list-filter-summary button')!
        act(() => reset.click())
        expect(state.url).toBe('/metering/points?sort=location&source=bookmark#list')
        expect(document.activeElement).toBe(search)
        act(() => state.actions!.setSearchTerm('MP-43'))
        expect(container.querySelector('.empty-state .button-primary')).toBeNull()
    })

    it('offers Clear filters on a direct link in an empty community', async () => {
        resetRoot()
        state.zevId = 'empty'
        container.id = 'main-content'
        container.tabIndex = -1
        const emptyUrl = '/metering/points?view=inactive&type=production&source=bookmark#list'
        await renderRoute([emptyUrl])
        await waitForCondition(() => container.textContent?.includes('pages.meteringPoints.filters.clear') === true, 'clear filters')
        expect(state.url).toBe(emptyUrl)
        const clear = [...container.querySelectorAll('button')].find(button => button.textContent === 'pages.meteringPoints.filters.clear')!
        act(() => clear.click())
        expect(state.url).toBe('/metering/points?source=bookmark#list')
        expect(document.activeElement).toBe(container)
    })
})

it('refreshes invoice/readiness caches and reports both deleted streams', async () => {
    state.role = 'admin'
    await render()
    const keys = [queryKeys.invoices.detail('inv-1'), queryKeys.invoices.list('42'), queryKeys.invoices.mine(),
        queryKeys.invoices.periodOverview('42', '2026-01-01', '2026-01-31'), queryKeys.invoices.readiness('42'), queryKeys.invoices.attention('42')]
    for (const key of keys) client.setQueryData(key, { needs_data_review: false })
    state.write.mockResolvedValue({ deleted_count: 0, deleted_readings: 0, deleted_quarantined_readings: 4 })
    await act(async () => { await writes.find(write => write.name === 'reading delete')!.run(state.actions!) })
    for (const key of keys) expect(client.getQueryState(key)?.isInvalidated).toBe(true)
    expect(state.toast).toHaveBeenCalledWith('pages.meteringPoints.deleteData.success', 'success')
    expect(state.translate).toHaveBeenCalledWith('pages.meteringPoints.deleteData.success', { count: 0, held: 4 })
})
