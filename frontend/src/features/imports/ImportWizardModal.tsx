import { SortableHeader, useTableSorting } from '../../components/tableSorting'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import {
    faArrowLeft,
    faArrowRight,
    faMagnifyingGlass,
    faUpload,
    faXmark,
} from '@fortawesome/free-solid-svg-icons'
import { useEffect, useId, useRef, type RefObject } from 'react'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { Badge } from '../../components/Badge'
import { ChoiceFilter } from '../../components/ChoiceFilter'
import { FormModal } from '../../components/FormModal'
import { FormModalCancelButton } from '../../components/FormModalFooter'
import {
    MAX_UPLOAD_BYTES, READING_INTERVALS, formatStoredInterval, hasMixedIntervals, importErrorText, intervalRejection, intervalsFor,
    type CsvColumnMap, type CsvFormatProfile, type DetectionState, type FilePreview, type SelectedImportFile,
} from './importUtils'
import { SDAT_UPLOAD_ACCEPT } from './sdatOutcome'
import { numberDuplicates } from '../../lib/distinctLabels'
import { formatBytes } from '../../lib/numbers'
import { CsvUnits, ConversionPreview } from './CsvUnits'
import { useAppSettings } from '../../lib/appSettings'
import type { CsvFileUnits, ImportTimestampPosition, ImportTimestampTimezone } from '../../types/api'
import { Notice } from '../../components/Notice'

/**
 * Where a previewed row's readings will land. A row can carry both directions
 * when a bidirectional meter's values are split by sign, so this renders a
 * list rather than a single value.
 */
function formatDirections(directions: string[] | undefined, t: (key: string) => string): string {
    if (!directions || directions.length === 0) return '—'
    return directions
        .map((direction) =>
            direction === 'out'
                ? t('pages.imports.preview.directionOut')
                : t('pages.imports.preview.directionIn'),
        )
        .join(', ')
}

function CheckBadge({ label, ok }: { label: string; ok: boolean }) {
    return <Badge tone={ok ? 'success' : 'danger'} quiet={!ok}>{label}</Badge>
}

export type ImportSource = 'csv' | 'sdatch'
export type FormatProfile = CsvFormatProfile

export interface ImportWizardModalProps {
    step: 1 | 2
    source: ImportSource
    files: File[]
    selection: SelectedImportFile[]
    onUnitsChange: (index: number | null, units: CsvFileUnits) => void
    /** One entry per file, aligned with `files`; null when the file is fine. */
    fileErrors: Array<string | null>
    hasHeader: boolean
    delimiter: string
    delimiterError: string | null
    formatProfile: FormatProfile
    timestampFormat: string
    timestampFormatError: string | null
    timestampTimezone: ImportTimestampTimezone
    estimateRef: string
    estimateRefError: string | null
    onEstimateRefChange: (ref: string) => void
    timestampPosition: ImportTimestampPosition
    intervalMinutes: string
    intervalMinutesError: string | null
    valuesCount: string
    valuesCountError: string | null
    overwriteExisting: boolean
    columnMap: CsvColumnMap
    previews: FilePreview[]
    detection: DetectionState
    /** Meter ids missing across all previewed files. */
    missingMeterIds: string[]
    previewOutdated: boolean
    previewLoading: boolean
    missingMeteringPoints: number
    scopedZevId: string
    selectedZevName: string | null
    canGoStep2: boolean
    canStartImport: boolean
    csvConfigValid: boolean
    uploadPending: boolean
    onClose: () => void
    navigationBypassRef?: RefObject<boolean>
    onSourceChange: (source: ImportSource) => void
    onFileChange: (event: React.ChangeEvent<HTMLInputElement>) => void
    onRemoveFile: (index: number) => void
    onHasHeaderChange: (value: boolean) => void
    onDelimiterChange: (value: string) => void
    onFormatProfileChange: (profile: FormatProfile) => void
    onTimestampFormatChange: (value: string) => void
    onTimestampTimezoneChange: (value: ImportTimestampTimezone) => void
    onTimestampPositionChange: (value: ImportTimestampPosition) => void
    onIntervalMinutesChange: (value: string) => void
    onValuesCountChange: (value: string) => void
    onColumnMapChange: (patch: Partial<CsvColumnMap>) => void
    onOverwriteChange: (value: boolean) => void
    onSubmitStep1: (event: React.FormEvent<HTMLFormElement>) => void
    onBackToStep1: () => void
    onLoadPreview: () => void
    onRedetect: () => void
    onStartImport: () => void
    onCopyMissingIds: () => void
    onDownloadMissingIds: () => void
}

// Static keys (not built from the field name) so the dead-key check sees them.
function undetectedLabel(field: string, t: (key: string) => string): string {
    switch (field) {
        case 'meter_id': return t('pages.imports.wizard.meterIdCol')
        case 'timestamp': return t('pages.imports.wizard.timestampCol')
        case 'energy_kwh': return t('pages.imports.wizard.energyCol')
        case 'timestamp_format': return t('pages.imports.wizard.datetimeFormat')
        case 'interval_minutes': return t('pages.imports.wizard.minutesPerInterval')
        default: return t('pages.imports.detection.fieldFile')
    }
}

function DetectionNotice({ detection, onRedetect }: { detection: DetectionState; onRedetect: () => void }) {
    const { t } = useTranslation()
    if (detection.status === 'idle') return null
    if (detection.status === 'loading') {
        return <p className="muted m-0">{t('pages.imports.detection.loading', { filename: detection.fileName })}</p>
    }
    const redetect = (
        <button type="button" className="button button-secondary button-compact" onClick={onRedetect}>
            {t('pages.imports.detection.redetect')}
        </button>
    )
    if (detection.status === 'failed') {
        return (
            <div className="warning-banner import-detection">
                <span>{t('pages.imports.detection.failed')}</span>
                {redetect}
            </div>
        )
    }
    const unsupported = detection.unsupportedIntervalMinutes
    const undetected = unsupported === undefined
        ? detection.undetected
        : detection.undetected.filter((field) => field !== 'interval_minutes')
    return (
        <div className={`${detection.undetected.length ? 'warning-banner' : 'info-banner'} import-detection`}>
            <div>
                <div>
                    {detection.fileCount > 1
                        ? t('pages.imports.detection.doneMulti', { filename: detection.fileName, count: detection.fileCount })
                        : t('pages.imports.detection.done', { filename: detection.fileName })}
                </div>
                {unsupported !== undefined && (
                    <div className="import-detection-undetected">
                        {t('pages.imports.detection.unsupportedInterval', { minutes: unsupported })}
                    </div>
                )}
                {undetected.length > 0 && (
                    <div className="import-detection-undetected">
                        {t('pages.imports.detection.undetected', { fields: undetected.map((field) => undetectedLabel(field, t)).join(', ') })}
                    </div>
                )}
            </div>
            {redetect}
        </div>
    )
}

function FilePreviewBlock({ entry, heading }: { entry: FilePreview; heading?: string }) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const { preview } = entry
    const interval = READING_INTERVALS.find(({ minutes }) => minutes === preview?.interval_minutes)
    const rows = preview?.preview_rows ?? []
    const showsIntervals = rows.some((row) => row.interval_start !== undefined)
    const sorting = useTableSorting(rows, {
        row: row => row.row,
        meterId: row => row.meter_id,
        status: row => Number(row.metering_point_exists),
        timestamp: row => row.timestamp,
        intervalStart: row => row.interval_start,
        direction: row => row.directions?.join(' '),
        existingData: row => row.existing_data == null ? null : Number(row.existing_data),
    })
    const errorMessages = preview?.errors.slice(0, 8).map(error => {
        const message = importErrorText(error, t)
        return error.row ? `${t('pages.imports.preview.rowPrefix', { row: error.row })} ${message}` : message
    }) ?? []

    return (
        <div className="page-stack import-file-preview">
            {heading && <strong>{heading}</strong>}
            {entry.error && (
                <Notice tone="error">{entry.error}</Notice>
            )}
            {preview && (
                <>
                    <div className="actions-row actions-row-wrap">
                        {interval && <strong>{t('pages.imports.wizard.minutesPerInterval')}: {t(interval.label)}</strong>}
                        <CheckBadge label={t('pages.imports.previewFound', { count: preview.summary.existing_metering_points })} ok={preview.summary.existing_metering_points > 0} />
                        <CheckBadge label={t('pages.imports.previewMissing', { count: preview.summary.missing_metering_points })} ok={preview.summary.missing_metering_points === 0} />
                    </div>

                    <ConversionPreview preview={preview} />
                    {preview.check_profile_width && (
                        <Notice tone="warning">{t('pages.imports.units.partialDay')}</Notice>
                    )}
                    {preview.interval_warning && (
                        <Notice tone="warning">
                            {t('pages.imports.preview.intervalChanged', {
                                meter: preview.interval_warning.meter_id,
                                direction: formatDirections([preview.interval_warning.direction], t),
                            })}
                        </Notice>
                    )}
                    {preview.suggested_timestamp_position === 'end' && (
                        <Notice tone="warning">{t('pages.imports.preview.suggestIntervalEnd')}</Notice>
                    )}
                    {!intervalRejection(preview.errors) && preview.summary.rows_skipped_existing > 0 && (
                        <Notice tone="warning">
                            {t('pages.imports.preview.existingRowsSkipped', { count: preview.summary.rows_skipped_existing })}
                        </Notice>
                    )}

                    {errorMessages.length > 0 && (
                        <Notice tone="error">
                            {errorMessages.length === 1 ? (
                                <p className="m-0">{errorMessages[0]}</p>
                            ) : (
                                <ul className="m-0">
                                    {errorMessages.map((message, index) => <li key={index}>{message}</li>)}
                                </ul>
                            )}
                        </Notice>
                    )}

                    {rows.length > 0 && (
                        <div
                            className="import-preview-scroll"
                            role="region"
                            aria-label={`${t('pages.imports.wizard.sections.preview')} · ${heading ?? entry.fileName}`}
                            tabIndex={0}
                        >
                            <table className="compact-table">
                                <thead>
                                    <tr>
                                        <SortableHeader {...sorting.header('row')}>{t('pages.imports.preview.row')}</SortableHeader>
                                        <SortableHeader {...sorting.header('meterId')}>{t('pages.imports.preview.meterId')}</SortableHeader>
                                        <SortableHeader {...sorting.header('status')}>{t('pages.imports.preview.status')}</SortableHeader>
                                        <SortableHeader {...sorting.header('timestamp')}>{t('pages.imports.preview.timestamp')}</SortableHeader>
                                        {showsIntervals && <SortableHeader {...sorting.header('intervalStart')}>{t('pages.imports.preview.interval')}</SortableHeader>}
                                        <SortableHeader {...sorting.header('direction')}>{t('pages.imports.preview.direction')}</SortableHeader>
                                        <SortableHeader {...sorting.header('existingData')}>{t('pages.imports.preview.existingData')}</SortableHeader>
                                    </tr>
                                </thead>
                                <tbody>
                                    {sorting.rows.map((row) => (
                                        <tr key={`${row.row}-${row.meter_id ?? 'empty'}`}>
                                            <td>{row.row}</td>
                                            <td>{row.meter_id ?? '—'}</td>
                                            <td>
                                                <CheckBadge label={row.metering_point_exists ? t('pages.imports.preview.exists') : t('pages.imports.preview.missing')} ok={row.metering_point_exists} />
                                            </td>
                                            <td>{row.timestamp ?? '—'}</td>
                                            {showsIntervals && <td>{formatStoredInterval(row.interval_start, preview.interval_minutes, settings)}</td>}
                                            <td>{formatDirections(row.directions, t)}</td>
                                            <td>
                                                {row.existing_data == null ? '—' : row.existing_data ? t('pages.imports.preview.yes') : t('pages.imports.preview.no')}
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    )}
                </>
            )}
        </div>
    )
}

export function ImportWizardModal(props: ImportWizardModalProps) {
    const { t } = useTranslation()
    const timezoneHint = useId()
    const directionHint = useId()
    const fileInputRef = useRef<HTMLInputElement>(null)
    // The native file input keeps its value after removal: clear it so
    // picking the same files again fires a change event.
    useEffect(() => {
        if (props.files.length === 0 && fileInputRef.current) {
            fileInputRef.current.value = ''
        }
    }, [props.files])
    const {
        step, source, files, fileErrors, hasHeader, delimiter, delimiterError,
        formatProfile, timestampFormat, timestampFormatError, timestampTimezone, timestampPosition, intervalMinutes,
        intervalMinutesError, valuesCount, valuesCountError, overwriteExisting,
        columnMap, previews, detection, missingMeterIds, previewOutdated, previewLoading, missingMeteringPoints,
        scopedZevId, selectedZevName, canGoStep2, canStartImport,
        csvConfigValid, uploadPending,
    } = props

    const showPreview = previews.length > 0 && !previewOutdated
    const headings = previews.length > 1 ? numberDuplicates(previews.map(entry => entry.fileName)) : []
    const targetZev = (
        <p className="m-0">
            <span className="muted">{t('pages.imports.wizard.targetZev')}: </span>
            <strong>{selectedZevName ?? t('pages.imports.wizard.noZevSelected')}</strong>
        </p>
    )

    return (
        <FormModal isOpen={true} title={t('pages.imports.wizard.title')} onClose={props.onClose} size="xl" dirty={files.length > 0 || undefined} navigationBypassRef={props.navigationBypassRef}>
            <div className="page-stack plain-feedback import-wizard-stack">
                <div className="actions-row actions-row-wrap actions-row-between import-wizard-step">
                    <span className="muted">{t('pages.imports.wizard.step', { step })}</span>
                    {step === 2 && source === 'csv' && targetZev}
                </div>

                {step === 1 && (
                    <form onSubmit={props.onSubmitStep1} className="page-stack import-wizard-stack">
                        <label>
                            <span>{t('pages.imports.wizard.sourceFormat')}</span>
                            <select value={source} onChange={(event) => props.onSourceChange(event.target.value as ImportSource)}>
                                <option value="csv">{t('pages.imports.format.csv')}</option>
                                <option value="sdatch">{t('pages.imports.format.sdatch')}</option>
                            </select>
                        </label>

                        <label>
                            <span>{t('pages.imports.wizard.sourceFile')}</span>
                            <input
                                ref={fileInputRef}
                                type="file"
                                multiple
                                onChange={props.onFileChange}
                                accept={source === 'csv' ? '.csv,.xlsx' : SDAT_UPLOAD_ACCEPT}
                            />
                        </label>
                        <p className="muted m-0 import-wizard-note">
                            {t('pages.imports.wizard.supportedExtensions', {
                                extensions: source === 'csv' ? '.csv, .xlsx' : '.xml, .xml.gz, .gz',
                            })}{' '}
                            {t('pages.imports.wizard.sizeLimit', { limit: formatBytes(MAX_UPLOAD_BYTES) })}
                        </p>
                        {source === 'csv' && (
                            <p className="muted m-0 import-wizard-note">
                                {t('pages.imports.wizard.sampleFiles')}{' '}
                                <a href="/samples/standard-readings.csv" download>{t('pages.imports.wizard.sampleStandard')}</a>
                                {' | '}
                                <a href="/samples/daily-15min-profile.csv" download>{t('pages.imports.wizard.sampleDaily')}</a>
                            </p>
                        )}
                        {files.map((file, index) => (
                            <div key={props.selection[index].id} className="card import-file-card">
                                <div className="actions-row actions-row-wrap actions-row-between">
                                    <div>
                                        <div><strong>{file.name}</strong></div>
                                        <div className="muted import-wizard-note">
                                            {formatBytes(file.size)} · {source === 'csv' ? t('pages.imports.format.csv') : t('pages.imports.format.sdatch')}
                                        </div>
                                    </div>
                                    <button type="button" className="button button-secondary" onClick={() => props.onRemoveFile(index)}>
                                        <FontAwesomeIcon icon={faXmark} fixedWidth />
                                        {t('pages.imports.wizard.removeFile')}
                                    </button>
                                </div>
                                {fileErrors[index] && (
                                    <p className="field-error">
                                        {fileErrors[index]}
                                    </p>
                                )}
                            </div>
                        ))}
                        {files.length > 1 && (
                            <p className="muted m-0 import-wizard-note">
                                {t('pages.imports.wizard.sameSettingsHint')}
                            </p>
                        )}

                        <div className="import-wizard-actions">
                            <FormModalCancelButton
                                onCancel={props.onClose}
                                icon={<FontAwesomeIcon icon={faXmark} fixedWidth />}
                                label={t('pages.imports.wizard.cancel')}
                            />
                            <button type="submit" className="button button-primary" disabled={!canGoStep2}>
                                <FontAwesomeIcon icon={faArrowRight} fixedWidth />
                                {t('pages.imports.wizard.nextConfig')}
                            </button>
                        </div>
                        {!scopedZevId && (
                            <p className="text-error m-0">
                                {t('pages.imports.messages.selectZevFirst')}
                            </p>
                        )}
                    </form>
                )}

                {step === 2 && (
                    <fieldset className="page-stack import-wizard-sections" disabled={uploadPending} aria-busy={uploadPending}>
                        {source === 'csv' ? (
                            <>
                                {!scopedZevId && (
                                    <p className="text-error m-0">{t('pages.imports.messages.selectZevFirst')}</p>
                                )}
                                <DetectionNotice detection={detection} onRedetect={props.onRedetect} />

                                <div className="form-section">
                                    <p className="form-section-header">{t('pages.imports.wizard.sections.format')}</p>
                                    <div className="grid grid-4 aligned-fields import-wizard-format">
                                        <label>
                                            <span>{t('pages.imports.wizard.rowFormat')}</span>
                                            <select
                                                value={formatProfile}
                                                onChange={(event) => props.onFormatProfileChange(event.target.value as FormatProfile)}
                                            >
                                                <option value="standard">{t('pages.imports.rowFormat.standard')}</option>
                                                <option value="daily_15min">{t('pages.imports.rowFormat.daily15min')}</option>
                                            </select>
                                        </label>
                                        <label>
                                            <span>{t('pages.imports.wizard.delimiter')}</span>
                                            <input value={delimiter} onChange={(event) => props.onDelimiterChange(event.target.value)} placeholder="," />
                                            {delimiterError && (
                                                <span className="field-error">{delimiterError}</span>
                                            )}
                                        </label>
                                        <label>
                                            <span>{t('pages.imports.wizard.datetimeFormat')}</span>
                                            <input
                                                value={timestampFormat}
                                                onChange={(event) => props.onTimestampFormatChange(event.target.value)}
                                                placeholder="%d.%m.%Y"
                                            />
                                            {timestampFormatError && (
                                                <span className="field-error">{timestampFormatError}</span>
                                            )}
                                        </label>
                                        <label>
                                            <span>{t('pages.imports.wizard.timestampTimezone')}</span>
                                            <select
                                                aria-describedby={timezoneHint}
                                                value={timestampTimezone}
                                                onChange={(event) => props.onTimestampTimezoneChange(event.target.value as ImportTimestampTimezone)}
                                            >
                                                <option value="Europe/Zurich">{t('pages.imports.wizard.timestampTimezoneZurich')}</option>
                                                <option value="UTC">{t('pages.imports.wizard.timestampTimezoneUtc')}</option>
                                            </select>
                                        </label>
                                    </div>
                                    <div className="actions-row actions-row-wrap actions-row-between">
                                        <label className="checkbox-row">
                                            <input
                                                type="checkbox"
                                                checked={hasHeader}
                                                onChange={(event) => props.onHasHeaderChange(event.target.checked)}
                                            />
                                            <span>{t('pages.imports.wizard.hasHeader')}</span>
                                        </label>
                                        <span id={timezoneHint} className="muted import-wizard-hint">{t('pages.imports.wizard.timestampTimezoneHint')}</span>
                                    </div>
                                </div>

                                <div className="form-section">
                                    <p className="form-section-header">{t('pages.imports.wizard.sections.columns')}</p>
                                    <div className={formatProfile === 'standard' ? 'grid grid-4 aligned-fields' : 'inline-form grid grid-3 align-start'}>
                                        <label>
                                            <span>{t('pages.imports.wizard.meterIdCol')}</span>
                                            <input
                                                value={columnMap.meter_id}
                                                onChange={(event) => props.onColumnMapChange({ meter_id: event.target.value })}
                                                placeholder={hasHeader ? 'meter_id' : '0'}
                                            />
                                        </label>
                                        <label>
                                            <span>{formatProfile === 'daily_15min' ? t('pages.imports.wizard.dateCol') : t('pages.imports.wizard.timestampCol')}</span>
                                            <input
                                                value={columnMap.timestamp}
                                                onChange={(event) => props.onColumnMapChange({ timestamp: event.target.value })}
                                                placeholder={hasHeader ? 'timestamp' : '3'}
                                            />
                                        </label>
                                        {formatProfile === 'standard' ? (
                                            <label>
                                                <span>{t('pages.imports.wizard.energyCol')}</span>
                                                <input
                                                    value={columnMap.energy_kwh}
                                                    onChange={(event) => props.onColumnMapChange({ energy_kwh: event.target.value })}
                                                    placeholder={hasHeader ? 'energy_kwh' : '4'}
                                                />
                                            </label>
                                        ) : (
                                            <label>
                                                <span>{t('pages.imports.wizard.firstIntervalCol')}</span>
                                                <input
                                                    value={columnMap.energy_start}
                                                    onChange={(event) => props.onColumnMapChange({ energy_start: event.target.value })}
                                                    placeholder={hasHeader ? 'energy_start' : '4'}
                                                />
                                            </label>
                                        )}

                                        {formatProfile === 'daily_15min' && (
                                            <label>
                                                <span>{t('pages.imports.wizard.intervalsPerRow')}</span>
                                                <input type="number" min={1} max={1440} value={valuesCount} onChange={(event) => props.onValuesCountChange(event.target.value)} />
                                                {valuesCountError && <span className="field-error">{valuesCountError}</span>}
                                            </label>
                                        )}
                                        {formatProfile === 'daily_15min' && (
                                            <label>
                                                <span>{t('pages.imports.wizard.minutesPerInterval')}</span>
                                                <select value={intervalMinutes} onChange={(event) => props.onIntervalMinutesChange(event.target.value)}>
                                                    <option value="" disabled>{t('pages.imports.wizard.selectInterval')}</option>
                                                    {READING_INTERVALS.map(({ minutes, label }) => (
                                                        <option key={minutes} value={minutes}>{t(label)}</option>
                                                    ))}
                                                </select>
                                                {intervalMinutesError && <span className="field-error">{intervalMinutesError}</span>}
                                            </label>
                                        )}
                                        <label>
                                            <span>{t('pages.imports.wizard.directionCol')}</span>
                                            <input
                                                aria-describedby={directionHint}
                                                value={columnMap.direction}
                                                onChange={(event) => props.onColumnMapChange({ direction: event.target.value })}
                                            />
                                        </label>
                                    </div>
                                    <small id={directionHint} className="muted import-wizard-hint">{t('pages.imports.wizard.directionColHint')}</small>
                                </div>

                                <CsvUnits selection={props.selection}
                                    firstHint={detection.status === 'done' ? detection.unitHint : null}
                                    onChange={props.onUnitsChange} />

                                <div className="form-section">
                                    <p className="form-section-header">{t('pages.imports.wizard.sections.options')}</p>
                                    {formatProfile === 'standard' && <>
                                        <label>
                                            <span>{t('supply.ref')}</span>
                                            <input maxLength={100} value={props.estimateRef} aria-invalid={!!props.estimateRefError}
                                                onChange={event => props.onEstimateRefChange(event.target.value)} />
                                            {props.estimateRefError && <span className="field-error">{props.estimateRefError}</span>}
                                            <small className="muted">{t('supply.refHint')}</small>
                                        </label>
                                        {!props.estimateRef && props.selection.map(({ id, result, file, units }, index) =>
                                            (result?.preview?.autumn_hour_once || units.autumnHour) && (
                                                <label key={id}>
                                                    <span>{file.name} · {t('supply.autumn')}</span>
                                                    <select value={units.autumnHour ?? 'missing'} onChange={event => props.onUnitsChange(index, {
                                                        ...units, autumnHour: event.target.value === 'merged' ? 'merged' : 'missing',
                                                    })}>
                                                        <option value="missing">{t('supply.missing')}</option>
                                                        <option value="merged">{t('supply.merged')}</option>
                                                    </select>
                                                    <small className="muted">{t('supply.autumnHint')}</small>
                                                </label>
                                            ))}
                                    </>}
                                    {!props.estimateRef && <div className="actions-row actions-row-wrap actions-row-gap-lg import-wizard-options">
                                        {formatProfile === 'standard' && (
                                            <>
                                                <ChoiceFilter
                                                    showLabel
                                                    label={t('pages.imports.wizard.minutesPerInterval')}
                                                    value={intervalMinutes}
                                                    onChange={props.onIntervalMinutesChange}
                                                    options={[
                                                        { value: '', label: t('pages.imports.wizard.standardIntervalAuto') },
                                                        ...intervalsFor(formatProfile).map(({ minutes, label }) => ({ value: String(minutes), label: t(label) })),
                                                    ]}
                                                />
                                                <ChoiceFilter
                                                    showLabel
                                                    label={t('pages.imports.wizard.timestampPosition')}
                                                    value={timestampPosition}
                                                    onChange={props.onTimestampPositionChange}
                                                    options={[
                                                        { value: 'start', label: t('pages.imports.wizard.timestampPositionStart') },
                                                        { value: 'end', label: t('pages.imports.wizard.timestampPositionEnd') },
                                                    ]}
                                                />
                                            </>
                                        )}
                                        <label className="checkbox-row">
                                            <input
                                                type="checkbox"
                                                checked={overwriteExisting}
                                                onChange={(event) => props.onOverwriteChange(event.target.checked)}
                                            />
                                            <span className="checkbox-row-text">
                                                {t('pages.imports.wizard.overwriteExisting')}
                                                <small className="muted">{t('pages.imports.wizard.overwriteExistingHint')}</small>
                                            </span>
                                        </label>
                                    </div>}
                                </div>

                                <div className="form-section">
                                    <p className="form-section-header">{t('pages.imports.wizard.sections.preview')}</p>
                                    <div className="actions-row actions-row-wrap">
                                        <button
                                            type="button"
                                            className="button button-primary"
                                            // Keep focus here so Tab can reach the preview.
                                            onClick={previewLoading ? undefined : props.onLoadPreview}
                                            aria-disabled={previewLoading || undefined}
                                            disabled={detection.status === 'loading' || files.length === 0 || fileErrors.some((entry) => entry !== null) || !scopedZevId || !csvConfigValid}
                                        >
                                            <FontAwesomeIcon icon={faMagnifyingGlass} fixedWidth />
                                            {previewLoading ? t('pages.imports.loadingPreview') : t('pages.imports.loadPreview')}
                                        </button>
                                    </div>

                                    {previewOutdated && (
                                        <div className="error-banner import-wizard-offset">
                                            {t('pages.imports.messages.previewOutdated')}
                                        </div>
                                    )}

                                    {showPreview && missingMeteringPoints > 0 && (
                                        <div className="error-banner import-wizard-offset">
                                            <div>{t('pages.imports.previewMissingBanner', { count: missingMeteringPoints })}</div>
                                            {missingMeterIds.length > 0 && (
                                                <div className="import-wizard-offset import-wizard-note">
                                                    <strong>{t('pages.imports.preview.missingIdsLabel')}</strong>{' '}
                                                    {missingMeterIds.join(', ')}
                                                    {missingMeteringPoints > missingMeterIds.length && (
                                                        <span> {t('pages.imports.preview.andMore', { count: missingMeteringPoints - missingMeterIds.length })}</span>
                                                    )}
                                                </div>
                                            )}
                                            <div className="actions-row actions-row-wrap mt-05">
                                                <button type="button" className="button button-secondary" onClick={props.onCopyMissingIds}>
                                                    {t('pages.imports.preview.copyMissingIds')}
                                                </button>
                                                <button type="button" className="button button-secondary" onClick={props.onDownloadMissingIds}>
                                                    {t('pages.imports.preview.downloadMissingIds')}
                                                </button>
                                                <Link to="/metering/points" className="button button-secondary">
                                                    {t('pages.imports.preview.createMetersCta')}
                                                </Link>
                                            </div>
                                        </div>
                                    )}

                                    {showPreview && hasMixedIntervals(previews) && (
                                        <Notice tone="error">{t('pages.imports.preview.mixedIntervals')}</Notice>
                                    )}
                                    {showPreview && previews.map((entry, index) => (
                                        <FilePreviewBlock key={props.selection[index].id} entry={entry} heading={headings[index]} />
                                    ))}
                                </div>
                            </>
                        ) : (
                            <>
                                <p className="muted m-0">
                                    {t('pages.imports.sdatchScope')}
                                </p>
                                <p className="muted m-0">
                                    {t('pages.imports.sdatchNoPreview')}
                                </p>
                                {targetZev}
                                {!scopedZevId && (
                                    <p className="text-error m-0">{t('pages.imports.messages.selectZevFirst')}</p>
                                )}
                            </>
                        )}

                        <div className="import-wizard-actions import-wizard-offset">
                            <button type="button" className="button button-secondary" onClick={props.onBackToStep1}>
                                <FontAwesomeIcon icon={faArrowLeft} fixedWidth />
                                {t('pages.imports.wizard.back')}
                            </button>
                            <button type="button" className="button button-primary" onClick={props.onStartImport} disabled={uploadPending || !canStartImport}>
                                <FontAwesomeIcon icon={faUpload} fixedWidth />
                                {uploadPending ? t('pages.imports.wizard.importing') : t('pages.imports.wizard.startImport')}
                            </button>
                        </div>
                    </fieldset>
                )}
            </div>
        </FormModal>
    )
}
