import { onlineManager, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, createElement, useEffect } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, expect, it, vi } from 'vitest'
import { useInvoiceActions } from '../src/features/invoices/useInvoiceActions'
import { approveAllInvoices, downloadAllPdfs, generateAllPdfs, generateInvoicesForZev, sendAllInvoices } from '../src/lib/api/invoices'
import { downloadBlob } from '../src/lib/downloadBlob'
import type { InvoicePeriodParticipantRow } from '../src/types/api'

const pushToast = vi.fn()
const onPdfQueued = vi.fn()
let session = 1
vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))
vi.mock('react-router-dom', () => ({ useNavigate: () => vi.fn() }))
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast }) }))
vi.mock('../src/lib/auth', () => ({
    useAuth() {
        const submitted = session
        return { isCurrentSession: () => submitted === session }
    },
}))
vi.mock('../src/lib/appSettings', () => ({ useAppSettings: () => ({ settings: {} }) }))
vi.mock('../src/lib/downloadBlob', () => ({ downloadBlob: vi.fn() }))
vi.mock('../src/lib/api/invoices', async importOriginal => ({
    ...await importOriginal<typeof import('../src/lib/api/invoices')>(),
    approveAllInvoices: vi.fn().mockResolvedValue({ approved: 1, blocked: [] }),
    downloadAllPdfs: vi.fn().mockResolvedValue(new Blob()),
    generateAllPdfs: vi.fn().mockResolvedValue({ invoice_count: 1 }),
    generateInvoicesForZev: vi.fn().mockResolvedValue({ participant_count: 1 }),
    sendAllInvoices: vi.fn().mockResolvedValue({ queued: 1, skipped: 0, unconfirmed: 0, invoice_ids: ['approved'] }),
}))

const may = { period_start: '2026-05-01', period_end: '2026-05-31' }
const june = { period_start: '2026-06-01', period_end: '2026-06-30' }
const rows = [
    { participant_id: 'p1', generation_eligibility: { state: 'eligible' }, invoice: null },
    { participant_id: 'p2', generation_eligibility: { state: 'eligible' },
        invoice: { id: 'draft', invoice_number: 'INV-001', status: 'draft', allowed_actions: ['approve', 'delete'] } },
    { participant_id: 'p3', participant_email: 'p3@example.org', invoice: { id: 'approved', status: 'approved', pdf_url: '/pdf', email_logs: [] } },
] as InvoicePeriodParticipantRow[]

// Keep the same observer mounted while React Query replaces its pending options.
let client: QueryClient
let root: ReturnType<typeof createRoot>
let actions: ReturnType<typeof useInvoiceActions>
function Harness({ selectedZevId, period, canWrite }: { selectedZevId: string; period: typeof may; canWrite: boolean }) {
    const result = useInvoiceActions({
        selectedZevId, period, canWrite, accountId: 7, rows,
        onPdfQueued, onDeleteClick: vi.fn(), onRecordPaymentClick: vi.fn(), onEmailHistory: vi.fn(),
    })
    useEffect(() => { actions = result })
    return null
}

async function render(selectedZevId: string, period: typeof may, canWrite = true) {
    await act(async () => root.render(createElement(QueryClientProvider, { client },
        createElement(Harness, { selectedZevId, period, canWrite }))))
}

afterEach(() => {
    act(() => root.unmount())
    client.clear()
    onlineManager.setOnline(true)
    vi.clearAllMocks()
})

async function mount(canWrite = true) {
    client = new QueryClient()
    root = createRoot(document.createElement('div'))
    await render('alpha', may, canWrite)
}

async function queue(submit: () => void) {
    onlineManager.setOnline(false)
    await act(async () => { submit() })
    const [mutation] = client.getMutationCache().getAll()
    expect(mutation.state.isPaused).toBe(true)
    return mutation
}

async function reconnect() {
    await act(async () => { onlineManager.setOnline(true); await client.resumePausedMutations() })
}

it.each([
    ['generate-all', generateInvoicesForZev],
    ['approve-all', approveAllInvoices],
    ['send-all', sendAllInvoices],
    ['generate-all-pdfs', generateAllPdfs],
] as const)('rejects queued %s when the period changes', async (key, request) => {
    await mount()
    const mutation = await queue(actions.batchMenuItems.find(item => item.key === key)!.onClick)
    await render('alpha', june)
    expect(actions.getRowWork(rows[0]).generating).toBe(false)
    expect(actions.getRowWork(rows[2]).sending).toBe(false)
    await reconnect()
    expect(request).not.toHaveBeenCalled()
    expect(mutation.state.status).toBe('error')
    expect(pushToast).not.toHaveBeenCalled()
    expect(onPdfQueued).not.toHaveBeenCalled()
})

it('dispatches once when the original writable period is still selected', async () => {
    await mount()
    await queue(actions.recommendedBatchAction!.onClick)
    await reconnect()
    expect(generateInvoicesForZev).toHaveBeenCalledExactlyOnceWith({ zev_id: 'alpha', ...may })
    expect(onPdfQueued).toHaveBeenCalledOnce()
})

it('keeps a draft locked on returning to a period while generation is in flight', async () => {
    await mount()
    const generation = Promise.withResolvers<Awaited<ReturnType<typeof generateInvoicesForZev>>>()
    vi.mocked(generateInvoicesForZev).mockReturnValueOnce(generation.promise)
    await act(async () => { actions.recommendedBatchAction!.onClick() })
    expect(generateInvoicesForZev).toHaveBeenCalledOnce()
    await render('alpha', june)
    expect(actions.getRowWork(rows[1]).generating).toBe(false)
    await render('alpha', may)
    expect(actions.getPrimaryRowAction(rows[1])).toMatchObject({ key: 'approve', disabled: true })
    expect(actions.getRowMenuItems(rows[1])).toContainEqual(expect.objectContaining({ key: 'delete', disabled: true }))
    await act(async () => { generation.resolve({ detail: '', queued: true, participant_count: 2 }) })
    expect(onPdfQueued).not.toHaveBeenCalled()
})

it('downloads the ZIP requested by a viewer with its original period name', async () => {
    await mount(false)
    await queue(actions.downloadPdfs)
    await render('beta', june, false)
    await reconnect()
    expect(downloadAllPdfs).toHaveBeenCalledWith({ zev_id: 'alpha', ...may })
    expect(downloadBlob).toHaveBeenCalledWith(expect.any(Blob), 'invoices-2026-05-01.zip')
})

it('reports a failed ZIP download after a period change in the same session', async () => {
    await mount(false)
    vi.mocked(downloadAllPdfs).mockRejectedValueOnce(new Error('Download failed'))
    await queue(actions.downloadPdfs)
    await render('alpha', june, false)
    await reconnect()
    expect(pushToast).toHaveBeenCalledWith(expect.any(String), 'error')
})

it('never dispatches a queued ZIP in another session', async () => {
    await mount(false)
    await queue(actions.downloadPdfs)
    session++
    await render('alpha', may, false)
    await reconnect()
    expect(downloadAllPdfs).not.toHaveBeenCalled()
    expect(pushToast).not.toHaveBeenCalled()
})

it('discards a ZIP that arrives in another session', async () => {
    await mount(false)
    const zip = Promise.withResolvers<Blob>()
    vi.mocked(downloadAllPdfs).mockReturnValueOnce(zip.promise)
    await act(async () => { actions.downloadPdfs() })
    expect(downloadAllPdfs).toHaveBeenCalledOnce()
    session++
    await render('alpha', may, false)
    await act(async () => { zip.resolve(new Blob()) })
    expect(downloadBlob).not.toHaveBeenCalled()
})

it.each([0, 2])('shows %i approvals alongside blocked drafts only in the submitting period', async approved => {
    await mount()
    const blocked = [{ invoice_number: 'INV-001', reason: 'Missing city.' }]
    vi.mocked(approveAllInvoices).mockResolvedValueOnce({ approved, blocked })
    await act(async () => { actions.batchMenuItems.find(item => item.key === 'approve-all')!.onClick() })
    await render('alpha', may)
    expect(actions.blockedApprovals).toEqual(blocked)
    expect(actions.approvedCount).toBe(approved)
    expect(pushToast).not.toHaveBeenCalled()
    await render('alpha', june)
    expect(actions.blockedApprovals).toEqual([])
    expect(actions.approvedCount).toBe(0)
})

it('refreshes overlapping periods and annual reports only for the submitting community when approval finishes late', async () => {
    await mount()
    const invalidate = vi.spyOn(client, 'invalidateQueries')
    const approval = Promise.withResolvers<Awaited<ReturnType<typeof approveAllInvoices>>>()
    vi.mocked(approveAllInvoices).mockReturnValueOnce(approval.promise)
    await act(async () => { actions.batchMenuItems.find(item => item.key === 'approve-all')!.onClick() })
    expect(approveAllInvoices).toHaveBeenCalledWith({ zev_id: 'alpha', ...may })
    await render('beta', june)
    await act(async () => { approval.resolve({ approved: 1, blocked: [] }) })
    const keys = invalidate.mock.calls.map(([filters]) => filters?.queryKey)
    expect(keys).toContainEqual(['invoices', 'period-overview', 'alpha'])
    expect(keys).toContainEqual(['invoices', 'annual-report', 'alpha'])
    expect(keys).toContainEqual(['invoices', 'readiness', 'alpha'])
    expect(keys).toContainEqual(['invoices', 'list', 'alpha'])
    expect(keys).not.toContainEqual(['invoices', 'list'])
    expect(keys.flat()).not.toContain('beta')
    expect(pushToast).not.toHaveBeenCalled()
})
