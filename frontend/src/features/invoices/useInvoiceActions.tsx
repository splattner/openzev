import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useCallback, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { formatChf } from '../../lib/numbers'
import { useNavigate } from 'react-router-dom'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import {
    faCheck,
    faCheckDouble,
    faEnvelope,
    faFileInvoice,
    faFilePdf,
    faMoneyBillWave,
    faPaperPlane,
    faPlus,
    faRotate,
    faTrash,
    faTriangleExclamation,
} from '@fortawesome/free-solid-svg-icons'
import {
    approveAllInvoices,
    deleteInvoice,
    downloadAllPdfs,
    generateAllPdfs,
    generateInvoice,
    generateInvoicePdf,
    generateInvoicesForZev,
    markInvoiceSent,
    openInvoicePdf,
    sendAllInvoices,
    sendInvoiceEmail,
} from '../../lib/api/invoices'
import { invoiceErrorText } from './paymentReference'
import { formatApiError, invoiceNotReplaceablePayload } from '../../lib/api/errors'
import { queryKeys } from '../../lib/api/queryKeys'
import { downloadBlob } from '../../lib/downloadBlob'
import { useAppSettings } from '../../lib/appSettings'
import { useAuth } from '../../lib/auth'
import { useToast } from '../../lib/toast'
import { useWriteScope } from '../../lib/useWriteScope'
import type { GenerationTargets } from './pdfWatch'
import { isDeliveryUnknown, isHistoricalDraft, liveInvoice, type InvoiceRowWork } from './invoiceRowState'
import { getLatestEmailLog } from './emailLogs'
import { useEmailDelivery } from './useEmailDelivery'
import { refreshAfterInvoiceApproval, refreshAfterInvoiceDelete } from './refreshInvoiceViews'
import { invoiceRowCounts } from './invoiceRowFilters'
import { formatInvoiceTariffProblem, invoiceTariffProblem, type InvoiceTariffProblem } from './invoiceTariffProblem'
import { isAllowed, isPartlyPaid, nextInvoiceWorkflowAction } from './invoiceStatus'
import { useInvoiceApproval, useInvoicePayment } from './useInvoiceWrite'
import type { ActionMenuItem } from '../../components/ActionMenu'
import type { InvoicePeriodParticipantRow } from '../../types/api'

/** Send all queues approved invoices that have a recipient and were not possibly delivered already. */
function isSendable(row: InvoicePeriodParticipantRow): boolean {
    return row.invoice?.status === 'approved' && !!row.participant_email && !isDeliveryUnknown(row.invoice)
}

export function useInvoiceActions({
    selectedZevId,
    period,
    rows,
    onEmailHistory,
    onDeleteClick,
    onRecordPaymentClick,
    onPdfQueued,
    pendingGeneration = new Set<string>(),
    canGenerate = true,
    canWrite = true,
    accountId,
}: {
    selectedZevId: string
    period: { period_start: string; period_end: string }
    rows: InvoicePeriodParticipantRow[]
    pendingGeneration?: ReadonlySet<string>
    canGenerate?: boolean
    canWrite?: boolean
    accountId?: number
    onEmailHistory: (invoiceId: string) => void
    onDeleteClick: (invoiceId: string) => void
    onRecordPaymentClick: (invoiceId: string) => void
    /** Called when an action queued PDF work the operator should see arrive. */
    onPdfQueued: (targets?: GenerationTargets) => void
}) {
    const { t } = useTranslation()
    const navigate = useNavigate()
    const queryClient = useQueryClient()
    const { pushToast } = useToast()
    const { settings } = useAppSettings()
    const { isCurrentSession } = useAuth()

    const writeScope = useWriteScope({
        selectedZevId,
        scopeKey: `${period.period_start}|${period.period_end}`,
        accountId,
        canWrite,
    }, t('common.error'))
    const { scope, isCurrent, assertWritable } = writeScope

    const [tariffProblem, setTariffProblem] = useState<(InvoiceTariffProblem & { scope: typeof scope }) | null>(null)

    const periodOverviewInvalidationKey = useMemo(
        () => (
            selectedZevId
                ? queryKeys.invoices.periodOverview(selectedZevId, period.period_start, period.period_end)
                : queryKeys.invoices.periodOverviewRoot
        ),
        [selectedZevId, period.period_start, period.period_end],
    )

    const invalidatePeriodOverview = useCallback(() => {
        void queryClient.invalidateQueries({ queryKey: periodOverviewInvalidationKey })
    }, [periodOverviewInvalidationKey, queryClient])

    const invalidateInvoicesList = useCallback(() => {
        void queryClient.invalidateQueries({ queryKey: queryKeys.invoices.lists() })
        void queryClient.invalidateQueries({ queryKey: queryKeys.invoices.mine() })
    }, [queryClient])

    // Billing mutations also move Overview's period cards: readiness steps
    // and cross-period attention derive from the same invoice states.
    const invalidateCockpit = useCallback(() => {
        void queryClient.invalidateQueries({ queryKey: queryKeys.invoices.readiness(selectedZevId) })
        void queryClient.invalidateQueries({ queryKey: queryKeys.invoices.readinessList(selectedZevId) })
        void queryClient.invalidateQueries({ queryKey: queryKeys.invoices.attention(selectedZevId) })
    }, [queryClient, selectedZevId])

    const refreshRelated = useCallback(() => {
        invalidateInvoicesList()
        invalidateCockpit()
    }, [invalidateInvoicesList, invalidateCockpit])
    const { recordPayment, markPaid, paymentPending } = useInvoicePayment(writeScope, () => {
        invalidatePeriodOverview()
        refreshRelated()
    })
    const delivery = useEmailDelivery({ rows, scope, refreshOverview: invalidatePeriodOverview, refreshRelated })

    const showGenerationError = (error: unknown, fallback: string) => {
        const problem = invoiceTariffProblem(error)
        if (problem) {
            setTariffProblem({ ...problem, scope })
        } else {
            setTariffProblem(null)
            const blocker = invoiceNotReplaceablePayload(error)
            pushToast(blocker
                ? t(blocker.reason === 'issued' ? 'pages.invoices.messages.notReplaceableIssued' : 'pages.invoices.messages.notReplaceablePartial', { number: blocker.invoice_number })
                : formatApiError(error, fallback), 'error')
        }
    }

    // ── Single invoice mutations ──────────────────────────────────────────────

    const generateMutation = useMutation({
        mutationFn: generateInvoice,
        onMutate: (variables) => {
            setTariffProblem(null)
            return { scope, queryKey: periodOverviewInvalidationKey, previous: rows.find(row => row.participant_id === variables.participant_id)?.invoice }
        },
        onSuccess: (result, variables, submitted) => {
            void queryClient.invalidateQueries({ queryKey: submitted?.queryKey ?? periodOverviewInvalidationKey })
            if (submitted && !isCurrent(submitted.scope)) return
            setTariffProblem(null)
            const previous = submitted?.previous
            pushToast(previous ? t(`pages.invoices.dataReview.${Number(previous.total_chf) === Number(result.total_chf) ? 'recalculatedUnchanged' : 'recalculatedChanged'}`, {
                number: previous.invoice_number, from: formatChf(Number(previous.total_chf)), to: formatChf(Number(result.total_chf)),
            }) : t('pages.invoices.messages.generated'), 'success')
            invalidateInvoicesList()
            // The invoice is saved; its PDF is queued and arrives later.
            onPdfQueued(new Map([[variables.participant_id, previous?.id ?? null]]))
            invalidateCockpit()
        },
        onError: (error, _variables, submitted) => {
            if (!submitted || isCurrent(submitted.scope)) showGenerationError(error, t('pages.invoices.messages.generateFailed'))
        },
    })

    const pdfMutation = useMutation({
        mutationFn: generateInvoicePdf,
        onSuccess: () => {
            pushToast(t('pages.invoices.messages.pdfGenerated'), 'success')
            invalidatePeriodOverview()
        },
        onError: (error) => pushToast(invoiceErrorText(t, error, t('pages.invoices.messages.generatePdfFailed')), 'error'),
    })

    const approveMutation = useInvoiceApproval(writeScope, id =>
        rows.some(row => row.invoice?.id === id && !isHistoricalDraft(row) && nextInvoiceWorkflowAction(row.invoice) === 'approve'))

    const deleteMutation = useMutation({
        mutationFn: deleteInvoice,
        onSuccess: (_result, invoiceId) => {
            pushToast(t('pages.invoices.messages.deleted'), 'success')
            refreshAfterInvoiceDelete(queryClient, invoiceId)
        },
        onError: (error) => pushToast(formatApiError(error, t('pages.invoices.messages.deleteFailed')), 'error'),
    })

    const emailMutation = useMutation({
        mutationFn: (invoiceId: string) => sendInvoiceEmail(invoiceId),
        onMutate: (invoiceId) => ({
            scope,
            queryKey: periodOverviewInvalidationKey,
            previousLogId: getLatestEmailLog(rows.find(row => row.invoice?.id === invoiceId)?.invoice ?? null)?.id ?? null,
        }),
        onSuccess: (_result, invoiceId, submitted) => {
            void queryClient.invalidateQueries({ queryKey: submitted?.queryKey ?? periodOverviewInvalidationKey })
            if (submitted && !isCurrent(submitted.scope)) return
            pushToast(t('pages.invoices.messages.emailQueued'), 'success')
            delivery.track([{ invoiceId, previousLogId: submitted?.previousLogId ?? null, announce: true }])
            invalidateInvoicesList()
            invalidateCockpit()
        },
        onError: (error) => pushToast(formatApiError(error, t('pages.invoices.messages.sendEmailFailed')), 'error'),
    })

    const markSentMutation = useMutation({
        mutationFn: markInvoiceSent,
        onSuccess: () => {
            pushToast(t('pages.invoices.markedSent'), 'success')
            invalidatePeriodOverview()
            invalidateInvoicesList()
            invalidateCockpit()
        },
        onError: (error) => pushToast(formatApiError(error, t('pages.invoices.messages.markSentFailed')), 'error'),
    })

    // ── Batch mutations ──────────────────────────────────────────────

    // React Query can replace callbacks while offline. Capture the request and refreshes together.
    const batch = {
        scope, isCurrentSession, invalidatePeriodOverview, invalidateCockpit,
        payload: { zev_id: selectedZevId, period_start: period.period_start, period_end: period.period_end },
    }
    type Batch = typeof batch

    function writablePayload(submitted: Batch) {
        assertWritable(submitted.scope)
        if (!submitted.isCurrentSession()) throw new Error(t('common.error'))
        return submitted.payload
    }

    function isCurrentBatch(submitted: Batch) {
        return submitted.isCurrentSession() && isCurrent(submitted.scope)
    }

    function refreshBatch(submitted: Batch) {
        if (!submitted.isCurrentSession()) return
        submitted.invalidatePeriodOverview()
        submitted.invalidateCockpit()
        const keys = queryKeys.invoices
        for (const queryKey of [keys.listsForZev(submitted.payload.zev_id), keys.platformLists(), keys.mine()]) {
            void queryClient.invalidateQueries({ queryKey })
        }
    }

    const batchError = (fallback: string) => (error: unknown, submitted: Batch) => {
        if (isCurrentBatch(submitted)) pushToast(formatApiError(error, fallback), 'error')
    }

    const generationCandidates = rows.filter(row => row.generation_eligibility?.state === 'eligible')
    const replacements = generationCandidates.filter(row => liveInvoice(row)).length
    const missing = generationCandidates.length - replacements

    const generateAllMutation = useMutation({
        mutationFn: (submitted: Batch) => generateInvoicesForZev(writablePayload(submitted)),
        onMutate: (submitted) => {
            if (isCurrentBatch(submitted)) setTariffProblem(null)
            return new Map(generationCandidates.map(row => [row.participant_id, row.invoice?.id ?? null]))
        },
        onSuccess: (_result, submitted, targets) => {
            refreshBatch(submitted)
            if (!isCurrentBatch(submitted)) return
            setTariffProblem(null)
            onPdfQueued(targets)
        },
        onError: (error, submitted) => {
            if (isCurrentBatch(submitted)) showGenerationError(error, t('pages.invoices.batch.generateAllFailed'))
        },
    })

    const approveAllMutation = useMutation({
        mutationFn: (submitted: Batch) => approveAllInvoices(writablePayload(submitted)),
        onSuccess: async (result, submitted) => {
            if (!submitted.isCurrentSession()) return
            const zevId = submitted.payload.zev_id
            await refreshAfterInvoiceApproval(queryClient, zevId, submitted.isCurrentSession)
            if (!submitted.isCurrentSession()) return
            void queryClient.invalidateQueries({ queryKey: queryKeys.invoices.attention(zevId) })
            void queryClient.invalidateQueries({ queryKey: queryKeys.invoices.mine() })
            if (isCurrentBatch(submitted) && !result.blocked?.length) {
                pushToast(t('pages.invoices.batch.approvedAll', { count: result.approved }), 'success')
            }
        },
        onError: batchError(t('pages.invoices.batch.approveAllFailed')),
    })

    const approval = approveAllMutation.variables?.scope === scope ? approveAllMutation.data : undefined
    const blocked = approval?.blocked
    const blockedApprovals = useMemo(() => {
        if (!blocked?.length) return []
        const drafts = new Set(rows.flatMap(({ invoice }) => invoice?.status === 'draft' ? [invoice.invoice_number] : []))
        return blocked.filter(item => drafts.has(item.invoice_number))
    }, [blocked, rows])

    const sendAllMutation = useMutation({
        mutationFn: (submitted: Batch) => sendAllInvoices(writablePayload(submitted)),
        onMutate: () => rows.filter(isSendable)
            .map(row => ({ invoiceId: row.invoice!.id, previousLogId: getLatestEmailLog(row.invoice)?.id ?? null })),
        onSuccess: (result, submitted, targets) => {
            refreshBatch(submitted)
            if (!isCurrentBatch(submitted)) return
            // An invoice left out keeps its log, so waiting for a new one would time out.
            const queuedTargets = targets?.filter(target => result.invoice_ids.includes(target.invoiceId)) ?? []
            if (queuedTargets.length) delivery.track(queuedTargets)
            const msg = result.skipped > 0
                ? t('pages.invoices.batch.sentAllWithSkipped', { queued: result.queued, skipped: result.skipped })
                : t('pages.invoices.batch.sentAll', { n: result.queued })
            pushToast(result.unconfirmed
                ? `${msg} ${t('pages.invoices.batch.sentAllUnconfirmed', { n: result.unconfirmed })}`
                : msg, 'success')
        },
        onError: batchError(t('pages.invoices.batch.sendAllFailed')),
    })

    const generateAllPdfsMutation = useMutation({
        mutationFn: (submitted: Batch) => generateAllPdfs(writablePayload(submitted)),
        onSuccess: (_result, submitted) => {
            if (submitted.isCurrentSession()) submitted.invalidatePeriodOverview()
            if (isCurrentBatch(submitted)) onPdfQueued()
        },
        onError: batchError(t('pages.invoices.batch.generateAllPdfsFailed')),
    })

    const downloadAllPdfsMutation = useMutation({
        mutationFn: (submitted: Batch) => {
            if (!submitted.isCurrentSession()) throw new Error(t('common.error'))
            return downloadAllPdfs(submitted.payload)
        },
        onSuccess: (blob, submitted) => {
            if (submitted.isCurrentSession()) downloadBlob(blob, `invoices-${submitted.payload.period_start}.zip`)
        },
        onError: (error, submitted) => {
            if (submitted.isCurrentSession()) pushToast(formatApiError(error, t('pages.invoices.batch.downloadFailed')), 'error')
        },
    })

    const batchChangesPending = generateAllMutation.isPending || approveAllMutation.isPending || sendAllMutation.isPending
    const anyBatchPending = batchChangesPending || generateAllPdfsMutation.isPending || downloadAllPdfsMutation.isPending

    // Returning to the same period creates a new write scope, but its rows are still busy.
    const targetsPeriod = (submitted: Batch) => submitted.isCurrentSession()
        && submitted.scope.accountId === accountId
        && submitted.scope.selectedZevId === selectedZevId
        && submitted.scope.scopeKey === scope.scopeKey
    const generatingAll = generateAllMutation.isPending && targetsPeriod(generateAllMutation.variables)
    const sendingAll = sendAllMutation.isPending && targetsPeriod(sendAllMutation.variables)

    // Row and batch sends share one lock: either path would queue the same
    // approved invoice again while the other's request or delivery is open.
    const isSending = (invoiceId: string) => delivery.isTracking(invoiceId)
        || (emailMutation.isPending && emailMutation.variables === invoiceId)
        || (sendingAll && rows.some(row => row.invoice?.id === invoiceId && isSendable(row)))
    const rowSendLocked = (invoiceId: string) => emailMutation.isPending || sendAllMutation.isPending || isSending(invoiceId)

    const getRowWork = (row: InvoicePeriodParticipantRow): InvoiceRowWork => ({
        generating: (generateMutation.isPending && generateMutation.variables?.participant_id === row.participant_id)
            || (generatingAll && row.generation_eligibility?.state === 'eligible')
            || pendingGeneration.has(row.participant_id),
        pdfPending: !!row.invoice && pdfMutation.isPending && pdfMutation.variables === row.invoice.id,
        sending: !!row.invoice && isSending(row.invoice.id),
    })
    const rowCounts = invoiceRowCounts(rows, getRowWork)
    const { invoices: invoiceCount } = rowCounts
    const draftCount = rows.filter(({ invoice }) => invoice?.status === 'draft' && isAllowed(invoice, 'approve')).length
    const sendableCount = rows.filter(isSendable).length
    const generationPending = generateMutation.isPending || pendingGeneration.size > 0
    const generateLabel = t('pages.invoices.batch.generateAllCount', { count: missing })
    const batchLabel = replacements
        ? t('pages.invoices.batch.generateAndReplace', { generate: generateLabel, count: replacements })
        : generateLabel

    const workflowActions: Array<ActionMenuItem & { recommendedLabel: string }> = [
        ...(canGenerate && missing > 0 ? [{
            key: 'generate-all',
            label: batchLabel,
            recommendedLabel: batchLabel,
            icon: <FontAwesomeIcon icon={faFileInvoice} fixedWidth />,
            onClick: () => generateAllMutation.mutate(batch),
            disabled: anyBatchPending || generationPending,
        }] : []),
        ...(draftCount > 0 && !rows.some(isHistoricalDraft) ? [{
            key: 'approve-all',
            label: `${t('pages.invoices.batch.approveAll')} (${draftCount})`,
            recommendedLabel: t('pages.invoices.batch.approveAllCount', { count: draftCount }),
            icon: <FontAwesomeIcon icon={faCheckDouble} fixedWidth />,
            onClick: () => approveAllMutation.mutate(batch),
            disabled: anyBatchPending || generationPending,
        }] : []),
        ...(sendableCount > 0 ? [{
            key: 'send-all',
            label: `${t('pages.invoices.batch.sendAll')} (${sendableCount})`,
            recommendedLabel: t('pages.invoices.batch.sendAllCount', { count: sendableCount }),
            icon: <FontAwesomeIcon icon={faPaperPlane} fixedWidth />,
            onClick: () => sendAllMutation.mutate(batch),
            disabled: anyBatchPending || emailMutation.isPending || delivery.anyTracking,
        }] : []),
    ]
    const nextAction = workflowActions[0]
    const recommendedBatchAction = nextAction ? { ...nextAction, label: nextAction.recommendedLabel } : null
    const batchMenuItems: ActionMenuItem[] = [
        ...workflowActions,
        ...(invoiceCount > 0 ? [{
            key: 'generate-all-pdfs',
            label: `${t('pages.invoices.batch.generateAllPdfs')} (${invoiceCount})`,
            icon: <FontAwesomeIcon icon={faFilePdf} fixedWidth />,
            onClick: () => generateAllPdfsMutation.mutate(batch),
            disabled: anyBatchPending,
        }] : []),
    ]

    // ── Row action helpers ──────────────────────────────────────────────

    // Detail destinations keep the return period: the detail page's Back
    // button restores the exact viewed period from this state.
    function detailDestination(invoiceId: string) {
        return {
            pathname: `/billing/invoices/${invoiceId}`,
            state: {
                from: '/billing/invoices',
                period_start: period.period_start,
                period_end: period.period_end,
            },
        }
    }

    function getWorkflowRowAction(row: InvoicePeriodParticipantRow): ActionMenuItem | null {
        const invoice = row.invoice
        const nextAction = invoice ? nextInvoiceWorkflowAction(invoice) : null

        if (!invoice || invoice.status === 'cancelled') {
            if (invoice?.participant_anonymized_at) return null
            const eligibility = row.generation_eligibility
            if (eligibility?.state === 'blocked' && eligibility.invoice_id) {
                const destination = detailDestination(eligibility.invoice_id)
                return {
                    key: 'review-conflict',
                    label: t('pages.invoices.reviewConflict'),
                    icon: <FontAwesomeIcon icon={faTriangleExclamation} fixedWidth />,
                    onClick: () => navigate(destination.pathname, { state: destination.state }),
                }
            }
            // A covered row names its invoice as a link in the progress column.
            if (eligibility?.state !== 'eligible') {
                return null
            }
            return {
                key: 'generate',
                label: invoice ? t('pages.invoices.generateAgain') : t('pages.invoices.generateInvoice'),
                icon: <FontAwesomeIcon icon={faFileInvoice} fixedWidth />,
                onClick: () =>
                    generateMutation.mutate({
                        participant_id: row.participant_id,
                        period_start: period.period_start,
                        period_end: period.period_end,
                    }),
                disabled: generateMutation.isPending || generateAllMutation.isPending || !!getRowWork(row).generating,
            }
        }

        if (nextAction === 'approve') {
            return {
                key: 'approve',
                label: t('pages.invoices.approve'),
                icon: <FontAwesomeIcon icon={faCheck} fixedWidth />,
                onClick: () => approveMutation.mutate(invoice.id),
                disabled: approveMutation.isPending || !!getRowWork(row).generating,
            }
        }

        if (nextAction === 'send-email' && isDeliveryUnknown(invoice) && !isSending(invoice.id)) {
            // The invoice page explains the choice between sending again and marking as sent.
            const destination = detailDestination(invoice.id)
            return {
                key: 'review-delivery',
                label: t('pages.overview.cards.reviewDelivery'),
                icon: <FontAwesomeIcon icon={faTriangleExclamation} fixedWidth />,
                onClick: () => navigate(destination.pathname, { state: destination.state }),
            }
        }

        if (nextAction === 'send-email') {
            return {
                key: 'send-email',
                label: isSending(invoice.id) ? t('pages.invoices.sending') : t('pages.invoices.sendEmail'),
                icon: <FontAwesomeIcon icon={faEnvelope} fixedWidth />,
                onClick: () => emailMutation.mutate(invoice.id),
                disabled: rowSendLocked(invoice.id),
            }
        }

        if (nextAction === 'mark-paid') {
            return {
                key: 'mark-paid',
                label: isPartlyPaid(invoice)
                    ? t('pages.invoices.markRestPaid')
                    : t('pages.invoices.markPaid'),
                icon: <FontAwesomeIcon icon={faMoneyBillWave} fixedWidth />,
                onClick: () => markPaid(invoice.id),
                disabled: paymentPending,
            }
        }

        return null
    }

    function getPrimaryRowAction(row: InvoicePeriodParticipantRow): ActionMenuItem | null {
        const correction = row.invoice?.needs_data_review
        if (!row.invoice || (!correction && !isHistoricalDraft(row))) return getWorkflowRowAction(row)
        const destination = detailDestination(row.invoice.id)
        return {
            key: correction ? 'review-corrections' : 'review-draft',
            label: t(correction ? 'pages.invoices.dataReview.review' : 'pages.invoices.reviewDraft'),
            onClick: () => navigate(destination.pathname, { state: destination.state }),
        }
    }

    function getRowMenuItems(row: InvoicePeriodParticipantRow): ActionMenuItem[] {
        const invoice = row.invoice
        if (!invoice) {
            return []
        }

        const items: ActionMenuItem[] = []
        if (invoice.needs_data_review && !isHistoricalDraft(row)) {
            const workflowAction = getWorkflowRowAction(row)
            // The corrections open the same page and come first there.
            if (workflowAction && workflowAction.key !== 'review-delivery') items.push({ ...workflowAction, section: t('pages.invoices.menuSections.invoice') })
        }

        // Cancelled rows already offer generation or conflict review as primary.
        if (invoice.status === 'draft' && !invoice.participant_anonymized_at) {
            const eligibility = row.generation_eligibility
            const destination =
                eligibility && eligibility.state !== 'eligible' ? eligibility.invoice_id : null
            if (destination && (eligibility?.state === 'blocked' || eligibility?.state === 'covered')) {
                const detail = detailDestination(destination)
                items.push({
                    key: 'review-conflict',
                    label: t(
                        eligibility?.state === 'blocked'
                            ? 'pages.invoices.reviewConflict'
                            : 'pages.invoices.viewCoveringInvoice',
                    ),
                    icon: <FontAwesomeIcon icon={faTriangleExclamation} fixedWidth />,
                    section: t('pages.invoices.menuSections.invoice'),
                    onClick: () => navigate(detail.pathname, { state: detail.state }),
                })
            } else if (eligibility?.state === 'eligible') {
                items.push({
                    key: 'generate-again',
                    label: t('pages.invoices.regenerateInvoice'),
                    icon: <FontAwesomeIcon icon={faRotate} fixedWidth />,
                    section: t('pages.invoices.menuSections.invoice'),
                    onClick: () =>
                        generateMutation.mutate({
                            participant_id: row.participant_id,
                            period_start: period.period_start,
                            period_end: period.period_end,
                        }),
                    disabled: generateMutation.isPending || generateAllMutation.isPending || !!getRowWork(row).generating,
                })
            }
        }

        if (isAllowed(invoice, 'mark_sent')) {
            items.push({
                key: 'mark-sent',
                label: t('pages.invoices.markSent'),
                icon: <FontAwesomeIcon icon={faPaperPlane} fixedWidth />,
                section: t('pages.invoices.menuSections.invoice'),
                onClick: () => markSentMutation.mutate(invoice.id),
                disabled: markSentMutation.isPending,
            })
        }

        if (isAllowed(invoice, 'record_payment')) {
            items.push({
                key: 'record-payment',
                label: t('pages.invoiceDetail.payments.record'),
                icon: <FontAwesomeIcon icon={faPlus} fixedWidth />,
                section: t('pages.invoices.menuSections.invoice'),
                onClick: () => onRecordPaymentClick(invoice.id),
                disabled: paymentPending,
            })
        }

        if (isAllowed(invoice, 'delete')) {
            items.push({
                key: 'delete',
                label: t('pages.invoices.deleteInvoice'),
                icon: <FontAwesomeIcon icon={faTrash} fixedWidth />,
                section: t('pages.invoices.menuSections.invoice'),
                onClick: () => onDeleteClick(invoice.id),
                disabled: deleteMutation.isPending || !!getRowWork(row).generating,
                danger: true,
            })
        }

        if (invoice.pdf_url) {
            items.push({
                key: 'open-pdf',
                label: t('common.openPdf'),
                icon: <FontAwesomeIcon icon={faFilePdf} fixedWidth />,
                section: t('pages.invoices.menuSections.pdf'),
                onClick: () => void openInvoicePdf(invoice.id),
            })
        }

        items.push({
            key: invoice.pdf_url ? 'regenerate-pdf' : 'generate-pdf',
            label: invoice.pdf_url ? t('pages.invoices.regeneratePdf') : t('pages.invoices.generatePdf'),
            icon: <FontAwesomeIcon icon={faFilePdf} fixedWidth />,
            section: t('pages.invoices.menuSections.pdf'),
            onClick: () => pdfMutation.mutate(invoice.id),
            disabled: pdfMutation.isPending,
        })

        if (invoice.status === 'sent' && isAllowed(invoice, 'send_email')) {
            items.push({
                key: 'resend-email',
                label: t('pages.invoices.resendEmail'),
                icon: <FontAwesomeIcon icon={faEnvelope} fixedWidth />,
                section: t('pages.invoices.menuSections.email'),
                onClick: () => emailMutation.mutate(invoice.id),
                disabled: rowSendLocked(invoice.id),
            })
        }

        if (invoice.email_logs?.length) {
            items.push({
                key: 'email-history',
                label: t('pages.invoices.emailLogs.viewHistory'),
                icon: <FontAwesomeIcon icon={faEnvelope} fixedWidth />,
                section: t('pages.invoices.menuSections.email'),
                onClick: () => onEmailHistory(invoice.id),
            })
        }

        return items
    }

    return {
        tariffProblem: tariffProblem?.scope === scope ? formatInvoiceTariffProblem(tariffProblem, t, settings) : null,
        generateMutation,
        pdfMutation,
        deleteMutation,
        emailMutation,
        markSentMutation,
        recordPayment,
        paymentPending,
        generateAllMutation,
        approveAllMutation,
        blockedApprovals,
        approvedCount: approval?.approved ?? 0,
        sendAllMutation,
        generateAllPdfsMutation,
        downloadPdfs: () => downloadAllPdfsMutation.mutate(batch),
        anyBatchPending,
        // These operations can change the exported lines or status. PDF work cannot.
        invoiceChangesPending: batchChangesPending || generateMutation.isPending || deleteMutation.isPending
            || approveMutation.isPending || paymentPending || markSentMutation.isPending
            || emailMutation.isPending || delivery.anyTracking,
        rowCounts,
        recommendedBatchAction,
        batchMenuItems,
        getRowWork,
        getPrimaryRowAction,
        getRowMenuItems,
    }
}
