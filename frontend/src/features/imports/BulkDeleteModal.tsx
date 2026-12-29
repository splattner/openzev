import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faArrowLeft, faTrash, faXmark } from '@fortawesome/free-solid-svg-icons'
import { useTranslation } from 'react-i18next'
import { useEffect, useId, useRef, type RefObject } from 'react'
import { CivilDateInput } from '../../components/CivilDateInput'
import { Disclosure } from '../../components/Disclosure'
import { FormModal } from '../../components/FormModal'
import { Notice } from '../../components/Notice'
import { formatDateTime, formatShortDate, useAppSettings } from '../../lib/appSettings'
import type { ImportLog } from '../../types/api'
import { FormModalCancelButton } from '../../components/FormModalFooter'

export type BulkDeleteMode = 'period' | 'all'

interface BulkDeleteModalProps {
    open: boolean
    mode: BulkDeleteMode
    dateFrom: string
    dateTo: string
    armed: boolean
    visibleCount: number
    matchingLogs: ImportLog[]
    /** In-scope logs with rows_overwritten > 0: the server rejects the whole
     * selection while any of these is included. */
    protectedCount: number
    /** Preformatted "filename — datetime" labels identifying the blockers. */
    protectedExamples: string[]
    pending: boolean
    refreshing: boolean
    refreshFailed: boolean
    onRetry: () => void
    error: string | null
    zevName: string
    onClose: () => void
    navigationBypassRef?: RefObject<boolean>
    onModeChange: (mode: BulkDeleteMode) => void
    onDateFromChange: (value: string) => void
    onDateToChange: (value: string) => void
    onReview: () => void
    onBack: () => void
    onConfirm: () => void
}

function MatchingImports({ logs }: { logs: ImportLog[] }) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    if (logs.length === 1) {
        return <p className="muted m-0" style={{ overflowWrap: 'anywhere' }}>{logs[0].filename || '-'} — {formatDateTime(logs[0].created_at, settings)}</p>
    }
    return (
        <ul
            className="muted"
            tabIndex={0}
            aria-label={t('pages.imports.delete.matchingImports')}
            style={{ overflowWrap: 'anywhere', maxHeight: '12rem', overflowY: 'auto' }}
        >
            {logs.map((log, index) => (
                <li key={`${log.id}-${index}`}>{log.filename || '-'} — {formatDateTime(log.created_at, settings)}</li>
            ))}
        </ul>
    )
}

export function BulkDeleteModal(props: BulkDeleteModalProps) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const { open, mode, dateFrom, dateTo, armed, visibleCount, protectedCount, protectedExamples, pending, zevName } = props
    const formattedDateFrom = formatShortDate(dateFrom, settings)
    const formattedDateTo = formatShortDate(dateTo, settings)
    const dateErrorId = useId()
    const step = useRef<HTMLDivElement>(null)
    useEffect(() => {
        // Changing steps removes the button that owned focus, including after a stale review.
        if (document.activeElement === document.body) step.current?.focus()
    }, [armed])
    const blocked = protectedCount > 0
    const reversed = mode === 'period' && !!dateFrom && !!dateTo && dateTo < dateFrom
    const noMatches = visibleCount === 0 && (mode === 'all' || (!!dateFrom && !!dateTo && dateFrom <= dateTo))
    const deleteDisabled = pending || blocked || noMatches || reversed || props.refreshing || props.refreshFailed
    const selection = visibleCount > 0 && !pending && !blocked && (
        visibleCount === 1
            ? <MatchingImports logs={props.matchingLogs} />
            : <Disclosure summary={t('pages.imports.delete.matchingImports')} lazy>
                <MatchingImports logs={props.matchingLogs} />
            </Disclosure>
    )

    return (
        <FormModal isOpen={open} title={t('pages.imports.delete.bulkModalTitle')} onClose={props.onClose} saving={pending} navigationBypassRef={props.navigationBypassRef}>
            <div ref={step} tabIndex={-1} className="page-stack plain-feedback" style={{ gap: '1rem' }}>
                {props.error && <Notice tone="error">{props.error}</Notice>}
                {props.refreshFailed && !pending && (
                    <Notice tone="warning" onRetry={props.onRetry} isRetrying={props.refreshing}>
                        {t('common.refreshError')}
                    </Notice>
                )}
                {!blocked && !props.error && <p className="muted m-0">{t('pages.imports.delete.overwriteProtected')}</p>}
                {!armed ? (
                    <>
                        <p className="muted m-0">
                            {t('pages.imports.delete.bulkDescription', { zevName })}
                        </p>

                        <label>
                            <span>{t('pages.imports.delete.modeLabel')}</span>
                            <select disabled={pending} value={mode} onChange={(event) => props.onModeChange(event.target.value as BulkDeleteMode)}>
                                <option value="period">{t('pages.imports.delete.modePeriod')}</option>
                                <option value="all">{t('pages.imports.delete.modeAll')}</option>
                            </select>
                        </label>

                        {mode === 'period' && (
                            <>
                                <div className="inline-form grid grid-2">
                                    <label>
                                        <span>{t('pages.imports.delete.dateFrom')}</span>
                                        <CivilDateInput disabled={pending} value={dateFrom} onChange={(value) => props.onDateFromChange(value ?? '')} />
                                    </label>
                                    <label>
                                        <span>{t('pages.imports.delete.dateTo')}</span>
                                        <CivilDateInput
                                            disabled={pending}
                                            value={dateTo}
                                            onChange={(value) => props.onDateToChange(value ?? '')}
                                            error={reversed ? t('pages.imports.messages.deleteDateOrder') : undefined}
                                            errorId={reversed ? dateErrorId : undefined}
                                        />
                                    </label>
                                </div>
                                <p className="muted m-0">
                                    {t('pages.imports.delete.utcNote')}
                                </p>
                            </>
                        )}

                        <p className="muted m-0">
                            {t('pages.imports.delete.visibleImpact', { count: visibleCount })}
                        </p>
                        {selection}

                        {blocked && (
                            <div>
                                <p className="muted" style={{ margin: '0 0 0.5rem' }}>
                                    {t('pages.imports.delete.blockedNotice', { count: protectedCount })}
                                </p>
                                {protectedExamples.length === 1 ? (
                                    <p className="muted m-0">{protectedExamples[0]}</p>
                                ) : (
                                    <ul className="muted">
                                        {protectedExamples.map((label, index) => <li key={index}>{label}</li>)}
                                    </ul>
                                )}
                                {protectedCount > protectedExamples.length && (
                                    <p className="muted m-0">
                                        {t('pages.imports.delete.blockedMore', { count: protectedCount - protectedExamples.length })}
                                    </p>
                                )}
                            </div>
                        )}

                        <div className="actions-row actions-row-end">
                            <FormModalCancelButton onCancel={props.onClose} icon={<FontAwesomeIcon icon={faXmark} fixedWidth />} />
                            <button className="button button-danger" type="button" onClick={props.onReview} disabled={deleteDisabled}>
                                <FontAwesomeIcon icon={faTrash} fixedWidth />
                                {t('pages.imports.delete.reviewAction')}
                            </button>
                        </div>
                    </>
                ) : (
                    <>
                        <p className="m-0">
                            {mode === 'period'
                                ? t('pages.imports.delete.bulkPeriodMessage', { from: formattedDateFrom, to: formattedDateTo, zevName })
                                : t('pages.imports.delete.bulkAllMessage', { zevName })}
                        </p>
                        <p className="muted m-0">
                            {t('pages.imports.delete.visibleImpact', { count: visibleCount })}{' '}
                            {t('pages.imports.delete.readingImpactUnknown')}
                        </p>
                        {selection}
                        {blocked && (
                            <p className="muted m-0">
                                {t('pages.imports.delete.blockedNotice', { count: protectedCount })}
                            </p>
                        )}

                        <div className="actions-row actions-row-end">
                            <button className="button button-secondary" type="button" onClick={props.onBack} disabled={pending}>
                                <FontAwesomeIcon icon={faArrowLeft} fixedWidth />
                                {t('pages.imports.wizard.back')}
                            </button>
                            <button className="button button-danger" type="button" onClick={props.onConfirm} disabled={deleteDisabled}>
                                <FontAwesomeIcon icon={faTrash} fixedWidth />
                                {t(pending ? 'common.processing' : 'pages.imports.delete.confirmAction')}
                            </button>
                        </div>
                    </>
                )}
            </div>
        </FormModal>
    )
}
