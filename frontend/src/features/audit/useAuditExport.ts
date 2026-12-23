import { useLayoutEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { fetchAuditExport } from '../../lib/api/audit'
import { requestFailureMessage } from '../../lib/api/errors'
import { downloadBlob } from '../../lib/downloadBlob'
import type { AuditEventFilters } from '../../types/api'

export function useAuditExport(filters: Omit<AuditEventFilters, 'page'>, cancellationKey: string, enabled: boolean) {
    const { t } = useTranslation()
    const request = useRef<AbortController | null>(null)
    const [busy, setBusy] = useState(false)
    const [error, setError] = useState('')

    // Never deliver an earlier account, community or filter selection's file.
    useLayoutEffect(() => {
        setBusy(false)
        setError('')
        return () => {
            request.current?.abort()
            request.current = null
        }
    }, [cancellationKey])

    async function download() {
        if (!enabled || request.current) return
        const controller = new AbortController()
        request.current = controller
        setBusy(true)
        setError('')
        try {
            const { events, filename } = await fetchAuditExport(filters, controller.signal)
            if (controller.signal.aborted) return
            if (!Array.isArray(events)) {
                setError(t('pages.auditLogs.exportError'))
                return
            }
            if (events.length === 0) {
                setError(t('pages.auditLogs.empty'))
                return
            }
            downloadBlob(new Blob([JSON.stringify(events)], { type: 'application/json' }), filename)
        } catch (failure) {
            if (!controller.signal.aborted) {
                setError(requestFailureMessage(failure, t) ?? t('pages.auditLogs.exportError'))
            }
        } finally {
            if (!controller.signal.aborted) {
                request.current = null
                setBusy(false)
            }
        }
    }

    return { disabled: !enabled || busy, busy, error, download }
}
