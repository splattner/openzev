import { faDownload } from '@fortawesome/free-solid-svg-icons'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Disclosure } from '../../components/Disclosure'
import { FormModal } from '../../components/FormModal'
import { FormModalFooter } from '../../components/FormModalFooter'
import { Notice } from '../../components/Notice'
import { requestFailureMessage } from '../../lib/api/errors'
import { invalidateParticipantWrite } from '../../lib/api/invalidateParticipantWrite'
import { queryKeys } from '../../lib/api/queryKeys'
import { confirmParticipantCsv, previewParticipantCsv } from '../../lib/api/zev'
import { formatShortDate, useAppSettings } from '../../lib/appSettings'
import { downloadBlob } from '../../lib/downloadBlob'
import { markListForRefresh } from '../../lib/useManagementList'
import type { AppSettings, ParticipantCsvPreview, ParticipantCsvResult, Zev } from '../../types/api'
import './ParticipantImportModal.css'

const columns = [
    'kind', 'title', 'first_name', 'last_name', 'organisation_name', 'name_addition',
    'email', 'phone', 'address_line1', 'address_line2', 'postal_code', 'city', 'valid_from', 'valid_to', 'notes',
]

function downloadExample() {
    const examples = [
        columns,
        ['person', 'dr', 'Elena', 'Müller', '', '', 'elena@example.org', '044 000 00 01', 'Seestrasse 1', '', '8002', 'Zürich', '2026-01-01', '', ''],
        ['organisation', '', 'Luca', 'Rossi', '"Soleil; SA"', '', 'soleil@example.org', '', 'Via Roma 2', '', '6900', 'Lugano', '01.02.2026', '31.12.2026', ''],
    ]
    const csv = '\uFEFF' + examples.map(row => row.join(';')).join('\r\n') + '\r\n'
    downloadBlob(new Blob([csv], { type: 'text/csv;charset=utf-8' }), 'participants.csv')
}

function rowName({ kind, organisation_name, first_name, last_name }: Record<string, string>) {
    const contact = [first_name, last_name].filter(Boolean).join(' ')
    return (kind === 'organisation' && organisation_name) || contact
}

function displayValues(row: ParticipantCsvPreview['rows'][number], settings: AppSettings) {
    // A row with surplus cells hasn't been validated or normalized.
    if (row.issues.some(issue => issue.code === 'width')) return row.values
    const values = { ...row.values }
    for (const field of ['valid_from', 'valid_to']) {
        // Preserve invalid input. Date parsing can roll 31 February into March.
        if (values[field] && !row.issues.some(issue => issue.field === field && issue.code === 'date')) {
            values[field] = formatShortDate(values[field], settings)
        }
    }
    return values
}

function PreviewRows({ rows }: Pick<ParticipantCsvPreview, 'rows'>) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const invalid = rows.filter(row => row.issues.length)
    const valid = rows.filter(row => !row.issues.length)
    return (
        <>
            {invalid.length > 0 ? (
                <Notice tone="error">{t('pages.participants.csv.invalid', { invalid: invalid.length, total: rows.length })}</Notice>
            ) : (
                <strong role="status">{t('pages.participants.csv.ready', { total: rows.length })}</strong>
            )}
            <ul className="participant-csv-rows">
                {[...invalid, ...valid].map(row => {
                    const { line, issues } = row
                    const values = displayValues(row, settings)
                    return <li key={line}>
                        <Disclosure summary={
                            <span>
                                <span className="muted">{t('pages.participants.csv.line', { line })}</span>
                                {rowName(values) && <>{' · '}<strong>{rowName(values)}</strong></>}
                                <span className="participant-csv-summary">
                                    {values.email}
                                    <span>{[values.valid_from, values.valid_to].filter(Boolean).join(' – ')}</span>
                                </span>
                            </span>
                        }>
                            <dl>
                                {Object.entries(values).filter(([, value]) => value).map(([field, value]) => (
                                    <div key={field}><dt>{field}</dt><dd>{value}</dd></div>
                                ))}
                            </dl>
                        </Disclosure>
                        {issues.map(issue => (
                            <div key={issue.field} className="participant-csv-error">
                                {issue.field && <strong>{issue.field} · </strong>}
                                {t(`pages.participants.csv.errors.${issue.code}`, { limit: issue.limit, line: issue.other_line })}
                            </div>
                        ))}
                    </li>
                })}
            </ul>
        </>
    )
}

type Props = {
    zev: Pick<Zev, 'id' | 'name'>
    isCurrent: () => boolean
    sessionActive: () => boolean
    onClose: () => void
}

export function ParticipantImportModal({ zev, isCurrent, sessionActive, onClose }: Props) {
    const { t } = useTranslation()
    const client = useQueryClient()
    const [file, setFile] = useState<File>()
    const [preview, setPreview] = useState<ParticipantCsvPreview>()
    const [result, setResult] = useState<ParticipantCsvResult>()
    const [error, setError] = useState('')
    const [confirmed, setConfirmed] = useState(false)
    const [busy, setBusy] = useState(false)
    const submitting = useRef(false)
    const canSubmit = !!file && (!preview || (!!preview.token && confirmed))

    function choose(upload?: File) {
        setConfirmed(false)
        setPreview(undefined)
        const oversized = upload && upload.size > 256 * 1024
        setError(oversized ? t('pages.participants.csv.errors.size') : '')
        setFile(oversized ? undefined : upload)
    }

    async function submit() {
        if (!file || !canSubmit || submitting.current || !isCurrent()) return
        submitting.current = true
        setBusy(true)
        setError('')
        try {
            if (preview?.token) {
                const summary = await confirmParticipantCsv(zev.id, file, preview.token)
                if (sessionActive()) markListForRefresh(client, queryKeys.zev.participants(zev.id))
                if (isCurrent()) setResult(summary)
            } else {
                const next = await previewParticipantCsv(zev.id, file)
                if (isCurrent()) setPreview(next)
            }
        } catch (err) {
            if (!isCurrent()) return
            const status = axios.isAxiosError(err) ? err.response?.status : undefined
            // Without a clear answer the import may still have committed.
            const unconfirmed = preview?.token && (!status || status >= 500)
            setError(status === 413 ? t('pages.participants.csv.errors.size')
                : unconfirmed ? t('pages.participants.csv.unconfirmed')
                    : requestFailureMessage(err, t) ?? t('pages.participants.csv.failed'))
            setPreview(undefined)
            setConfirmed(false)
        } finally {
            // A lost confirmation response may still have committed in the original community.
            if (preview?.token && sessionActive()) {
                invalidateParticipantWrite(client, zev.id)
                void client.invalidateQueries({ queryKey: queryKeys.auth.users() })
                void client.invalidateQueries({ queryKey: queryKeys.admin.auditEvents() })
            }
            submitting.current = false
            setBusy(false)
        }
    }

    return (
        <FormModal isOpen title={t('pages.participants.csv.action')} size="md" onClose={onClose} dirty={!!file && !result} saving={busy}>
            {result ? (
                <>
                    <p role="status">{t('pages.participants.csv.success', { total: result.created, community: zev.name })}</p>
                    <div className="dialog-actions">
                        <button type="button" className="button button-primary" onClick={onClose}>{t('common.close')}</button>
                    </div>
                </>
            ) : (
                <form className="participant-csv" onSubmit={event => { event.preventDefault(); void submit() }}>
                    <p className="m-0">{t('pages.participants.csv.intro', { community: zev.name })}</p>
                    <div>
                        <button type="button" className="button button-secondary button-compact" onClick={downloadExample}>
                            <FontAwesomeIcon icon={faDownload} fixedWidth />
                            {t('pages.participants.csv.example')}
                        </button>
                    </div>
                    <Disclosure summary={t('pages.participants.csv.columns')}>
                        <p>{t('pages.participants.csv.required')}</p>
                        <p>{t('pages.participants.csv.formats')}</p>
                        <code>{columns.join(' · ')}</code>
                    </Disclosure>
                    <label>
                        <span>{t('pages.participants.csv.file')}</span>
                        <input type="file" accept=".csv,.tsv,text/csv,text/tab-separated-values" disabled={busy}
                            onClick={event => {
                                // Let the same file name be selected after a correction. Cancelling
                                // the picker keeps the current preview.
                                if (error || (preview && !preview.token)) event.currentTarget.value = ''
                            }}
                            onChange={event => choose(event.currentTarget.files?.[0])} />
                        <span className="muted">{t('pages.participants.csv.limits')}</span>
                    </label>
                    {error && <Notice tone="error">{error}</Notice>}
                    {preview && <PreviewRows rows={preview.rows} />}
                    {preview?.token && (
                        <label className="checkbox-row">
                            <input type="checkbox" checked={confirmed} disabled={busy} onChange={event => setConfirmed(event.target.checked)} />
                            <span>{t('pages.participants.csv.confirm', { community: zev.name })}</span>
                        </label>
                    )}
                    <FormModalFooter
                        onCancel={onClose}
                        isPending={busy}
                        disabled={!canSubmit}
                        submitLabel={t(preview?.token ? 'pages.participants.csv.create' : 'pages.participants.csv.preview')}
                        pendingLabel={t(preview?.token ? 'common.saving' : 'common.loading')}
                    />
                </form>
            )}
        </FormModal>
    )
}
