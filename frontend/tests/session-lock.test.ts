import { afterEach, expect, it, vi } from 'vitest'
import { withSessionLock, writerTimeout } from '../src/lib/api/sessionLock'

afterEach(() => {
    vi.unstubAllGlobals()
    vi.useRealTimers()
})

it.each(['acquire', 'release', 'slow transport'])('bounds IndexedDB acquisition and cleanup during %s', async phase => {
    vi.useFakeTimers()
    const abort = vi.fn()
    const close = vi.fn()
    const send = vi.fn().mockResolvedValue('complete')
    if (phase === 'slow transport') send.mockImplementation(() => new Promise(resolve => {
        setTimeout(() => resolve('complete'), writerTimeout)
    }))
    const database = {
        close,
        transaction: vi.fn(() => {
            const read = { onsuccess: () => undefined }
            const tx = {
                abort,
                objectStore: () => ({ get: () => read, put: vi.fn() }),
                oncomplete: () => undefined,
            }
            if (phase !== 'acquire' && database.transaction.mock.calls.length === 1) {
                queueMicrotask(() => {
                    read.onsuccess()
                    tx.oncomplete()
                })
            }
            return tx
        }),
    }
    vi.stubGlobal('indexedDB', { open: () => {
        const request = { result: database, onsuccess: () => undefined }
        queueMicrotask(() => request.onsuccess())
        return request
    } })
    const pending = withSessionLock(send)
    const result = phase === 'acquire' ? expect(pending).rejects.toBeDefined() : expect(pending).resolves.toBe('complete')
    await vi.advanceTimersByTimeAsync(writerTimeout + 2500)
    await result
    expect(abort).toHaveBeenCalledOnce()
    expect(close).toHaveBeenCalledOnce()
    expect(send).toHaveBeenCalledTimes(phase === 'acquire' ? 0 : 1)
})
