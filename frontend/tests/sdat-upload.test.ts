// @vitest-environment node
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createHash } from 'node:crypto'
import MockAdapter from 'axios-mock-adapter'
import { api } from '../src/lib/api/client'
import { fileDigest, uploadSdat, UploadMismatch, UploadSizeError } from '../src/features/imports/sdatUpload'
import type { SdatIntake } from '../src/types/api'

const path = '/metering/sdat-intakes/'
const target = { zev_id: 'a', route_id: 'r', period_start: '2026-01-01', period_end: '2026-01-31' }
const hash = (text: string) => createHash('sha256').update(text).digest('hex')
const file = new File(['abcdef'], 'private.xml')
const mock = new MockAdapter(api)
const session: SdatIntake = {
    consumer_error: '', consumed_at: null, result_id: null, processing: false,
    id: 'x', actions: ['chunks'], offset: 2, chunk_limit: 3, length: file.size, upload_sha256: hash('abcdef'),
    state: 'receiving', error: '', proposals: [], received_at: null,
}

afterEach(() => mock.reset())

describe('SDAT byte custody', () => {
    it('hashes in bounded reads and never uploads a filename', async () => {
        const large = new File([new Uint8Array(4 * 1024 * 1024), 'z'], 'private.xml')
        const slice = vi.spyOn(large, 'slice')
        expect(await fileDigest(large, new AbortController().signal)).toBe(
            createHash('sha256').update(new Uint8Array(4 * 1024 * 1024)).update('z').digest('hex'),
        )
        expect(slice).toHaveBeenCalledTimes(2)
        mock.onPost(path).reply(201, { ...session, offset: 0, chunk_limit: file.size })
        mock.onPut(path + 'x/chunks/').reply(200, { ...session, offset: 6, actions: ['complete'] })
        mock.onPost(path + 'x/complete/').reply(202, { state: 'queued' })
        await uploadSdat(file, target, new AbortController().signal, vi.fn())
        expect(JSON.parse(mock.history.post[0].data)).toEqual({ ...target, length: 6, sha256: hash('abcdef') })
    })

    it('resumes at the accepted offset and confirms only after the last chunk', async () => {
        mock.onPut(path + 'x/chunks/').replyOnce(200, { ...session, offset: 5 })
        mock.onPut(path + 'x/chunks/').replyOnce(200, { ...session, offset: 6, actions: ['complete'] })
        mock.onPost(path + 'x/complete/').reply(202, { state: 'queued' })
        const outcome = await uploadSdat(file, session, new AbortController().signal, vi.fn())
        expect(outcome.state).toBe('queued')
        expect(mock.history.put.map(request => request.headers?.['Content-Range'])).toEqual(['bytes 2-4/6', 'bytes 5-5/6'])
        expect(mock.history.put.map(request => request.headers?.['X-Chunk-SHA256'])).toEqual([hash('cde'), hash('f')])
        expect(mock.history.post).toHaveLength(1)
    })

    it('refuses changed bytes, empty files and aborted reads before any write', async () => {
        const controller = new AbortController()
        await expect(uploadSdat(new File(['abcdeg'], 'private.xml'), session, controller.signal, vi.fn())).rejects.toThrow(UploadMismatch)
        await expect(uploadSdat(new File([], 'empty.xml'), target, controller.signal, vi.fn())).rejects.toThrow(UploadSizeError)
        controller.abort()
        await expect(uploadSdat(file, target, controller.signal, vi.fn())).rejects.toMatchObject({ name: 'AbortError' })
        expect(mock.history).toHaveLength(0)
    })

    it('stops on a stale offset without completing', async () => {
        mock.onPut(path + 'x/chunks/').reply(200, session)
        await expect(uploadSdat(file, session, new AbortController().signal, vi.fn())).rejects.toThrow()
        expect(mock.history.put).toHaveLength(1)
        expect(mock.history.post).toHaveLength(0)
    })
})
