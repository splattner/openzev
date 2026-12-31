import MockAdapter from 'axios-mock-adapter'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../src/lib/api/client'
import { observeSession } from '../src/lib/sessionActivity'

describe('local session deadline', () => {
    const ended = vi.fn()
    let apiMock: MockAdapter
    let dispose: () => void

    beforeEach(() => {
        vi.useFakeTimers()
        apiMock = new MockAdapter(api)
        ended.mockClear()
        window.addEventListener('openzev:session-ended', ended)
    })

    afterEach(() => {
        dispose()
        window.removeEventListener('openzev:session-ended', ended)
        apiMock.restore()
        vi.useRealTimers()
    })

    it('hides the page at the last confirmed deadline even with an outstanding check', async () => {
        let resolve!: (response: [number, { remaining_seconds: number }]) => void
        apiMock.onGet().reply(() => new Promise<[number, { remaining_seconds: number }]>(done => { resolve = done }))
        dispose = observeSession(30)
        await vi.advanceTimersByTimeAsync(20_000)
        expect(apiMock.history.get[0].timeout).toBe(5000)
        expect(ended).not.toHaveBeenCalled()
        await vi.advanceTimersByTimeAsync(10_000)
        expect(ended).toHaveBeenCalledOnce()
        resolve([200, { remaining_seconds: 1800 }])
        await vi.advanceTimersByTimeAsync(1800_000)
        expect(ended).toHaveBeenCalledOnce()
        expect(apiMock.history.get).toHaveLength(1)
    })

    it('warns two minutes before expiry and dismisses the warning after a confirmed extension', async () => {
        const warning = vi.fn()
        apiMock.onGet().replyOnce(200, { remaining_seconds: 1800 })
        dispose = observeSession(180, warning)
        await vi.advanceTimersByTimeAsync(59_999)
        expect(warning).toHaveBeenLastCalledWith(false)
        await vi.advanceTimersByTimeAsync(1)
        expect(warning).toHaveBeenLastCalledWith(true)
        await vi.advanceTimersByTimeAsync(110_000)
        expect(warning).toHaveBeenLastCalledWith(false)
    })

    it('warns and expires setup locally without calling the restricted activity endpoint', async () => {
        const warning = vi.fn()
        dispose = observeSession(180, warning, () => false)
        await vi.advanceTimersByTimeAsync(60_000)
        expect(warning).toHaveBeenLastCalledWith(true)
        document.dispatchEvent(new Event('visibilitychange'))
        await vi.advanceTimersByTimeAsync(120_000)
        expect(apiMock.history.get).toHaveLength(0)
        expect(ended).toHaveBeenCalledOnce()
    })

    it('does not add network transit time to an unchanged deadline', async () => {
        apiMock.onGet().replyOnce(() => new Promise<[number, { remaining_seconds: number }]>(resolve => {
            setTimeout(() => resolve([200, { remaining_seconds: 10 }]), 3000)
        }))
        dispose = observeSession(30)
        await vi.advanceTimersByTimeAsync(30_000)
        expect(ended).toHaveBeenCalledOnce()
    })

    it('accepts a confirmed extension from another tab without signalling activity', async () => {
        apiMock.onGet().replyOnce(200, { remaining_seconds: 90 })
        dispose = observeSession(30)
        window.dispatchEvent(new Event('keydown'))
        await vi.advanceTimersByTimeAsync(30_000)
        expect(apiMock.history.post).toHaveLength(0)
        expect(ended).not.toHaveBeenCalled()
        await vi.advanceTimersByTimeAsync(80_000)
        expect(ended).toHaveBeenCalledOnce()
    })
})
