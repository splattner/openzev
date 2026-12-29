import { useLayoutEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { downloadAncillaryCosts } from '../../lib/api/invoices'
import { useAuth } from '../../lib/auth'
import { downloadBlob } from '../../lib/downloadBlob'
import type { AncillaryCostsParams } from '../../types/api'

export function useAncillaryCostsDownload(params: AncillaryCostsParams) {
    const { t } = useTranslation()
    const { user, isCurrentSession } = useAuth()
    const range = params.year !== undefined
        ? `${params.year}-01-01-${params.year}-12-31`
        : `${params.period_start}-${params.period_end}`
    const [state, setState] = useState<'ready' | 'busy' | 'failed'>('ready')
    const request = useRef<AbortController | null>(null)
    // Changing the report scope invalidates both the result and its feedback.
    useLayoutEffect(() => {
        setState('ready')
        return () => request.current?.abort()
    }, [user?.id, params.zev_id, range])

    async function download() {
        const controller = new AbortController()
        request.current = controller
        setState('busy')
        try {
            const blob = await downloadAncillaryCosts(params, controller.signal)
            if (controller.signal.aborted || !isCurrentSession()) return
            downloadBlob(blob, `ancillary-costs-${range}-${params.zev_id}.xlsx`)
            setState('ready')
        } catch {
            if (!controller.signal.aborted && isCurrentSession()) setState('failed')
        }
    }

    const busy = state === 'busy'
    const error = state === 'failed' ? t('pages.reports.ancillary.error') : null
    return { busy, error, download }
}
