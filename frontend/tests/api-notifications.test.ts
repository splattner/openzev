import MockAdapter from 'axios-mock-adapter'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { api } from '../src/lib/api/client'
import { fetchNotifications } from '../src/lib/api/notifications'

describe('fetchNotifications', () => {
    let mock: MockAdapter
    beforeEach(() => {
        mock = new MockAdapter(api)
    })
    afterEach(() => mock.restore())

    it.each([true, false, undefined])('sends the requested unread filter (%s)', async unread => {
        mock.onGet('/notifications/').reply(200, { count: 0, results: [], next: null, previous: null })
        await fetchNotifications({ zev: 'z1', page: 2, unread })

        const url = new URL(api.getUri(mock.history.get[0]), 'https://example.org')
        expect(url.searchParams.get('unread')).toBe(unread === undefined ? null : String(unread))
        expect(url.searchParams.get('zev')).toBe('z1')
        expect(url.searchParams.get('page')).toBe('2')
    })
})
