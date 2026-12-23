import { useCallback, useState } from 'react'

import { liveInvoice } from './invoiceRowState'
import type { InvoicePeriodParticipantRow } from '../../types/api'

/** Track accepted generation until invoices exist, then follow PDF status.
 * Failed PDFs are terminal; the deadline bounds jobs that never settle. */

export const PDF_WATCH_MS = 90_000

export const PDF_POLL_MS = 2_500

/** Participant ID → invoice ID before generation, or null for a new invoice. */
export type GenerationTargets = ReadonlyMap<string, string | null>
export type PdfWatch = { startedAt: number; until: number; targets?: GenerationTargets } | null

/** Failed/missing PDFs are not pending renders. */
export function countPendingPdfs(rows: InvoicePeriodParticipantRow[], generating?: ReadonlySet<string>): number {
    return rows.filter((row) => row.invoice?.pdf_status === 'pending' && !generating?.has(row.participant_id)).length
}

/** An existing draft only finishes generation when its replacement arrives. */
export function pendingInvoiceWork(rows: InvoicePeriodParticipantRow[], watch: PdfWatch) {
    const pendingGeneration = new Set(watch?.targets?.keys())
    if (watch?.targets) {
        for (const row of rows) {
            const invoice = liveInvoice(row)
            if (invoice && invoice.id !== watch.targets.get(row.participant_id)) pendingGeneration.delete(row.participant_id)
        }
    }
    return { pendingGeneration, count: pendingGeneration.size + countPendingPdfs(rows, pendingGeneration) }
}

export function usePdfWatch() {
    const [pdfWatch, setPdfWatch] = useState<PdfWatch>(null)
    const [watchTimeout, setWatchTimeout] = useState<{ generationPending: boolean } | null>(null)

    const startPdfWatch = useCallback((targets?: GenerationTargets) => {
        const now = Date.now()
        setWatchTimeout(null)
        setPdfWatch(current => {
            const active = current && current.until > now ? current.targets : undefined
            return {
                startedAt: now, until: now + PDF_WATCH_MS,
                targets: new Map([...(active ?? []), ...(targets ?? [])]),
            }
        })
    }, [])

    /** Completion or a scope change: nothing left to report. */
    const stopPdfWatch = useCallback(() => {
        setPdfWatch(null)
        setWatchTimeout(null)
    }, [])

    /** Release the rows. Only unfinished generation requires a fresh snapshot for CSV. */
    const expirePdfWatch = useCallback((generationPending: boolean) => {
        setPdfWatch(null)
        setWatchTimeout({ generationPending })
    }, [])

    // A late refresh must not dismiss a newer timeout.
    const dismissTimeout = () => setWatchTimeout(current => current === watchTimeout ? null : current)

    return { pdfWatch, watchTimeout, startPdfWatch, stopPdfWatch, expirePdfWatch, dismissTimeout }
}

/** Allow an initial refresh before treating a zero pending count as settled. */
export function pdfWatchIsFinished(watch: NonNullable<PdfWatch>, pendingCount: number, now: number): boolean {
    if (now >= watch.until) return true
    return pendingCount === 0 && now - watch.startedAt > PDF_POLL_MS
}

/** Overview refetch interval for the watch, read from the query's latest rows. */
export function pdfWatchRefetchInterval(watch: PdfWatch, rows: InvoicePeriodParticipantRow[]): number | false {
    return watch && !pdfWatchIsFinished(watch, pendingInvoiceWork(rows, watch).count, Date.now()) ? PDF_POLL_MS : false
}
