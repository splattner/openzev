import { state, client, container, render, renderRoute } from './meteringPointHarness'
import { act, createElement } from 'react'
import { onlineManager } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { queryKeys } from '../src/lib/api/queryKeys'
import { todayBusinessIso } from '../src/lib/dates'
import type { Building } from '../src/types/api'
import type { ActionMenuItem } from '../src/components/ActionMenu'
import { waitForCondition } from './helpers/waitForCondition'

// The menu opens a popup; here its items are laid out where they can be found. The real menu has its own test.
vi.mock('../src/components/ActionMenu', () => ({
    ActionMenu: ({ items, actionKey }: { items: ActionMenuItem[]; actionKey?: string }) =>
        createElement('div', { 'data-action-key': actionKey, tabIndex: -1 },
            ...items.map(item => createElement('button', {
                key: item.key, type: 'button', disabled: item.disabled, title: item.hint, onClick: item.onClick,
            }, item.label))),
}))

function building(id: string, name: string, count: number): Building {
    return {
        id, name, zev: '42', address_line1: '', address_line2: '', postal_code: '', city: '', egid: null,
        notes: '', latitude: null, longitude: null, metering_point_count: count, building_footprint: null,
        current_participants: [], created_at: '', updated_at: '',
    }
}

it('lists landowners only during their inclusive Swiss civil dates for this building', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    try {
        vi.setSystemTime(new Date('2026-07-01T22:15:00Z')) // 2 July in Zurich
        const role = { building: 'b1', role: 'landowner', valid_from: '2026-07-01', valid_to: null }
        act(() => { client.setQueryData(queryKeys.zev.partyRoles('42'), [
            { ...role, party_display_name: 'Starting', valid_from: '2026-07-02' },
            { ...role, party_display_name: 'Ending', valid_to: '2026-07-02' },
            { ...role, party_display_name: 'Past', valid_to: '2026-07-01' },
            { ...role, party_display_name: 'Future', valid_from: '2026-07-03' },
            { ...role, party_display_name: 'Neighbour', building: 'b2' },
            { ...role, party_display_name: 'Issuer', role: 'issuer' },
        ]) })
        await renderRoute()
        expect(state.actions!.landownersOf(building('b1', 'Home', 1))).toEqual(['Starting', 'Ending'])
    } finally {
        vi.useRealTimers()
    }
})

describe('metering point inventory actions', () => {
    const base = {
        zev: '42', meter_type: 'consumption', is_active: true, reading_count: 0,
        location_description: 'Hall', building: 'b1', has_behind_meter_generation: false,
    }
    const points = [
        { ...base, id: 'one', meter_id: 'A-1' },
        { ...base, id: 'two', meter_id: 'A-2', building: 'b2' },
        { ...base, id: 'three', meter_id: 'A-3', secondary_meter_id: 'FRONT' },
        { ...base, id: 'four', meter_id: 'B-4', is_active: false, meter_type: 'production' },
        { ...base, id: 'other', meter_id: 'A-5', zev: '43' },
    ]
    beforeEach(async () => {
        state.points.mockResolvedValue(points)
        await act(async () => { await state.actions!.meteringPointsQuery.refetch() })
        await waitForCondition(() => container.querySelectorAll('.metering-point-row').length === 4 && state.actions!.inventoryExport?.status === 'ready', 'scoped inventory')
    })
    const all = () => container.querySelector<HTMLInputElement>('.metering-toolbar input[type="checkbox"]')!
    const rows = () => Array.from(container.querySelectorAll<HTMLInputElement>('.metering-point-row input[type="checkbox"]'))
    const button = (action: string) => Array.from(container.querySelectorAll<HTMLButtonElement>('.metering-toolbar button'))
        .find(item => item.textContent?.startsWith('pages.meteringPoints.bulk.' + action))
    const menu = () => container.querySelector('[data-action-key="metering-inventory"]')
    const submit = () => container.querySelector<HTMLButtonElement>('[role="dialog"] .button-primary')!
    const dialog = () => container.querySelector('[role="dialog"]')
    function selectAll() {
        if (!all()) act(() => button('start')!.click())
        act(() => all().click())
    }
    const deactivate = () => act(() => button('deactivate')!.click())

    it('enters selection explicitly and clears the selection on Escape or Cancel', () => {
        expect(rows()).toHaveLength(0)
        expect(all()).toBeNull()
        act(() => button('start')!.click())
        expect(document.activeElement).toBe(all())
        expect(button('start')!.disabled).toBe(true)
        expect(container.querySelector('.metering-point-title .metering-point-type')).not.toBeNull()
        act(() => container.querySelector<HTMLElement>('.metering-point-title')!.click())
        expect(rows()[0].checked).toBe(true)
        expect(container.querySelectorAll('.metering-point-row.is-selected')).toHaveLength(1)
        act(() => document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })))
        expect(rows()).toHaveLength(0)
        expect(document.activeElement).toBe(menu())
        selectAll()
        act(() => container.querySelector<HTMLButtonElement>('.metering-toolbar button:has([data-icon="xmark"])')!.click())
        expect(state.actions!.bulk!.selected.size).toBe(0)
        expect(all()).toBeNull()
        expect(document.activeElement).toBe(menu())
    })

    it('names each checkbox and drops hidden selections on filter and history changes', async () => {
        act(() => button('start')!.click())
        expect(button('deactivate')).toBeUndefined()
        expect(all().labels?.[0].textContent).toContain('bulk.selectAll')
        expect(rows()[0].getAttribute('aria-label')).toContain('A-1')
        // The hit area around the tick must select the meter without opening its row.
        act(() => rows()[0].labels![0].click())
        expect(rows()[0].checked).toBe(true)
        expect(container.querySelectorAll('.metering-point-row.is-selected')).toHaveLength(1)
        expect(all().indeterminate).toBe(true)
        expect(button('activate')).toBeUndefined()
        selectAll()
        expect(all().checked).toBe(true)
        expect(all().indeterminate).toBe(false)
        expect(rows().every(row => row.checked)).toBe(true)
        expect(container.querySelector('.metering-toolbar [role="status"]')?.textContent).toContain('bulk.selected')
        expect(state.translate).toHaveBeenCalledWith('pages.meteringPoints.bulk.selected', { count: 4 })

        act(() => state.navigate!('/metering/points?view=active&type=consumption&search=hall&building=b1&sort=-meter_id'))
        expect(state.actions!.meteringPoints.map(point => point.id)).toEqual(['three', 'one'])
        expect(all().checked).toBe(true)
        selectAll()
        expect(rows().every(row => !row.checked)).toBe(true)
        selectAll()
        act(() => state.navigate!(-1))
        expect(rows().map(row => row.checked)).toEqual([true, false, true, false])
        expect(all().indeterminate).toBe(true)
        act(() => state.actions!.setSearchTerm('no matches'))
        expect(all().checked).toBe(false)
        expect(all().disabled).toBe(true)
        expect(button('export')!.disabled).toBe(true)
        act(() => state.actions!.clearFilters())
        expect(rows().some(row => row.checked)).toBe(false)
    })

    it('confirms the changed count, skips active points and submits only once on a double click', async () => {
        const invalidate = vi.spyOn(client, 'invalidateQueries')
        selectAll()
        act(() => button('activate')!.click())
        expect(state.translate).toHaveBeenCalledWith('pages.meteringPoints.bulk.confirmActivate', { count: 1 })
        act(() => container.querySelector<HTMLButtonElement>('[role="dialog"] .button-secondary')!.click())
        expect(state.write).not.toHaveBeenCalled()
        expect(all().checked).toBe(true)
        act(() => button('activate')!.click())
        const confirm = submit()
        act(() => { confirm.click(); confirm.click() })
        await waitForCondition(() => !dialog(), 'activation')
        expect(state.write.mock.calls).toEqual([['four', '42', true]])
        expect(invalidate.mock.calls).toEqual([[{ queryKey: queryKeys.metering.points('42') }]])
        expect(state.translate).toHaveBeenCalledWith('pages.meteringPoints.bulk.updated', { count: 1 })
        expect(state.toast).toHaveBeenCalledWith('pages.meteringPoints.bulk.updated', 'success')
        expect(rows().some(row => row.checked)).toBe(false)
    })

    it('continues past a failure, refreshes once and retains just the failed meter for retry', async () => {
        const invalidate = vi.spyOn(client, 'invalidateQueries')
        state.write.mockResolvedValueOnce({})
            .mockRejectedValueOnce({ isAxiosError: true, response: { data: { detail: 'Denied' } } })
            .mockResolvedValueOnce({})
        selectAll()
        deactivate()
        expect(state.translate).toHaveBeenCalledWith('pages.meteringPoints.bulk.confirmDeactivate', { count: 3 })
        act(() => submit().click())
        await waitForCondition(() => !dialog(), 'partial result')
        expect(state.write.mock.calls).toEqual(['one', 'two', 'three'].map(id => [id, '42', false]))
        expect(invalidate.mock.calls).toEqual([[{ queryKey: queryKeys.metering.points('42') }]])
        expect(container.querySelector('[role="alert"]')?.textContent).toContain('bulk.failed')
        expect(state.translate).toHaveBeenCalledWith('pages.meteringPoints.bulk.failed', { updated: 2, total: 3, meters: 'A-2 (Denied)' })
        expect(rows().map(row => row.checked)).toEqual([false, true, false, false])
        expect(state.toast).not.toHaveBeenCalled()
        deactivate()
        act(() => submit().click())
        await waitForCondition(() => !dialog(), 'retry')
        expect(state.write).toHaveBeenCalledTimes(4)
        expect(state.write).toHaveBeenLastCalledWith('two', '42', false)
        expect(container.querySelector('[role="alert"]')).toBeNull()
    })

    it('reports a complete failure without retrying or writing outside a filtered selection', async () => {
        state.write.mockRejectedValue(new Error('offline'))
        act(() => state.navigate!('/metering/points?view=attention&search=front'))
        selectAll()
        deactivate()
        act(() => submit().click())
        await waitForCondition(() => !dialog(), 'failed batch')
        expect(state.write.mock.calls).toEqual([['three', '42', false]])
        expect(state.translate).toHaveBeenCalledWith('pages.meteringPoints.bulk.failed', { updated: 0, total: 1, meters: 'A-3 (common.error)' })
        expect(all().checked).toBe(true)
    })

    it('rejects a confirmation whose targets are no longer visible', async () => {
        selectAll()
        deactivate()
        act(() => state.navigate!('/metering/points?building=b1'))
        act(() => submit().click())
        await waitForCondition(() => !dialog(), 'stale confirmation')
        expect(state.write).not.toHaveBeenCalled()
        expect(state.toast).toHaveBeenCalledWith('pages.meteringPoints.bulk.changed', 'error')
    })

    it('exports all matching rows in building and sort order, regardless of selection, with today’s inclusive holder', async () => {
        const today = todayBusinessIso()
        const previous = { id: 'a1', metering_point: 'one', participant: 'p1', allocation_mode: 'personal', valid_from: '2000-01-01', valid_to: '2001-01-01' }
        act(() => {
            client.setQueryData(queryKeys.zev.buildings('42'), [
                building('b1', 'South', 3), building('b2', 'North', 1),
            ])
            client.setQueryData(queryKeys.zev.participants('42'), [
                { id: 'p1', zev: '42', first_name: 'Ann', last_name: 'Previous' },
                { id: 'p2', zev: '42', first_name: 'René', last_name: 'Zürich' },
            ])
            client.setQueryData(queryKeys.metering.pointAssignments({ zev_id: '42' }), [
                previous,
                { ...previous, id: 'a2', participant: 'p2', allocation_mode: 'community', valid_from: today, valid_to: today },
                { ...previous, id: 'a3', metering_point: 'two', valid_from: '2999-01-01', valid_to: null },
                { ...previous, id: 'a4', metering_point: 'three' },
                { ...previous, id: 'a5', metering_point: 'other', participant: 'p3', valid_to: null },
            ])
        })
        await waitForCondition(() => !!state.actions!.groups && !!container.textContent?.includes('René'), 'grouped list with names')
        act(() => state.navigate!('/metering/points?view=active&type=consumption&search=hall&sort=-meter_id'))
        act(() => button('start')!.click())
        act(() => rows()[1].click())
        act(() => button('export')!.click())
        const [blob, filename] = state.download.mock.calls[0]
        expect([...new Uint8Array(await blob.arrayBuffer(), 0, 3)]).toEqual([0xef, 0xbb, 0xbf])
        expect(blob.type).toBe('text/csv;charset=utf-8')
        expect(filename).toBe(`metering-points-${today}.csv`)
        expect((await blob.text()).split('\r\n').slice(1)).toEqual([
            'A-2,consumption,true,Hall,,,,',
            'A-3,consumption,true,Hall,,,,',
            `A-1,consumption,true,Hall,René Zürich,${today},${today},community`,
            '',
        ])
        act(() => state.navigate!('/metering/points?search=previous&building=b1&view=unassigned'))
        act(() => button('export')!.click())
        expect((await state.download.mock.calls[1][0].text()).split('\r\n').slice(1)).toEqual(['A-3,consumption,true,Hall,,,,', ''])
        expect(state.write).not.toHaveBeenCalled()
    })

    it('uses the organisation name in the row, search and CSV, even with blank personal names', async () => {
        act(() => {
            client.setQueryData(queryKeys.zev.participants('42'), [
                { id: 'org', zev: '42', kind: 'organisation', organisation_name: 'Müller AG', first_name: '', last_name: '' },
            ])
            client.setQueryData(queryKeys.metering.pointAssignments({ zev_id: '42' }), [
                { id: 'a', metering_point: 'one', participant: 'org', valid_from: '2000-01-01', valid_to: null, allocation_mode: 'personal' },
            ])
        })
        await waitForCondition(() => !!container.textContent?.includes('Müller AG'), 'organisation holder')
        act(() => state.actions!.setSearchTerm('Müller'))
        expect(container.querySelectorAll('.metering-point-row')).toHaveLength(1)
        act(() => button('export')!.click())
        expect(await state.download.mock.calls[0][0].text()).toContain('A-1,consumption,true,Hall,Müller AG,2000-01-01,,personal')
    })

    it('blocks cached holder names after a failed refresh until retry succeeds', async () => {
        const holder = { id: 'p', zev: '42', first_name: 'René', last_name: 'Zürich' }
        state.assignments.mockResolvedValue([{ id: 'a', metering_point: 'one', participant: 'p', valid_from: '2000-01-01', valid_to: null }])
        state.participants.mockResolvedValue([holder])
        await act(async () => { await Promise.all([state.actions!.participantsQuery.refetch(), state.actions!.assignmentsQuery.refetch()]) })
        await waitForCondition(() => !!container.textContent?.includes('René Zürich'), 'current holder')
        state.participants.mockRejectedValueOnce(new Error('refresh failed'))
        await act(async () => { await state.actions!.participantsQuery.refetch() })
        await waitForCondition(() => button('export')!.disabled, 'cached name unavailable for export')
        expect(container.textContent).toContain('bulk.exportUnavailable')
        act(() => container.querySelector<HTMLButtonElement>('.metering-toolbar .notice--retry button')!.click())
        await waitForCondition(() => !button('export')!.disabled, 'holder recovery')
    })

    it('keeps export visible while settings load', async () => {
        state.settingsLoading = true
        await render()
        expect(button('export')!.disabled).toBe(true)
        expect(button('export')!.title).toBe('common.loading')
        state.settingsLoading = false
        await render()
        expect(button('export')!.disabled).toBe(false)
    })

    it('disables export after an assignment refresh fails and reuses the assignment retry', async () => {
        state.assignments.mockRejectedValueOnce(new Error('refresh failed'))
        await act(async () => { await state.actions!.assignmentsQuery.refetch() })
        await waitForCondition(() => state.actions!.assignmentsQuery.isError, 'failed refresh')
        expect(state.actions!.assignmentsQuery.data).toEqual([])
        expect(button('export')!.disabled).toBe(true)
        expect(container.textContent).not.toContain('bulk.exportUnavailable')
        act(() => container.querySelector<HTMLButtonElement>('.notice--retry button')!.click())
        await waitForCondition(() => !button('export')!.disabled, 'assignment recovery')
    })

    it('withholds export for unresolved holder names or unavailable date settings', async () => {
        act(() => {
            client.setQueryData(queryKeys.zev.participants('42'), [])
            client.setQueryData(queryKeys.metering.pointAssignments({ zev_id: '42' }), [
                { id: 'a', metering_point: 'one', participant: 'p', valid_from: '2000-01-01', valid_to: null },
            ])
        })
        await waitForCondition(() => state.actions!.inventoryExport?.status === 'unavailable', 'unresolved holder')
        expect(button('export')!.disabled).toBe(true)
        act(() => state.actions!.setSearchTerm('A-2'))
        expect(button('export')!.disabled).toBe(false)
        state.settingsError = true
        await render()
        expect(button('export')!.disabled).toBe(true)
        expect(container.textContent).toContain('bulk.exportUnavailable')
    })

    it.each(['viewer', 'participant', 'disabled manager'])('hides both actions from a %s and revokes retained callbacks', async role => {
        selectAll()
        deactivate()
        const stale = state.actions!
        if (role === 'disabled manager') state.disabled = true
        else state.relation = role
        await render()
        expect(dialog()).toBeNull()
        expect(all()).toBeNull()
        expect(rows()).toEqual([])
        expect(button('export')).toBeUndefined()
        expect(button('start')).toBeUndefined()
        expect(state.actions!.inventoryExport).toBeUndefined()
        expect(state.actions!.bulk).toBeUndefined()
        const retained = stale.inventoryExport
        if (retained?.status !== 'ready') throw new Error('Expected a ready export')
        await act(async () => { retained.download(); await stale.dialog!.onConfirm() })
        expect(state.write).not.toHaveBeenCalled()
        expect(state.download).not.toHaveBeenCalled()
    })

    it('keeps both actions available to an admin in a disabled community', async () => {
        state.role = 'admin'
        state.disabled = true
        await render()
        await waitForCondition(() => !!button('export'), 'admin export')
        selectAll()
        expect(button('deactivate')).toBeDefined()
    })

    it.each(['account', 'community'])('stops unsent writes and suppresses old results on a change of %s', async change => {
        let finish!: () => void
        state.write.mockReturnValue(new Promise<void>(resolve => { finish = resolve }))
        const invalidate = vi.spyOn(client, 'invalidateQueries')
        selectAll()
        deactivate()
        act(() => submit().click())
        await waitForCondition(() => state.write.mock.calls.length === 1 && all().disabled, 'pending batch')
        expect(rows().every(row => row.disabled)).toBe(true)
        act(() => state.actions!.bulk!.toggleAll())
        expect(all().checked).toBe(true)
        expect(button('export')!.disabled).toBe(true)
        const original = client.getMutationCache().getAll().find(m => m.state.status === 'pending')!
        if (change === 'account') {
            state.userId = 2
            client.clear()
        } else state.zevId = '43'
        await render()
        expect(dialog()).toBeNull()
        expect(rows().some(row => row.checked)).toBe(false)
        act(() => finish())
        await waitForCondition(() => original.state.status === 'success', 'original batch')
        expect(state.write).toHaveBeenCalledTimes(1)
        expect(invalidate.mock.calls).toEqual(change === 'community' ? [[{ queryKey: queryKeys.metering.points('42') }]] : [])
        expect(state.toast).not.toHaveBeenCalled()
        expect(container.querySelector('.metering-bulk-failure')).toBeNull()
    })

    it('does not restart a batch on reconnect after the first write', async () => {
        let finish!: () => void
        state.write.mockResolvedValueOnce({}).mockReturnValueOnce(new Promise<void>(resolve => { finish = resolve }))
        selectAll()
        deactivate()
        act(() => submit().click())
        await waitForCondition(() => state.write.mock.calls.length === 2, 'second request')
        onlineManager.setOnline(false)
        await act(async () => { onlineManager.setOnline(true); await client.resumePausedMutations() })
        act(() => finish())
        await waitForCondition(() => !dialog(), 'batch after reconnect')
        expect(state.write.mock.calls.map(([id]) => id)).toEqual(['one', 'two', 'three'])
    })

    it('does not send a paused batch after switching to another writable community', async () => {
        selectAll()
        deactivate()
        onlineManager.setOnline(false)
        act(() => submit().click())
        await waitForCondition(() => client.getMutationCache().getAll().some(m => m.state.isPaused), 'paused batch')
        state.zevId = '43'
        await renderRoute()
        await act(async () => { onlineManager.setOnline(true); await client.resumePausedMutations() })
        await waitForCondition(() => container.querySelectorAll('.metering-point-row').length === 1, 'new community inventory')
        expect(state.write).not.toHaveBeenCalled()
        expect(state.toast).not.toHaveBeenCalled()
        expect(rows().some(row => row.checked)).toBe(false)
    })
})
