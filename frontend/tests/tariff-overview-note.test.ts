import { QueryClient } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { saveOverviewNote } from '../src/features/tariffs/overviewNote'
import { api } from '../src/lib/api/client'

vi.mock('../src/lib/api/client', () => ({ API_BASE_URL: '/api/v1', api: { patch: vi.fn() } }))

describe('saveOverviewNote', () => {
    beforeEach(() => {
        vi.mocked(api.patch).mockReset().mockResolvedValue({ data: {} })
    })

    it('saves a changed note, also when it is cleared', async () => {
        await saveOverviewNote(new QueryClient(), 'zev-1', '  Merged  ', '')
        await saveOverviewNote(new QueryClient(), 'zev-1', '', 'Merged')

        expect(vi.mocked(api.patch).mock.calls).toEqual([
            ['/zev/zevs/zev-1/', { tariff_overview_note: 'Merged' }],
            ['/zev/zevs/zev-1/', { tariff_overview_note: '' }],
        ])
    })

    it('leaves an unchanged note alone', async () => {
        await saveOverviewNote(new QueryClient(), 'zev-1', 'Merged\n', 'Merged')

        expect(api.patch).not.toHaveBeenCalled()
    })
})
