import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import { SdatInboxPanel } from '../src/features/imports/SdatInboxPanel'
import type { ImportLog } from '../src/types/api'

const receipt = {
    id: 'receipt', state: 'needs_mapping', actions: ['map', 'cancel'],
    proposals: [{ id: 'proposal', source: 'local-source', direction: 'production' }],
}
let items: unknown[] = []
vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))
vi.mock('../src/lib/appSettings', () => ({ useAppSettings: () => ({ settings: {} }) }))
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast: vi.fn() }) }))
vi.mock('@tanstack/react-query', () => ({
    useQueryClient: () => ({}),
    useQuery: ({ queryKey }: {queryKey: string[]}) => ({
        data: queryKey[1] === 'sdat-inbox' ? { routes: [], items } : [
            { id: 'a', zev: 'local', meter_type: 'bidirectional', meter_id: 'correct-point' },
            { id: 'b', zev: 'other', meter_type: 'production', meter_id: 'foreign-point' },
            { id: 'c', zev: 'local', meter_type: 'consumption', meter_id: 'wrong-direction' },
        ],
    }),
}))

function render(canWrite: boolean, importLogs: ImportLog[] = []) {
    return renderToStaticMarkup(createElement(SdatInboxPanel, {
        accountId: 1, zevId: 'local', canWrite, importLogs, onOpenProtocol: vi.fn(),
    }))
}

describe('SDAT inbox', () => {
    it('keeps the ordinary import page unchanged without routes or receipts', () => {
        items = []
        expect(render(true)).toBe('')
    })
    it('only offers matching local points to a writer', () => {
        items = [receipt]
        const writer = render(true)
        expect(writer).toContain('correct-point')
        expect(writer).not.toMatch(/foreign-point|wrong-direction/)
        expect(writer).toContain('inbox.reviewMapping')
        const viewer = render(false)
        expect(viewer).toContain('inbox.needs_mapping')
        expect(viewer).not.toMatch(/local-source|correct-point|inbox.reviewMapping|inbox.cancel/)
    })
    it('distinguishes processing failures from handoff and hides diagnostics', () => {
        items = [{ id: 'delivery', state: 'stored', actions: [], consumer_error: 'internal-reason' }]
        const markup = render(false)
        expect(markup).toContain('inbox.consumerFailed')
        expect(markup).not.toMatch(/internal-reason|inbox.stored/)
        expect(markup).toContain('inbox.reasons.askOperator')
    })
    it('explains rejections people can act on and work that waits for approval', () => {
        items = [
            { id: 'upload', state: 'rejected', actions: [], error: 'wrong_period', consumer_error: '' },
            { id: 'delivery', state: 'stored', actions: ['resume'], error: '', consumer_error: 'not_authorised' },
        ]
        const markup = render(true)
        expect(markup).toContain('inbox.reasons.wrongPeriod')
        expect(markup).toMatch(/inbox\.waiting.*inbox\.reasons\.waitsForApproval/)
        expect(markup).not.toContain('inbox.consumerFailed')
    })
    it.each([
        ['uploader_access', 'uploaderAccess', 'cancel'],
        ['mapping_changed', 'mappingChanged', 'resume'],
    ])('does not blame a missing approval for %s', (consumer_error, reason, action) => {
        items = [{ id: 'upload', state: 'stored', actions: [action], error: '', consumer_error }]
        const markup = render(true)
        expect(markup).toContain('inbox.onHold')
        expect(markup).toContain(`inbox.reasons.${reason}`)
        expect(markup).toContain(action === 'cancel' ? 'inbox.cancel' : 'inbox.retryProcessing')
        expect(markup).not.toMatch(/inbox\.waiting|waitsForApproval|consumerFailed/)
    })
    it('shows a completed rejection and offers only the matching import protocol', () => {
        const done = { id: 'delivery', state: 'stored', actions: [], consumed_at: '2026-12-23T12:00:00Z', result_id: 'log' }
        const log: ImportLog = {
            id: 'log', zev: 'local', filename: 'delivery.xml', source: 'sdatch', result_status: 'rejected',
            rows_imported: 0, rows_overwritten: 0, rows_skipped: 0, created_at: done.consumed_at,
            deletable: true, deletion_protection_code: null,
        }
        items = [{ ...done, consumer_error: 'readings_rejected' }]
        const viewer = render(false, [log])
        expect(viewer).toContain('protocol.outcome.rejected')
        expect(viewer).toContain('actions.openProtocol')
        expect(viewer).not.toMatch(/consumerFailed|readings_rejected|inbox.resume/)
        const missing = render(true, [{ ...log, id: 'another' }])
        expect(missing).toContain('protocol.outcome.rejected')
        expect(missing).not.toContain('actions.openProtocol')
        items = [{ ...done, consumer_error: '' }]
        expect(render(true)).toContain('inbox.processed')
    })
})
