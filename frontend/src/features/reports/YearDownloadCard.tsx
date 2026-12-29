import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Notice } from '../../components/Notice'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faDownload } from '@fortawesome/free-solid-svg-icons'

export type YearDownloadCardProps = {
    id?: string
    titleKey: string
    descriptionKey: string
    busy: boolean
    error: string | null
    onDownload: () => void
    actionLabelKey?: string
    children?: ReactNode
}

export function YearDownloadCard({
    id,
    titleKey,
    descriptionKey,
    busy,
    error,
    onDownload,
    actionLabelKey,
    children,
}: YearDownloadCardProps) {
    const { t } = useTranslation()

    return (
        <section className="card" id={id} tabIndex={id ? -1 : undefined}>
            <h3 className="mt-0">{t(titleKey)}</h3>
            <p className="muted mb-1">{t(descriptionKey)}</p>
            {children}
            <div className="actions-row">
                <button
                    type="button"
                    className="button button-primary"
                    disabled={busy}
                    onClick={onDownload}
                >
                    <FontAwesomeIcon icon={faDownload} fixedWidth />
                    {busy ? t('pages.reports.downloading') : t(actionLabelKey ?? 'pages.reports.download')}
                </button>
            </div>
            {error && (
                <div className="mt-05">
                    <Notice tone="error">{error}</Notice>
                </div>
            )}
        </section>
    )
}
