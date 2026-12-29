import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, createElement, useEffect } from 'react'
import { useInvoiceActions } from '../src/features/invoices/useInvoiceActions'
import type { InvoicePeriodParticipantRow } from '../src/types/api'
import { recordPayment } from '../src/lib/api/invoices'
import { queryKeys } from '../src/lib/api/queryKeys'

const pushToast = vi.fn()
const invalidateQueries = vi.fn()
const removeQueries = vi.fn()
const onPdfQueued = vi.fn()
// Appends the interpolated count so tests can assert the scope a label claims,
// not just which label was chosen.
const t = (key: string, opts?: { count?: number; generate?: string }) =>
  opts?.count === undefined ? key : opts.generate ? `${opts.generate} + replace ${opts.count}` : `${key}:${opts.count}`

const mutationInstances: Array<{
  mutate: ReturnType<typeof vi.fn>
  isPending: boolean
  options: Record<string, unknown>
}> = []

vi.mock('react-i18next', () => ({
  useTranslation: () => ({ t }),
}))

vi.mock('../src/lib/toast', () => ({
  useToast: () => ({ pushToast }),
}))

let session = 1
vi.mock('../src/lib/auth', () => ({
  useAuth() {
    const submitted = session
    return { isCurrentSession: () => submitted === session }
  },
}))

vi.mock('../src/lib/appSettings', async (importOriginal) => ({
  ...await importOriginal<typeof import('../src/lib/appSettings')>(),
  useAppSettings: () => ({ settings: { date_time_format: 'dd.MM.yyyy HH:mm' } }),
}))

const mockNavigate = vi.fn()

vi.mock('react-router-dom', () => ({
  useNavigate: () => mockNavigate,
}))

const ELIGIBLE = { state: 'eligible', invoice_id: null, invoice_number: null }

// What the server allows a manager of an active community, by status (a
// cancelled invoice here was never approved).
const MANAGER_ACTIONS: Record<string, string[]> = {
  draft: ['approve', 'delete'],
  approved: ['mark_sent', 'send_email'],
  sent: ['send_email', 'mark_paid', 'record_payment'],
  paid: ['correct', 'adjust'],
  cancelled: ['delete'],
}
const managed = <T extends { status: string }>(invoice: T) => ({ allowed_actions: MANAGER_ACTIONS[invoice.status], ...invoice })

vi.mock('@tanstack/react-query', () => ({
  useQueryClient: () => ({ invalidateQueries, removeQueries, cancelQueries: vi.fn() }),
  useMutation: (options: Record<string, unknown> & { mutationFn: (variables: unknown) => unknown }) => {
    const instance = {
      mutate: vi.fn(),
      mutateAsync: async (variables: unknown) => options.mutationFn(variables),
      isPending: false,
      options,
    }
    mutationInstances.push(instance)
    return instance
  },
}))

vi.mock('../src/lib/api/invoices', () => ({
  approveAllInvoices: vi.fn(),
  approveInvoice: vi.fn(),
  deleteInvoice: vi.fn(),
  downloadAllPdfs: vi.fn(),
  fetchInvoice: vi.fn(),
  generateAllPdfs: vi.fn(),
  generateInvoice: vi.fn(),
  generateInvoicePdf: vi.fn(),
  generateInvoicesForZev: vi.fn(),
  markInvoicePaid: vi.fn(),
  markInvoiceSent: vi.fn(),
  openInvoicePdf: vi.fn(),
  recordPayment: vi.fn(),
  retryFailedEmail: vi.fn(),
  sendAllInvoices: vi.fn(),
  sendInvoiceEmail: vi.fn(),
}))

type HookOptions = Parameters<typeof useInvoiceActions>[0]

const batchKeys = {
  generateAllMutation: 'generate-all',
  approveAllMutation: 'approve-all',
  sendAllMutation: 'send-all',
  generateAllPdfsMutation: 'generate-all-pdfs',
}

// Use the actual menu handler's submission for the mocked mutation callbacks.
function clickBatch(actions: ReturnType<typeof useInvoiceActions>, key: keyof typeof batchKeys) {
  actions.batchMenuItems.find(item => item.key === batchKeys[key])!.onClick()
  return vi.mocked(actions[key].mutate).mock.lastCall![0]
}

function createHarness(
  rowsOverride?: unknown[],
  periodOverride?: { period_start: string; period_end: string },
  extra: Partial<HookOptions> = {},
) {
  const latestResult = { current: null as ReturnType<typeof useInvoiceActions> | null }

  function Harness({ rows, options }: { rows?: unknown[]; options?: Partial<HookOptions> }) {
    const hookResult = useInvoiceActions({
      selectedZevId: 'zev-1',
      period: periodOverride ?? {
        period_start: '2026-05-01',
        period_end: '2026-05-31',
      },
      rows: (rows ?? rowsOverride) ?? [
        {
          participant_id: 'participant-1',
          invoice: null,
          generation_eligibility: ELIGIBLE,
        },
        {
          participant_id: 'participant-2',
          invoice: managed({
            id: 'invoice-draft',
            status: 'draft',
            pdf_url: null,
            email_logs: [],
            invoice_number: 'INV-001',
          }),
          generation_eligibility: ELIGIBLE,
        },
        {
          participant_id: 'participant-3',
          invoice: managed({
            id: 'invoice-approved',
            status: 'approved',
            pdf_url: null,
            email_logs: [],
            invoice_number: 'INV-002',
          }),
          generation_eligibility: null,
        },
        {
          participant_id: 'participant-4',
          invoice: managed({
            id: 'invoice-sent',
            status: 'sent',
            pdf_url: '/pdf/invoice-sent.pdf',
            email_logs: [
              {
                id: 'email-log-1',
                created_at: '2026-05-08T10:00:00Z',
                recipient: 'recipient@example.com',
                status: 'sent',
              },
            ],
            invoice_number: 'INV-003',
          }),
          generation_eligibility: null,
        },
      ] as any,
      onDeleteClick: vi.fn(),
      onEmailHistory: vi.fn(),
      onRecordPaymentClick: vi.fn(),
      onPdfQueued,
      ...extra,
      ...options,
    })

    useEffect(() => {
      latestResult.current = hookResult
    }, [hookResult])

    return null
  }

  return { Harness, getResult: () => latestResult.current }
}

describe('useInvoiceActions hook', () => {
  let container: HTMLDivElement
  let root: ReturnType<typeof createRoot>

  beforeEach(() => {
    mutationInstances.length = 0
    pushToast.mockClear()
    onPdfQueued.mockClear()
    invalidateQueries.mockClear()
    removeQueries.mockClear()
    container = document.createElement('div')
    document.body.appendChild(container)
    root = createRoot(container)
  })

  afterEach(() => {
    act(() => {
      root.unmount()
    })
    container.remove()
  })

  it.each([
    ['dynamic_price_gap', 'dynamicPriceGap'],
    ['bfe_market_billing_unavailable', 'bfeMarketBillingUnavailable'],
    ['premium_reading_resolution', 'premiumReadingResolution'],
    ['premium_settlement_required', 'premiumSettlementRequired'],
    ['quarterly_rmp_missing', 'quarterlyRmpMissing'],
    ['invalid_dynamic_tariff', 'invalidDynamicTariff'],
    ['premium_base_overlap', 'premiumBaseOverlap'],
    ['missing_percentage_grid_base', 'missingPercentageGridBase'],
    ['missing_feed_in_grid_base', 'missingFeedInGridBase'],
    ['dynamic_reading_price_change', 'dynamicReadingPriceChange'],
    ['dynamic_reading_interval_invalid', 'dynamicReadingOutsideWindow'],
    ['dynamic_price_overlap', 'dynamicPriceOverlap'],
    ['fixed_share_grid_missing', 'fixedShareProblem'],
  ])(
    'shows structured %s failures for single and bulk generation', (code, message) => {
      const { Harness, getResult } = createHarness()
      act(() => root.render(createElement(Harness)))
      const fields: Record<string, Record<string, string>> = {
        dynamic_price_gap: { missing_at: '2026-05-01T00:15:00Z' },
        bfe_market_billing_unavailable: {},
        quarterly_rmp_missing: { missing_at: '2027-03-31T22:00:00Z' },
        premium_reading_resolution: {},
        premium_settlement_required: {},
        invalid_dynamic_tariff: {},
        premium_base_overlap: { other_name: 'Export', overlap_from: '2026-05-01' },
        missing_percentage_grid_base: { missing_at: '2026-05-01T00:15:00Z' },
        missing_feed_in_grid_base: { missing_at: '2026-05-01T00:15:00Z' },
        dynamic_reading_price_change: { reading_at: '2026-05-01T00:00:00Z', price_changed_at: '2026-05-01T00:15:00Z' },
        dynamic_reading_interval_invalid: { reading_at: '2026-05-01T00:00:00Z', reason: 'outside_billing_window' },
        dynamic_price_overlap: { overlap_at: '2026-05-01T00:15:00Z' },
        fixed_share_grid_missing: { missing_at: '2026-05-01T00:15:00Z' },
      }
      const error = { isAxiosError: true, response: { data: { code, tariff_name: 'Grid', ...fields[code] } } }
      const actions = getResult()!
      for (const mutation of [actions.generateMutation, actions.generateAllMutation]) {
        const instance = mutationInstances.find((item) => item.mutate === mutation.mutate)!
        const onError = instance.options.onError as (error: unknown, variables: unknown) => void
        const variables = mutation === actions.generateAllMutation ? clickBatch(actions, 'generateAllMutation') : undefined
        act(() => onError(error, variables))
        expect(getResult()!.tariffProblem?.message).toBe(`pages.invoices.messages.${message}`)
        const destination = ['dynamic_reading_price_change', 'premium_reading_resolution'].includes(code) ? '/metering/imports'
          : code === 'dynamic_reading_interval_invalid' ? undefined : '/tariffs'
        expect(getResult()!.tariffProblem?.action?.to).toBe(destination)
        expect(pushToast).not.toHaveBeenCalled()
      }
    },
  )

  it('drops tariff recovery after a scope change and ignores a late generation error', () => {
    const { Harness, getResult } = createHarness()
    act(() => root.render(createElement(Harness)))
    const mutation = mutationInstances.find(item => item.mutate === getResult()!.generateMutation.mutate)!
    const variables = { participant_id: 'participant-1', period_start: '2026-05-01', period_end: '2026-05-31' }
    const context = (mutation.options.onMutate as (variables: unknown) => unknown)(variables)
    const error = { isAxiosError: true, response: { data: { code: 'invalid_dynamic_tariff', tariff_name: 'Grid' } } }
    const onError = mutation.options.onError as (error: unknown, variables: unknown, context: unknown) => void
    act(() => onError(error, variables, context))
    expect(getResult()!.tariffProblem?.message).toBe('pages.invoices.messages.invalidDynamicTariff')
    act(() => root.render(createElement(Harness, { options: { selectedZevId: 'zev-2' } })))
    expect(getResult()!.tariffProblem).toBeNull()
    act(() => onError(error, variables, context))
    expect(getResult()!.tariffProblem).toBeNull()
  })

  it('prioritizes correction review in Actions and keeps ordinary workflow actions in the menu', () => {
    const row = { participant_id: 'participant-3', invoice: managed({ id: 'invoice-approved', status: 'approved', needs_data_review: true, paid_chf: '0.00', email_logs: [] }) } as any
    const { Harness, getResult } = createHarness([row])
    act(() => root.render(createElement(Harness)))
    const review = getResult()!.getPrimaryRowAction(row)
    expect(review?.key).toBe('review-corrections')
    act(() => review!.onClick())
    expect(mockNavigate).toHaveBeenCalledWith('/billing/invoices/invoice-approved', {
      state: { from: '/billing/invoices', period_start: '2026-05-01', period_end: '2026-05-31' },
    })
    expect(getResult()!.getRowMenuItems(row)).toEqual(expect.arrayContaining([
      expect.objectContaining({ key: 'send-email' }),
    ]))
  })

  it('returns row actions and batch recommendation from hook state', () => {
    const { Harness, getResult } = createHarness()

    act(() => {
      root.render(createElement(Harness))
    })

    const result = getResult()
    expect(result).not.toBeNull()

    const noInvoiceAction = result!.getPrimaryRowAction({ participant_id: 'participant-1', invoice: null, generation_eligibility: ELIGIBLE } as any)
    const draftAction = result!.getPrimaryRowAction({ participant_id: 'participant-2', invoice: managed({ status: 'draft' }) } as any)
    const approvedAction = result!.getPrimaryRowAction({ participant_id: 'participant-3', invoice: managed({ id: 'invoice-approved', status: 'approved' }) } as any)
    const sentAction = result!.getPrimaryRowAction({ participant_id: 'participant-4', invoice: managed({ id: 'invoice-sent', status: 'sent' }) } as any)

    expect(noInvoiceAction?.label).toBe('pages.invoices.generateInvoice')
    expect(draftAction?.label).toBe('pages.invoices.approve')
    expect(approvedAction?.label).toBe('pages.invoices.sendEmail')
    expect(sentAction?.label).toBe('pages.invoices.markPaid')
    // participant-1 has no invoice yet, so generation outranks approval.
    expect(result!.recommendedBatchAction?.label).toBe('pages.invoices.batch.generateAllCount:1 + replace 1')
    expect(result!.getRowMenuItems({ participant_id: 'participant-4', invoice: managed({ id: 'invoice-sent', status: 'sent', pdf_url: '/pdf/invoice-sent.pdf', email_logs: [], invoice_number: 'INV-003' }) } as any)).toEqual(
      expect.arrayContaining([
        expect.objectContaining({ key: 'open-pdf', label: 'common.openPdf' }),
        expect.objectContaining({ key: 'regenerate-pdf' }),
        expect.objectContaining({ key: 'resend-email' }),
      ]),
    )
    // The row menu opens a stored document; without one there is nothing to open.
    expect(result!.getRowMenuItems({ participant_id: 'participant-2', invoice: managed({ id: 'invoice-draft', status: 'draft', pdf_url: null, email_logs: [] }) } as any)
      .map((item) => item.key)).not.toContain('open-pdf')
  })

  it('labels a partly paid row for the rest', () => {
    const { Harness, getResult } = createHarness()
    act(() => root.render(createElement(Harness)))
    const sent = (paidChf: string, outstandingChf: string) => ({
      participant_id: 'participant-4',
      invoice: managed({
        id: 'invoice-sent', status: 'sent', paid_chf: paidChf, outstanding_chf: outstandingChf,
        total_chf: '100.00', amount_due_chf: '100.00',
      }),
    } as any)

    expect(getResult()!.getPrimaryRowAction(sent('0.00', '100.00'))?.label).toBe('pages.invoices.markPaid')
    const restAction = getResult()!.getPrimaryRowAction(sent('25.00', '75.00'))
    expect(restAction?.label).toBe('pages.invoices.markRestPaid')
  })

  it('offers record payment in the row menu only when the server allows it', () => {
    const onRecordPaymentClick = vi.fn()
    const { Harness, getResult } = createHarness(undefined, undefined, { onRecordPaymentClick })
    act(() => root.render(createElement(Harness)))
    const result = getResult()!
    const row = (allowed: string[]) => ({
      participant_id: 'participant-4',
      invoice: { id: 'invoice-sent', status: 'sent', pdf_url: null, allowed_actions: allowed },
    } as any)

    const item = result.getRowMenuItems(row(MANAGER_ACTIONS.sent)).find((entry) => entry.key === 'record-payment')
    expect(item?.label).toBe('pages.invoiceDetail.payments.record')
    item?.onClick()
    expect(onRecordPaymentClick).toHaveBeenCalledWith('invoice-sent')

    // A payout, a credit-covered or a settled invoice: the server leaves record_payment out.
    expect(result.getRowMenuItems(row(['send_email', 'mark_paid'])).map((entry) => entry.key)).not.toContain('record-payment')
  })

  it('shows delete, mark sent and resend only when the server allows them', () => {
    const { Harness, getResult } = createHarness()
    act(() => root.render(createElement(Harness)))
    const result = getResult()!
    const keys = (status: string, allowed: string[]) => result.getRowMenuItems({
      participant_id: 'participant-4',
      invoice: { id: `invoice-${status}`, status, pdf_url: null, email_logs: [], allowed_actions: allowed },
    } as any).map((entry) => entry.key)

    expect(keys('draft', MANAGER_ACTIONS.draft)).toContain('delete')
    // An issued, credited or paid invoice keeps its number: no delete.
    expect(keys('cancelled', [])).not.toContain('delete')
    expect(keys('approved', MANAGER_ACTIONS.approved)).toContain('mark-sent')
    expect(keys('sent', MANAGER_ACTIONS.sent)).toContain('resend-email')
    // A viewer, or a disabled community: nothing that changes the invoice.
    for (const status of ['draft', 'approved', 'sent']) {
      expect(keys(status, [])).not.toContain('delete')
      expect(keys(status, [])).not.toContain('mark-sent')
      expect(keys(status, [])).not.toContain('resend-email')
      expect(keys(status, [])).not.toContain('record-payment')
      expect(result.getPrimaryRowAction({ participant_id: 'participant-4', invoice: { id: 'x', status, allowed_actions: [] } } as any)).toBeNull()
    }
  })

  it('drops the deleted invoice detail and refreshes billing views of every period', () => {
    const { Harness, getResult } = createHarness()
    act(() => root.render(createElement(Harness)))
    const instance = mutationInstances.find((item) => item.mutate === getResult()!.deleteMutation.mutate)!
    act(() => (instance.options.onSuccess as (result: unknown, id: string) => void)(undefined, 'invoice-draft'))
    expect(pushToast).toHaveBeenCalledWith('pages.invoices.messages.deleted', 'success')
    expect(removeQueries).toHaveBeenCalledWith({ queryKey: ['invoices', 'detail', 'invoice-draft'] })
    const invalidatedKeys = invalidateQueries.mock.calls.map((call) => (call[0] as { queryKey: unknown }).queryKey)
    expect(invalidatedKeys).toEqual(expect.arrayContaining([
      ['invoices', 'list'],
      ['invoices', 'period-overview'],
      ['invoices', 'readiness'],
      ['invoices', 'readiness-list'],
      ['invoices', 'attention'],
    ]))
  })

  it('blocks a retained payment action after write access is revoked', async () => {
    const { Harness, getResult } = createHarness()
    act(() => root.render(createElement(Harness)))
    const record = getResult()!.recordPayment
    act(() => root.render(createElement(Harness, { options: { canWrite: false } })))
    vi.mocked(recordPayment).mockClear()
    await act(async () => { await record('invoice-sent', { expected_updated_at: '2026-05-01T10:00:00Z', expected_outstanding_chf: '100.00', amount_chf: '10.00', paid_on: '2026-05-10', note: '' }, vi.fn()) })
    expect(recordPayment).not.toHaveBeenCalled()
    expect(pushToast).not.toHaveBeenCalled()
  })

})

/**
 * The recommendation must follow the workflow — generate, then approve, then
 * send. Recommending approval while participants still lack an invoice skips
 * them silently: approve-all only touches drafts, so the button reports success
 * and leaves the late joiner unbilled.
 */
describe('recommendedBatchAction ordering', () => {
  let container: HTMLDivElement
  let root: ReturnType<typeof createRoot>

  beforeEach(() => {
    mutationInstances.length = 0
    pushToast.mockClear()
    onPdfQueued.mockClear()
    invalidateQueries.mockClear()
    container = document.createElement('div')
    document.body.appendChild(container)
    root = createRoot(container)
  })

  afterEach(() => {
    act(() => {
      root.unmount()
    })
    container.remove()
  })

  function recommend(rows: unknown[]) {
    const { Harness, getResult } = createHarness(rows)
    act(() => {
      root.render(createElement(Harness))
    })
    return getResult()!.recommendedBatchAction
  }

  function mountRows(rows: unknown[]) {
    const { Harness, getResult } = createHarness(rows)
    act(() => {
      root.render(createElement(Harness))
    })
    return getResult()!
  }

  const noInvoice = (id: string, eligibility: unknown = ELIGIBLE) => ({
    participant_id: id, invoice: null, generation_eligibility: eligibility,
  })
  const blocked = (id: string, invoiceId: string) => noInvoice(id, {
    state: 'blocked', invoice_id: invoiceId, invoice_number: 'T-1',
  })
  const covered = (id: string, invoiceId: string) => noInvoice(id, {
    state: 'covered', invoice_id: invoiceId, invoice_number: 'T-1',
  })

  const withStatus = (id: string, status: string) => ({
    participant_id: id,
    participant_email: `${id}@example.test`,
    invoice: managed({ id: `invoice-${id}`, status, pdf_url: null, email_logs: [], invoice_number: id }),
    generation_eligibility: ['draft', 'cancelled'].includes(status) ? ELIGIBLE : null,
  })

  it('counts missing invoices and draft replacements separately', () => {
    expect(recommend([noInvoice('p1'), withStatus('p2', 'draft'), withStatus('p3', 'draft')])?.label).toBe(
      'pages.invoices.batch.generateAllCount:1 + replace 2',
    )
  })

  it('recommends approval once every participant has an invoice', () => {
    expect(recommend([withStatus('p1', 'draft'), withStatus('p2', 'draft')])?.label).toBe(
      'pages.invoices.batch.approveAllCount:2',
    )
  })

  it('omits approval for a draft the server has blocked', () => {
    const row = withStatus('p1', 'draft')
    const draft = { ...row, invoice: { ...row.invoice, allowed_actions: ['delete'] } }
    const result = mountRows([draft])
    expect(result.getPrimaryRowAction(draft as any)).toBeNull()
    expect(result.batchMenuItems.map(item => item.key)).not.toContain('approve-all')
  })

  it('recommends sending once nothing is left in draft', () => {
    expect(recommend([withStatus('p1', 'approved'), withStatus('p2', 'approved')])?.label).toBe(
      'pages.invoices.batch.sendAllCount:2',
    )
  })

  it('recommends nothing once every invoice has been sent', () => {
    expect(recommend([withStatus('p1', 'sent'), withStatus('p2', 'paid')])).toBeNull()
  })

  it('counts a cancelled invoice as needing regeneration', () => {
    expect(recommend([withStatus('p1', 'cancelled'), withStatus('p2', 'sent')])?.label).toBe(
      'pages.invoices.batch.generateAllCount:1',
    )
  })

  it('offers cancelled generation once while preserving PDF and delete actions', () => {
    const row = withStatus('p1', 'cancelled')
    const result = mountRows([row])
    expect(result.getPrimaryRowAction(row as any)?.key).toBe('generate')
    expect(result.getRowMenuItems(row as any).map(item => item.key)).toEqual(['delete', 'generate-pdf'])
  })

  it('keeps invoice actions on historical rows without offering generation', () => {
    const cancelled = { ...withStatus('p1', 'cancelled'), generation_eligibility: null }
    const draft = { ...withStatus('p2', 'draft'), generation_eligibility: null }
    const result = mountRows([cancelled, draft])
    expect(result.getPrimaryRowAction(cancelled as any)).toBeNull()
    expect(result.getRowMenuItems(cancelled as any).map(item => item.key)).toEqual(['delete', 'generate-pdf'])
    const review = result.getPrimaryRowAction(draft as any)
    expect(review?.key).toBe('review-draft')
    review!.onClick()
    expect(mockNavigate).toHaveBeenCalledWith('/billing/invoices/invoice-p2', expect.anything())
    expect(result.getRowMenuItems(draft as any).map(item => item.key)).toContain('delete')
    expect(result.batchMenuItems.map(item => item.key)).not.toContain('approve-all')
    expect(result.getRowMenuItems(draft as any).map(item => item.key)).not.toContain('generate-again')
    expect(result.batchMenuItems.map(item => item.key)).not.toContain('generate-all')
  })

  it('does not offer generation for an archived cancelled invoice', () => {
    const cancelled = withStatus('p1', 'cancelled')
    const row = {
      ...cancelled, generation_eligibility: null,
      invoice: { ...cancelled.invoice, participant_anonymized_at: '2026-06-01T12:00:00Z' },
    }
    const result = mountRows([row])
    expect(result.getPrimaryRowAction(row as any)).toBeNull()
    expect(result.recommendedBatchAction).toBeNull()
  })

  it('no longer recommends a PDF pass — PDFs arrive with the invoice', () => {
    expect(recommend([withStatus('p1', 'sent'), withStatus('p2', 'sent')])).toBeNull()
  })

  it('excludes blocked and covered rows from generation candidates', () => {
    const result = mountRows([noInvoice('p1'), blocked('p2', 'inv-locked'), covered('p3', 'inv-cover')])
    expect(result.recommendedBatchAction?.label).toBe(
      'pages.invoices.batch.generateAllCount:1',
    )
  })

  it('does not offer bulk replacement when no invoices are missing', () => {
    expect(mountRows([withStatus('p1', 'draft')]).batchMenuItems.map(item => item.key)).not.toContain('generate-all')
  })

  it('offers a draft row Regenerate when eligible, Review conflict when blocked, the covering invoice when covered', () => {
    const eligible = withStatus('p1', 'draft')
    const blockedDraft = {
      ...withStatus('p2', 'draft'),
      generation_eligibility: { state: 'blocked', invoice_id: 'inv-locked', invoice_number: 'T-1' },
    }
    const coveredDraft = {
      ...withStatus('p3', 'draft'),
      generation_eligibility: { state: 'covered', invoice_id: 'inv-cover', invoice_number: 'T-2' },
    }
    const result = mountRows([eligible, blockedDraft, coveredDraft])
    const eligibleKeys = result.getRowMenuItems(eligible as any).map(item => item.key)
    expect(eligibleKeys).toContain('generate-again')
    expect(eligibleKeys).not.toContain('review-conflict')
    const blockedKeys = result.getRowMenuItems(blockedDraft as any).map(item => item.key)
    expect(blockedKeys).toContain('review-conflict')
    expect(blockedKeys).not.toContain('generate-again')
    const coveredItems = result.getRowMenuItems(coveredDraft as any)
    expect(coveredItems.find(item => item.key === 'review-conflict')?.label).toBe('pages.invoices.viewCoveringInvoice')
    expect(coveredItems.map(item => item.key)).not.toContain('generate-again')
  })

  it('keeps batch operations without eligible targets out of the menu', () => {
    const result = mountRows([noInvoice('p1'), withStatus('p2', 'draft'), withStatus('p3', 'sent')])
    expect(result.batchMenuItems.map(item => item.key)).toEqual(['generate-all', 'approve-all', 'generate-all-pdfs'])
    expect(mountRows([covered('p1', 'old'), blocked('p2', 'locked')]).batchMenuItems).toEqual([])
  })

  type Instance = (typeof mutationInstances)[number]
  const instanceOf = (mutation: { mutate: unknown }): Instance =>
    mutationInstances.findLast(instance => instance.mutate === mutation.mutate)!
  const nextPeriod = { period_start: '2026-06-01', period_end: '2026-06-30' }
  const overviewInvalidations = (period = '2026-05-01') => invalidateQueries.mock.calls
    .filter(([{ queryKey }]) => queryKey[1] === 'period-overview' && queryKey.includes(period)).length

  type MutationKey = 'generateMutation' | 'emailMutation' | keyof typeof batchKeys
  const base: Partial<HookOptions> = { accountId: 1, canWrite: true }

  /** One mounted hook instance; `update` re-renders it with new props. */
  function mountInstance(rows: unknown[]) {
    const { Harness, getResult } = createHarness(rows, undefined, base)
    const update = (options: Partial<HookOptions> = {}) => act(() => root.render(createElement(Harness, { options })))
    update()
    // TanStack Query calls the latest options' callbacks with the context
    // onMutate returned when the request was made.
    const latest = (key: MutationKey) => instanceOf(getResult()![key])
    const submit = (key: MutationKey, result: unknown, variables?: unknown) => {
      if (key !== 'generateMutation' && key !== 'emailMutation') variables = clickBatch(getResult()!, key)
      const context = (latest(key).options.onMutate as ((variables: unknown) => unknown) | undefined)?.(variables)
      return {
        context, variables,
        accept: () => act(() => (latest(key).options.onSuccess as (...args: unknown[]) => void)(result, variables, context)),
      }
    }
    return { update, submit, getResult }
  }

  it.each([
    ['11.00', '10.00', 'recalculatedChanged'],
    ['10.00', '10.00', 'recalculatedUnchanged'],
    [' ', '0.00', 'recalculatedChanged'],
  ])('reports regeneration from a previous total of %s to %s', (total, nextTotal, message) => {
    const hook = mountInstance([{ ...noInvoice('p1'), invoice: { id: 'old', invoice_number: 'OLD', status: 'draft', total_chf: total } }])
    hook.submit('generateMutation', { id: 'new', total_chf: nextTotal }, { participant_id: 'p1' }).accept()
    expect(pushToast).toHaveBeenCalledWith(`pages.invoices.dataReview.${message}`, 'success')
  })

  it('snapshots generation targets and starts watching them on acceptance', () => {
    const member = { ...noInvoice('p1'), metering_points_total: 0, participant_valid_from: '2026-05-31' }
    const historical = { ...withStatus('p4', 'cancelled'), generation_eligibility: null }
    const hook = mountInstance([member, blocked('p2', 'locked'), withStatus('p3', 'draft'), historical])
    expect(hook.getResult()!.recommendedBatchAction?.label).toBe('pages.invoices.batch.generateAllCount:1 + replace 1')
    expect(hook.getResult()!.getPrimaryRowAction(member as any)?.key).toBe('generate')
    hook.submit('generateAllMutation', { participant_count: 3 }).accept()
    expect(onPdfQueued).toHaveBeenCalledWith(new Map([['p1', null], ['p3', 'invoice-p3']]))
    expect(invalidateQueries).toHaveBeenCalledWith({ queryKey: ['invoices', 'mine'] })
    // The busy rows report a queued batch; no toast repeats it.
    expect(pushToast).not.toHaveBeenCalled()
  })

  const transitions: Array<[string, Array<Partial<HookOptions>>]> = [
    ['period A → B', [{ period: nextPeriod }]],
    ['community A → B', [{ selectedZevId: 'zev-2' }]],
    ['account change', [{ accountId: 2 }]],
    ['write access revoked', [{ canWrite: false }]],
    ['period A → B → A', [{ period: nextPeriod }, {}]],
  ]
  const mutations: Array<[MutationKey, unknown, unknown]> = [
    ['generateAllMutation', { participant_count: 1 }, undefined],
    ['approveAllMutation', { approved: 1, blocked: [] }, undefined],
    ['generateMutation', {}, { participant_id: 'p1' }],
    ['generateAllPdfsMutation', {}, undefined],
    ['sendAllMutation', { queued: 1, skipped: 0, unconfirmed: 0, invoice_ids: ['invoice-p3'] }, undefined],
    ['emailMutation', {}, 'invoice-p3'],
  ]

  it('offers read-only history for a row with delivery attempts', () => {
    const onEmailHistory = vi.fn()
    const row = {
      participant_id: 'p1',
      invoice: { id: 'i1', status: 'sent', email_logs: [{ id: 'log' }] },
    } as InvoicePeriodParticipantRow
    const hook = mountInstance([row])
    hook.update({ onEmailHistory, canWrite: false })
    const items = hook.getResult()!.getRowMenuItems
    items(row).find(item => item.key === 'email-history')!.onClick()
    expect(onEmailHistory).toHaveBeenCalledWith('i1')
    expect(items({ ...row, invoice: { ...row.invoice!, email_logs: [] } }).map(item => item.key)).not.toContain('email-history')
  })

  describe.each(transitions)('after %s in the same hook instance', (_name, steps) => {
    beforeEach(() => vi.useFakeTimers())
    afterEach(() => vi.useRealTimers())

    it.each(mutations)('ignores a late %s acceptance and refreshes only its origin', async (key, result, variables) => {
      const rows = [noInvoice('p1'), withStatus('p2', 'draft'), { ...withStatus('p3', 'approved'), participant_email: 'p3@example.test' }]
      const hook = mountInstance(rows)
      const late = hook.submit(key, result, variables)
      const sessionChanged = steps.some(step => step.accountId !== undefined)
      if (sessionChanged) session++
      for (const step of steps) hook.update(step)
      invalidateQueries.mockClear()
      await late.accept()
      expect(onPdfQueued).not.toHaveBeenCalled()
      expect(pushToast).not.toHaveBeenCalled()
      if (sessionChanged && key in batchKeys) expect(invalidateQueries).not.toHaveBeenCalled()
      else if (key === 'approveAllMutation') {
        for (const queryKey of [
          queryKeys.invoices.periodOverviewsForZev('zev-1'), queryKeys.invoices.annualReportsForZev('zev-1'),
          queryKeys.invoices.attention('zev-1'), queryKeys.invoices.mine(),
        ]) expect(invalidateQueries).toHaveBeenCalledWith({ queryKey })
        expect(invalidateQueries).not.toHaveBeenCalledWith({ queryKey: queryKeys.invoices.annualReportsForZev('zev-2') })
      } else expect(overviewInvalidations('2026-05-01')).toBe(1)
      if (steps.length === 1 && steps[0].period) expect(overviewInvalidations('2026-06-01')).toBe(0)
      // No delivery tracking started: nothing polls, nothing is locked.
      invalidateQueries.mockClear()
      act(() => { vi.advanceTimersByTime(10_000) })
      expect(invalidateQueries).not.toHaveBeenCalled()
      expect(hook.getResult()!.getRowWork(rows[2] as any).sending).toBe(false)
    })
  })

  it('ignores an acceptance that arrives after the page unmounted', () => {
    const hook = mountInstance([noInvoice('p1')])
    const late = hook.submit('generateAllMutation', { participant_count: 1 })
    const onSuccess = instanceOf(hook.getResult()!.generateAllMutation).options.onSuccess as (...args: unknown[]) => void
    act(() => root.render(null))
    onSuccess({ participant_count: 1 }, late.variables, late.context)
    expect(onPdfQueued).not.toHaveBeenCalled()
  })

  it('keeps generation disabled for accepted targets until their invoices arrive', () => {
    const { Harness, getResult } = createHarness(undefined, undefined, { pendingGeneration: new Set(['p1']) })
    const rows = [noInvoice('p1'), noInvoice('p2')]
    act(() => root.render(createElement(Harness, { rows })))
    const queued = getResult()!
    expect(queued.getRowWork(rows[0] as any).generating).toBe(true)
    expect(queued.getRowWork(rows[1] as any).generating).toBe(false)
    expect(queued.recommendedBatchAction?.disabled).toBe(true)
    expect(queued.getPrimaryRowAction(rows[0] as any)?.disabled).toBe(true)
    expect(queued.getPrimaryRowAction(rows[1] as any)?.disabled).toBe(false)

    const draft = withStatus('p1', 'draft')
    act(() => root.render(createElement(Harness, { rows: [draft, noInvoice('p2')] })))
    expect(getResult()!.getPrimaryRowAction(draft as any)?.disabled).toBe(true)
    expect(getResult()!.batchMenuItems.find(item => item.key === 'approve-all')?.disabled).toBe(true)
    act(() => root.render(createElement(Harness, { rows: [draft, noInvoice('p2')], options: { pendingGeneration: new Set<string>() } })))
    expect(getResult()!.getPrimaryRowAction(draft as any)?.disabled).toBe(false)
    expect(getResult()!.batchMenuItems.find(item => item.key === 'generate-all')?.disabled).toBe(false)
  })

  it('promotes the first workflow action this range allows', () => {
    const { Harness, getResult } = createHarness([noInvoice('p1'), withStatus('p2', 'draft')], undefined, { canGenerate: false })
    act(() => root.render(createElement(Harness)))
    expect(getResult()!.recommendedBatchAction?.key).toBe('approve-all')
    expect(getResult()!.batchMenuItems.map(item => item.key)).not.toContain('generate-all')
  })

  describe('send all delivery tracking', () => {
    const approved = (id: string, logs: unknown[] = []) => ({
      ...withStatus(id, 'approved'), participant_email: `${id}@example.test`,
      invoice: { ...withStatus(id, 'approved').invoice, email_logs: logs },
    })
    const sendAllResult = (...ids: string[]) => ({
      queued: ids.length, skipped: 0, unconfirmed: 0, invoice_ids: ids.map(id => `invoice-${id}`),
    })
    const delivered = (id: string, status: string) => ({
      ...approved(id), invoice: { ...approved(id).invoice, status: status === 'sent' ? 'sent' : 'approved',
        email_logs: [{ id: `log-${id}`, status, created_at: '2026-06-01T10:00:00Z' }] },
    })

    beforeEach(() => {
      vi.useFakeTimers()
      invalidateQueries.mockClear()
      pushToast.mockClear()
    })
    afterEach(() => vi.useRealTimers())

    it('polls the period until every target has a terminal attempt', () => {
      const { update, submit, getResult } = mountInstance([approved('p1'), approved('p2')])
      submit('sendAllMutation', sendAllResult('p1', 'p2')).accept()
      expect(getResult()!.batchMenuItems.find(item => item.key === 'send-all')?.disabled).toBe(true)
      invalidateQueries.mockClear()
      act(() => { vi.advanceTimersByTime(2_500) })
      expect(overviewInvalidations()).toBe(1)

      // One delivery settles; the other is still outstanding.
      update({ rows: [delivered('p1', 'sent'), approved('p2')] })
      act(() => { vi.advanceTimersByTime(2_500) })
      expect(overviewInvalidations()).toBe(2)

      update({ rows: [delivered('p1', 'sent'), delivered('p2', 'failed')] })
      invalidateQueries.mockClear()
      act(() => { vi.advanceTimersByTime(30_000) })
      expect(overviewInvalidations()).toBe(0)
      expect(pushToast).not.toHaveBeenCalledWith('pages.invoices.messages.emailPollingTimeout', 'error')
    })

    it('does not wait for an invoice the server left out', () => {
      const sending = approved('p2', [{ id: 'log-p2', status: 'pending', created_at: '2026-06-01T10:00:00Z' }])
      const { update, submit } = mountInstance([approved('p1'), sending])
      submit('sendAllMutation', { ...sendAllResult('p1'), unconfirmed: 1 }).accept()
      update({ rows: [delivered('p1', 'sent'), sending] })
      act(() => { vi.advanceTimersByTime(300_000) })
      expect(pushToast).not.toHaveBeenCalledWith('pages.invoices.messages.emailPollingTimeout', 'error')
    })

    it('keeps watching through three one-minute retries until the final refusal', () => {
      const { update, submit, getResult } = mountInstance([approved('p1')])
      submit('sendAllMutation', sendAllResult('p1')).accept()
      for (const id of ['retry-1', 'retry-2', 'retry-3']) {
        const waiting = approved('p1', [{ id, status: 'pending', created_at: '2026-06-01T10:00:00Z' }])
        update({ rows: [waiting] })
        act(() => { vi.advanceTimersByTime(60_000) })
        expect(getResult()!.batchMenuItems.find(item => item.key === 'send-all')?.disabled).toBe(true)
      }
      update({ rows: [delivered('p1', 'failed')] })
      expect(getResult()!.batchMenuItems.find(item => item.key === 'send-all')?.disabled).toBe(false)
      expect(pushToast).not.toHaveBeenCalledWith('pages.invoices.messages.emailPollingTimeout', 'error')
    })

    it('stops at the deadline and says delivery is still unknown', () => {
      const { submit } = mountInstance([approved('p1')])
      submit('sendAllMutation', sendAllResult('p1')).accept()
      act(() => { vi.advanceTimersByTime(300_000) })
      expect(pushToast).toHaveBeenCalledWith('pages.invoices.messages.emailPollingTimeout', 'error')
      invalidateQueries.mockClear()
      act(() => { vi.advanceTimersByTime(10_000) })
      expect(overviewInvalidations()).toBe(0)
    })

  })

  it('links a blocked row to its locked invoice instead of generating', () => {
    const result = mountRows([blocked('p1', 'inv-locked')])
    const action = result.getPrimaryRowAction({ participant_id: 'p1', invoice: null, generation_eligibility: { state: 'blocked', invoice_id: 'inv-locked', invoice_number: 'T-1' } } as any)
    expect(action?.key).toBe('review-conflict')
    expect(action?.label).toBe('pages.invoices.reviewConflict')
    action?.onClick()
    expect(mockNavigate).toHaveBeenCalledWith('/billing/invoices/inv-locked', {
      state: { from: '/billing/invoices', period_start: '2026-05-01', period_end: '2026-05-31' },
    })
  })

  it('offers no action on a covered row: its progress cell links the covering invoice', () => {
    const result = mountRows([covered('p1', 'inv-cover')])
    expect(result.getPrimaryRowAction({ participant_id: 'p1', invoice: null, generation_eligibility: { state: 'covered', invoice_id: 'inv-cover', invoice_number: 'T-1' } } as any)).toBeNull()
  })

  it('keeps a historical viewed period on conflict navigation for the return link', () => {
    const { Harness, getResult } = createHarness(
      [blocked('p1', 'inv-locked')],
      { period_start: '2026-02-01', period_end: '2026-02-28' },
    )
    act(() => {
      root.render(createElement(Harness))
    })
    const action = getResult()!.getPrimaryRowAction({
      participant_id: 'p1', invoice: null,
      generation_eligibility: { state: 'blocked', invoice_id: 'inv-locked', invoice_number: 'T-1' },
    } as any)
    action?.onClick()
    expect(mockNavigate).toHaveBeenCalledWith('/billing/invoices/inv-locked', {
      state: { from: '/billing/invoices', period_start: '2026-02-01', period_end: '2026-02-28' },
    })
  })
})
