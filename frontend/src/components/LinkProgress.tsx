import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'

/** A pending exchange may already have spent the link. Do not replay it. */
export function LinkProgress({ label }: { label: string }) {
    const { t } = useTranslation()
    const [slow, setSlow] = useState(false)
    useEffect(() => {
        const timer = window.setTimeout(() => setSlow(true), 10_000)
        return () => window.clearTimeout(timer)
    }, [])
    return <p className="muted" role="status">{label}{slow && ` ${t('auth.linkDelay')}`}</p>
}
