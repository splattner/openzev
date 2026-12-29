import { QueryClient, QueryObserver } from '@tanstack/react-query'
import { expect, it, vi } from 'vitest'
import { invalidateTariffQueries } from '../src/features/tariffs/invalidate'
import { queryKeys } from '../src/lib/api/queryKeys'

it.each(['pending', 'resolving'])('refreshes a %s comparison without delaying save or restoring the old price', async state => {
    const client = new QueryClient()
    const first = Promise.withResolvers<number>()
    const refresh = Promise.withResolvers<number>()
    const queryKey = [...queryKeys.tariffs.advisory('A'), 'operator', 'revision', '2027-02-01']
    const other = queryKeys.tariffs.advisory('B')
    client.setQueryData(other, 10)
    const read = vi.fn().mockReturnValueOnce(first.promise).mockReturnValueOnce(refresh.promise)
    const observer = new QueryObserver(client, { queryKey, queryFn: read })
    const unsubscribe = observer.subscribe(() => undefined)
    try {
        if (state === 'resolving') {
            first.resolve(20)
            await Promise.resolve()
        }
        const saved = vi.fn()
        void invalidateTariffQueries(client, 'A').then(saved)
        await vi.waitFor(() => expect(saved).toHaveBeenCalledOnce())
        await vi.waitFor(() => expect(read).toHaveBeenCalledTimes(2))
        expect(client.getQueryState(other)?.isInvalidated).toBe(false)
        refresh.resolve(35)
        await vi.waitFor(() => expect(client.getQueryData(queryKey)).toBe(35))
        if (state === 'pending') first.resolve(20)
        await first.promise
        expect(client.getQueryData(queryKey)).toBe(35)
    } finally {
        unsubscribe()
        client.clear()
    }
})
