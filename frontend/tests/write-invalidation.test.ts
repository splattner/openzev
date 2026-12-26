import { QueryClient, QueryObserver, type QueryKey } from '@tanstack/react-query'
import { expect, it, vi } from 'vitest'
import { refreshAfterInvoiceApproval, refreshInvoiceViews } from '../src/features/invoices/refreshInvoiceViews'
import { invalidateParticipantWrite } from '../src/lib/api/invalidateParticipantWrite'
import { queryKeys } from '../src/lib/api/queryKeys'

const { charges, inbox, invoices, live, metering, zev } = queryKeys
const january = ['2026-01-01', '2026-01-31'] as const
const february = ['2026-02-01', '2026-02-28'] as const

function cachedQueries(keys: QueryKey[]) {
    const client = new QueryClient({ defaultOptions: { queries: { gcTime: Infinity } } })
    for (const key of keys) client.setQueryData(key, 'cached response')
    return client
}

it('invalidates participant-dependent views for the submitting community and shared views', () => {
    const affected = [
        zev.participants('A'), zev.participants(), zev.parties('A'), zev.list(), zev.buildings('A'),
        zev.partyRoles('A'), zev.partyRoles('A', true), zev.access('A'), zev.access('A', true),
        invoices.periodOverview('A', ...january), invoices.periodOverview('A', ...february),
        invoices.readiness('A'), invoices.readinessList('A'), invoices.attention('A'),
        invoices.annualReport('A', 2026),
        invoices.list('A', { status: 'sent' }), invoices.list('A', { invoice_id: 'invoice-a' }), invoices.list(undefined, { status: 'sent' }),
        invoices.dashboard(), invoices.detail('invoice-a'), invoices.calculationPreview('invoice-a'),
        invoices.calculationPreview('invoice-without-detail'),
        metering.qualityStatus(...january, 'A'), metering.qualityStatus(...february, 'A', 'meter-a'),
        metering.qualityStatus(...january), metering.dashboardSummary({ zevId: 'A', participantId: 'pA' }),
        metering.hourlyProfile(...january, 'A', 'pA'), live.ownSeries('A', 'pA', ...january, 'day'),
        metering.analysis('A', { userId: 1, scope: 'participant', communityAccess: false, granularity: 'hour', participants: ['pA'], from: january[0], to: january[1] }),
        inbox.list('outbox', { zevId: 'A', year: 2026 }), charges.preview({ zev: 'A', participants: ['pA'] }),
    ]
    const unaffected = [
        zev.participants('B'), zev.parties('B'), zev.buildings('B'), zev.partyRoles('B', true), zev.access('B'),
        invoices.periodOverview('B', ...january), invoices.readiness('B'), invoices.readinessList('B'),
        invoices.attention('B'), invoices.annualReport('B', 2026), invoices.list('B', { status: 'sent' }),
        invoices.list('B', { invoice_id: 'invoice-b' }),
        invoices.detail('invoice-b'), invoices.calculationPreview('invoice-b'), invoices.mine(), invoices.credits(),
        metering.qualityStatus(...january, 'B'), metering.dashboardSummary({ zevId: 'B', participantId: 'pB' }),
        metering.hourlyProfile(...january, 'B', 'pB'), live.ownSeries('B', 'pB', ...january, 'day'),
        metering.analysis('B', { userId: 1, scope: 'zev', communityAccess: true, granularity: 'day', participants: [], from: january[0], to: january[1] }),
        inbox.list('outbox', { zevId: 'B', year: 2026 }), charges.preview({ zev: 'B', participants: ['pB'] }),
        metering.points('A'), metering.pointAssignments({ metering_point: 'meter' }), charges.list('A', ...january), inbox.list('mine'),
    ]
    const client = cachedQueries([...affected, ...unaffected])
    client.setQueryData(invoices.detail('invoice-a'), { zev: 'A' })
    client.setQueryData(invoices.detail('invoice-b'), { zev: 'B' })

    invalidateParticipantWrite(client, 'A')

    for (const key of affected) expect(client.getQueryState(key)?.isInvalidated, JSON.stringify(key)).toBe(true)
    for (const key of unaffected) expect(client.getQueryState(key)?.isInvalidated, JSON.stringify(key)).toBe(false)
})

it('also invalidates meter and assignment queries after deleting a participant', () => {
    const affected = [
        metering.points('A'), metering.points(), metering.pointAssignments({ zev_id: 'A' }), metering.pointAssignments({ metering_point: 'meter' }),
        charges.list('A', ...january), charges.list(), inbox.list('mine'),
    ]
    const unaffected = [metering.points('B'), charges.list('B', ...january)]
    const client = cachedQueries([...affected, ...unaffected])

    invalidateParticipantWrite(client, 'A', { deleted: true })

    for (const key of affected) expect(client.getQueryState(key)?.isInvalidated, JSON.stringify(key)).toBe(true)
    for (const key of unaffected) expect(client.getQueryState(key)?.isInvalidated, JSON.stringify(key)).toBe(false)
})

it('preserves the shared invoice refresh across communities without invalidating cached detail', () => {
    const affected = [invoices.mine(), invoices.credits(), ...['A', 'B'].flatMap(zevId => [
        invoices.list(zevId, { status: 'paid' }), invoices.periodOverview(zevId, ...january), invoices.readiness(zevId),
        invoices.readinessList(zevId), invoices.attention(zevId),
    ])]
    const detail = invoices.detail('invoice')
    const client = cachedQueries([...affected, detail])

    refreshInvoiceViews(client)

    for (const key of affected) expect(client.getQueryState(key)?.isInvalidated, JSON.stringify(key)).toBe(true)
    expect(client.getQueryState(detail)?.isInvalidated).toBe(false)
    expect(client.getQueryData(detail)).toBe('cached response')
})

it('refetches a period whose first read is already resolving when approval finishes', async () => {
    const client = cachedQueries([])
    const read = Promise.withResolvers<string>()
    const fetchPeriod = vi.fn().mockReturnValueOnce(read.promise).mockResolvedValue('approved')
    const observer = new QueryObserver(client, {
        queryKey: invoices.periodOverview('A', ...january), queryFn: fetchPeriod, staleTime: Infinity,
    })
    const unsubscribe = observer.subscribe(() => undefined)
    try {
        read.resolve('draft')
        // The request has resolved but the cache has yet to apply its result.
        await Promise.resolve()
        await refreshAfterInvoiceApproval(client, 'A', () => true)
        await vi.waitFor(() => expect(observer.getCurrentResult().data).toBe('approved'))
        expect(fetchPeriod).toHaveBeenCalledTimes(2)
    } finally {
        unsubscribe()
        client.clear()
    }
})

it('does not invalidate a new session while approval waits for cancelled reads', async () => {
    const key = invoices.periodOverview('A', ...january)
    const client = cachedQueries([key])
    let active = true
    const refresh = refreshAfterInvoiceApproval(client, 'A', () => active)
    active = false
    client.clear()
    client.setQueryData(key, 'new session')
    await refresh
    expect(client.getQueryState(key)?.isInvalidated).toBe(false)
})

it.each(['cached', 'first load'] as const)('refetches an active billing period on %s', async (initialState) => {
    const key = invoices.periodOverview('A', ...january)
    const client = cachedQueries(initialState === 'cached' ? [key] : [])
    const oldRead = Promise.withResolvers<string>()
    const fetchPeriod = vi.fn().mockResolvedValue('updated participant')
    if (initialState === 'first load') fetchPeriod.mockReturnValueOnce(oldRead.promise)
    const observer = new QueryObserver(client, { queryKey: key, queryFn: fetchPeriod, staleTime: Infinity })
    const unsubscribe = observer.subscribe(() => undefined)
    try {
        expect(fetchPeriod).toHaveBeenCalledTimes(initialState === 'cached' ? 0 : 1)
        invalidateParticipantWrite(client, 'A')
        oldRead.resolve('old participant')
        await vi.waitFor(() => expect(observer.getCurrentResult().data).toBe('updated participant'))
        expect(fetchPeriod).toHaveBeenCalledTimes(initialState === 'cached' ? 1 : 2)
    } finally {
        unsubscribe()
        client.clear()
    }
})
