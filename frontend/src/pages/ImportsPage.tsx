import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useEffectEvent, useMemo, useRef, useState, type FormEvent } from 'react'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import {
    faEye,
    faEllipsis,
    faTrash,
} from '@fortawesome/free-solid-svg-icons'
import { ConfirmDialog, useConfirmDialog } from '../components/ConfirmDialog'
import { ActionMenu } from '../components/ActionMenu'
import { IconActionButton } from '../components/IconActionButton'
import type { ColumnDef, ColumnFiltersState } from '../components/DataTable'
import {
    bulkDeleteImportLogs,
    deleteImportLog,
    detectCsvSettings,
    fetchImportLogs,
    previewCsvImports,
    uploadMeteringFiles,
    type BatchFileOutcome,
} from '../lib/api/metering'
import { queryKeys } from '../lib/api/queryKeys'
import { isAccessLost, requestFailureMessage, translateApiError } from '../lib/api/errors'
import { invalidateReadingQueries } from '../lib/api/invalidateReadingQueries'
import { formatDateTime, useAppSettings } from '../lib/appSettings'
import { businessDayStartMs, nextIsoDate } from '../lib/dates'
import { billingRangeFromParams } from '../lib/billingPeriod'
import { useAuth } from '../lib/auth'
import { useWriteScope } from '../lib/useWriteScope'
import { useManagedZev } from '../lib/managedZev'
import { useCommunityAccess, useScopeNote } from '../lib/communityAccess'
import { usePageNavigation } from '../lib/usePageNavigation'
import { useTranslation } from 'react-i18next'
import { useLocation } from 'react-router-dom'
import { allowNavigation } from '../components/useDraftGuard'
import { useToast } from '../lib/toast'
import type { ImportLog, ImportTimestampPosition, ImportTimestampTimezone, ReviewedImport } from '../types/api'
import { PageSkeleton } from '../components/PageSkeleton'
import { BulkDeleteModal } from '../features/imports/BulkDeleteModal'
import { ImportHistoryTable } from '../features/imports/ImportHistoryTable'
import { SdatInboxPanel } from '../features/imports/SdatInboxPanel'
import { ImportProtocolModal } from '../features/imports/ImportProtocolModal'
import { ImportWizardModal } from '../features/imports/ImportWizardModal'
import {
    isImportLogDeletable,
    isSdatLog,
    sdatOutcomeKind,
} from '../features/imports/sdatOutcome'
import {
    MAX_UPLOAD_BYTES,
    aggregateMissingMeters,
    countPreviewIssues,
    csvConfigFor,
    importErrorText,
    intervalRejection,
    isFailedBatchOutcome,
    mayHaveCommitted,
    intervalsFor,
    isLegacyExcel,
    isValidDelimiter,
    isValidTimestampFormat,
    parsePositiveInt,
    previewStampsEqual,
    settingsFromDetection,
    stampFilesOf,
    type CsvColumnMap,
    type CsvFormatProfile,
    type DetectionState,
    type SelectedImportFile,
    type PreviewStamp,
} from '../features/imports/importUtils'
import { formatBytes } from '../lib/numbers'
import { copyToClipboard } from '../lib/clipboard'
import { downloadBlob } from '../lib/downloadBlob'
import { PageHeader } from '../components/PageHeader'
import { Notice } from '../components/Notice'

const SDAT_SUCCESS_MESSAGES = {
    accepted: 'pages.imports.messages.importSdat_accepted',
    correctionOnly: 'pages.imports.messages.importSdat_correctionOnly',
    held: 'pages.imports.messages.importSdat_held',
    unchanged: 'pages.imports.messages.importSdat_unchanged',
    rejected: 'pages.imports.messages.importSdatRejected',
    legacy: 'pages.imports.messages.importSuccess',
} as const

export function ImportsPage() {
    const { t } = useTranslation()
    const scopeNote = useScopeNote()
    const { selectedZev } = useManagedZev()
    return (
        <div className="page-stack plain-feedback">
            <PageHeader
                eyebrow={selectedZev?.name}
                communitySwitch
                scopeNote={scopeNote}
                title={t('pages.imports.title')}
                description={t('pages.imports.description')}
            />
            <ImportsContent />
        </div>
    )
}

/** Metering import wizard and history, consumed directly by the Metering hub. */
export function ImportsContent() {
    const queryClient = useQueryClient()
    const { pushToast } = useToast()
    const { dialog, confirm, handleConfirm, handleCancel, isLoading: dialogLoading } = useConfirmDialog()
    const { settings } = useAppSettings()
    const { selectedZevId, selectedZev, isLoading: scopeLoading } = useManagedZev()
    // A viewer sees the import history and its protocols, but imports and
    // deletes nothing (#761). Managers of a disabled ZEV keep read access only.
    const { canWriteSelectedCommunity } = useCommunityAccess()
    const { t } = useTranslation()
    const { user } = useAuth()
    const { scope, isCurrent, assertWritable } = useWriteScope({ selectedZevId, canWrite: canWriteSelectedCommunity, accountId: user?.id }, t('common.error'))
    const dialogScope = useRef<typeof scope | null>(null)
    const protocolNavigationBypass = useRef(false)
    const wizardGeneration = useRef(0)
    const cancelConfirmation = useEffectEvent(handleCancel)

    const { data, isLoading, isError, isFetching, isPaused, error: logsError, refetch: refetchLogs } = useQuery({
        queryKey: queryKeys.metering.importLogs(), queryFn: fetchImportLogs,
    })
    const logsErrorDetail = (logsError as { response?: { data?: { error?: string; detail?: string } } } | null)?.response?.data
    const logsErrorMessage = logsErrorDetail?.error || logsErrorDetail?.detail || null

    const [wizardOpen, setWizardOpen] = useState(false)
    const [wizardStep, setWizardStep] = useState<1 | 2>(1)

    const [source, setSource] = useState<'csv' | 'sdatch'>('csv')
    const nextFileId = useRef(0)
    const [selection, setSelection] = useState<SelectedImportFile[]>([])
    const files = useMemo(() => selection.map(item => item.file), [selection])
    const fileUnits = useMemo(() => selection.map(item => item.units), [selection])
    const previews = useMemo(() => selection.flatMap(item => item.result ?? []), [selection])
    const [hasHeader, setHasHeader] = useState(true)
    const [delimiter, setDelimiter] = useState(',')
    const [formatProfile, setFormatProfile] = useState<CsvFormatProfile>('daily_15min')
    const [timestampFormat, setTimestampFormat] = useState('%d.%m.%Y')
    const [timestampTimezone, setTimestampTimezone] = useState<ImportTimestampTimezone>('Europe/Zurich')
    const [estimateRef, setEstimateRef] = useState('')
    const [selectedPosition, setTimestampPosition] = useState<ImportTimestampPosition>('start')
    const [dailyInterval, setDailyInterval] = useState('15')
    const [standardInterval, setStandardInterval] = useState('')
    const timestampPosition = estimateRef ? 'start' : selectedPosition
    const intervalMinutes = estimateRef ? '15' : formatProfile === 'standard' ? standardInterval : dailyInterval
    const [valuesCount, setValuesCount] = useState('96')
    const [overwriteRequested, setOverwriteExisting] = useState(false)
    const overwriteExisting = !estimateRef && overwriteRequested
    const [columnMap, setColumnMap] = useState<CsvColumnMap>(() => csvConfigFor(true, 'daily_15min').columnMap)

    const [previewStamp, setPreviewStamp] = useState<PreviewStamp | null>(null)
    const previewReqId = useRef(0)
    // Detection runs once per file selection (when entering step 2), so going
    // back and forth never overwrites what the user has since edited.
    const [detection, setDetection] = useState<DetectionState>({ status: 'idle' })
    const detectReqId = useRef(0)
    const detectedFor = useRef<string | null>(null)
    const [showBulkDeleteModal, setShowBulkDeleteModal] = useState(false)
    const [bulkDeleteMode, setBulkDeleteMode] = useState<'period' | 'all'>('period')
    const [bulkDeleteFrom, setBulkDeleteFrom] = useState('')
    const [bulkDeleteTo, setBulkDeleteTo] = useState('')
    const [bulkReview, setBulkReview] = useState<{ scope: typeof scope; imports: ReviewedImport[] } | null>(null)
    const [bulkDeleteError, setBulkDeleteError] = useState<string | null>(null)

    const canSubmitSdat = canWriteSelectedCommunity && !selectedZev?.disabled_at
    const scopedZevId = selectedZevId
    const importLogs = useMemo(
        () => (data ?? []).filter((log) => !selectedZevId || log.zev === selectedZevId),
        [data, selectedZevId],
    )

    const { searchParams, updateParams } = usePageNavigation()
    const requestedImportId = searchParams.get('import')
    const { hash, pathname, search, state } = useLocation()
    // Invoice correction links can span communities. A bell link names a specific source.
    const history = state?.notificationScope?.path === pathname + search ? importLogs : data
    const protocolLog = history?.find(log => log.id === requestedImportId) ?? null
    const requestedImportMissing = !!requestedImportId && !!data && !protocolLog && !isFetching
    const linkedProtocol = !!protocolLog && hash === '#correction-history'
    const correctionPeriod = billingRangeFromParams(searchParams.get('change_from'), searchParams.get('change_to'))

    function closeProtocol() {
        allowNavigation(protocolNavigationBypass, () => updateParams((params) => {
            params.delete('import')
            params.delete('change_from')
            params.delete('change_to')
        }, { clearHash: '#correction-history' }))
    }

    const openProtocol = useCallback((log: ImportLog) => {
        const listedLog = { ...log }
        delete listedLog.reading_changes
        delete listedLog.csv_decision
        queryClient.setQueryData<ImportLog[]>(queryKeys.metering.importLogs(), (logs) =>
            logs?.some((item) => item.id === log.id) ? logs : [...(logs ?? []), listedLog],
        )
        allowNavigation(protocolNavigationBypass, () => updateParams((params) => {
            params.set('import', log.id)
            params.delete('change_from')
            params.delete('change_to')
        }, { clearHash: '#correction-history' }))
    }, [queryClient, updateParams])

    const currentStamp = useMemo<PreviewStamp | null>(() => {
        if (files.length === 0) return null
        return {
            files: stampFilesOf(files),
            fileUnits,
            source,
            zevId: scopedZevId ?? '',
            hasHeader,
            delimiter,
            formatProfile,
            timestampFormat,
            timestampTimezone,
            timestampPosition, estimateRef,
            intervalMinutes,
            valuesCount,
            overwriteExisting,
            columnMap,
        }
    }, [files, fileUnits, source, scopedZevId, hasHeader, delimiter, formatProfile, timestampFormat, timestampTimezone, timestampPosition, estimateRef, intervalMinutes, valuesCount, overwriteExisting, columnMap])

    const previewStampMatches = previewStampsEqual(previewStamp, currentStamp)

    const fileErrors = useMemo(
        () =>
            files.map((file) =>
                isLegacyExcel(file.name)
                    ? t('pages.imports.wizard.xlsRejected')
                    : file.size > MAX_UPLOAD_BYTES
                        ? t('pages.imports.wizard.fileTooLarge', { size: formatBytes(file.size), limit: formatBytes(MAX_UPLOAD_BYTES) })
                        : null,
            ),
        [files, t],
    )
    const hasFileError = fileErrors.some((entry) => entry !== null)

    const parsedIntervalMinutes = formatProfile === 'standard' && !intervalMinutes ? undefined : parsePositiveInt(intervalMinutes)
    const parsedValuesCount = formatProfile === 'daily_15min' ? parsePositiveInt(valuesCount) : undefined
    // Bounds mirror the backend coercion in csv_importer.py.
    const intervalMinutesError = parsedIntervalMinutes !== undefined && !intervalsFor(formatProfile).some(({ minutes }) => minutes === parsedIntervalMinutes)
        ? t('pages.imports.wizard.intervalMinutesInvalid')
        : null
    const valuesCountError = parsedValuesCount !== undefined && (parsedValuesCount === null || parsedValuesCount < 1 || parsedValuesCount > 1440)
        ? t('pages.imports.wizard.valuesCountInvalid')
        : null
    const delimiterError = !isValidDelimiter(delimiter)
        ? t('pages.imports.wizard.delimiterInvalid')
        : null
    // Client-side mirror of the backend full-date rule: a format without
    // year/month/day (e.g. "%d.%m") passes nothing — the server rejects it.
    // Day-of-year (%Y-%j) and week-based formats count as month+day.
    const timestampFormatError = !isValidTimestampFormat(timestampFormat)
        ? t('pages.imports.wizard.timestampFormatInvalid')
        : null
    const estimateRefError = estimateRef && (!estimateRef.trim() || estimateRef.trim() === 'autumn-hour-merged')
        ? t('supply.csv_estimate_reference') : null
    const csvConfigErrors = [estimateRefError, intervalMinutesError, valuesCountError, delimiterError, timestampFormatError].filter((entry) => entry !== null)
    const csvConfigValid = csvConfigErrors.length === 0

    const csvSettings = scopedZevId && csvConfigValid && parsedIntervalMinutes !== null && parsedValuesCount !== null
        ? {
            files, zevId: scopedZevId, columnMap, hasHeader, delimiter, formatProfile, timestampFormat,
            timestampTimezone, timestampPosition, estimateRef: estimateRef.trim() || undefined, intervalMinutes: parsedIntervalMinutes,
            valuesCount: parsedValuesCount, overwriteExisting,
        }
        : null

    // Two Enter presses can arrive before the pending state renders.
    const previewInFlight = useRef(false)
    const previewMutation = useMutation({
        mutationFn: previewCsvImports,
        onSettled: () => { previewInFlight.current = false },
    })

    function describeUploadError(error: unknown, fallback?: string): string {
        const response = (error as { response?: { status?: number; data?: { error?: string; detail?: string } } })?.response
        if (response?.status === 413) return t('pages.imports.messages.importTooLarge', { limit: formatBytes(MAX_UPLOAD_BYTES) })
        if (response?.status === 429) return translateApiError(response.data, t) ?? t('pages.imports.messages.importThrottled')
        // `detail` is the proxy's error shape (e.g. the nginx 413 body).
        const data = response?.data
        return translateApiError(data, t) || data?.error || data?.detail || fallback || t('pages.imports.messages.importFailed')
    }

    function handleUploadOutcomes(outcomes: BatchFileOutcome<ImportLog>[], variables: Parameters<typeof uploadMeteringFiles>[0] & { scope: typeof scope; generation: number }) {
        // Both SDAT rejections and standard interval failures persist an HTTP 201 log.
        const imported = outcomes.filter((outcome) => !isFailedBatchOutcome(outcome))
        const failed = outcomes.filter((outcome) => isFailedBatchOutcome(outcome))
        const firstRejected = failed.find((outcome) => outcome.value)?.value
        const intervalError = intervalRejection(firstRejected?.errors)
        invalidateReadingQueries(queryClient)
        if (!isCurrent(variables.scope) || wizardGeneration.current !== variables.generation) return

        if (variables.source === 'csv' && failed.length) {
            setSelection(prev => prev.map((item, index) => {
                const outcome = outcomes[index]
                if (!item.result || !isFailedBatchOutcome(outcome)) return item
                const result = !outcome.value && mayHaveCommitted(outcome.error)
                    ? { ...item.result, pendingReplay: true }
                    : {
                        fileName: item.file.name,
                        preview: null,
                        error: outcome.value ? t('pages.imports.units.rejected') : describeUploadError(outcome.error),
                    }
                return { ...item, result }
            }))
        }
        if (imported.length === 0) {
            // Nothing landed: keep the wizard open so the user can retry.
            if (firstRejected) openProtocol(firstRejected)
            const detail = intervalError
                ? importErrorText(intervalError, t)
                : firstRejected?.csv_decision?.rejected
                    ? t('pages.imports.units.rejected')
                    : firstRejected ? t('pages.imports.messages.importSdatRejected') : describeUploadError(failed[0]?.error)
            pushToast(
                outcomes.length > 1
                    ? `${t('pages.imports.messages.importBatchAllFailed', { count: outcomes.length })} ${detail}`
                    : detail,
                'error',
            )
            return
        }

        const logs = imported.map((outcome) => outcome.value as ImportLog)
        const totals = {
            imported: logs.reduce((sum, log) => sum + log.rows_imported, 0),
            skipped: logs.reduce((sum, log) => sum + log.rows_skipped, 0),
            created: logs.reduce((sum, log) => sum + (isSdatLog(log) ? log.result_counts?.created ?? log.rows_imported : log.rows_imported - (log.rows_overwritten ?? 0)), 0),
            held: logs.reduce((sum, log) => sum + (log.result_counts?.held ?? 0), 0),
            overwritten: logs.reduce((sum, log) => sum + (log.rows_overwritten ?? 0), 0),
            issues: logs.reduce(
                (sum, log) => sum
                    + (log.errors?.length ?? 0)
                    + (log.issues?.filter((issue) => issue.severity === 'error').length ?? 0),
                0,
            ),
        }
        // The protocol modal shows one log: open the first that needs a look.
        const logWithIssues = logs.find((log) => (log.errors?.length ?? 0) > 0 || (log.issues?.some((issue) => issue.severity === 'error') ?? false))
        const logWithNotes = logs.find((log) => (log.warnings ?? []).length > 0)
        const logToOpen = firstRejected ?? logWithIssues ?? logWithNotes ?? logs.find(isSdatLog) ?? null

        if (failed.length > 0) {
            // Keep only the files that did not go through, so a retry does not
            // import the others a second time.
            const failedFiles = retainFiles(variables.files, index => isFailedBatchOutcome(outcomes[index]))
            if (logToOpen) openProtocol(logToOpen)
            pushToast(
                t('pages.imports.messages.importBatchPartial', {
                    done: imported.length,
                    total: outcomes.length,
                    failed: failed.length,
                    names: failedFiles.map((file) => file.name).join(', '),
                    imported: totals.created, overwritten: totals.overwritten, held: totals.held,
                }),
                'error',
            )
            return
        }

        resetWizard()
        if (logToOpen) openProtocol(logToOpen)
        if (outcomes.length > 1) {
            pushToast(
                t(totals.issues > 0
                    ? 'pages.imports.messages.importBatchSuccessWithIssues'
                    : 'pages.imports.messages.importBatchSuccess', {
                    files: outcomes.length,
                    imported: totals.created,
                    skipped: totals.skipped,
                    overwritten: totals.overwritten,
                    held: totals.held,
                    count: totals.issues,
                }),
                totals.issues > 0 ? 'error' : 'success',
            )
        } else if (isSdatLog(logs[0])) {
            const outcome = sdatOutcomeKind(logs[0])
            pushToast(t(SDAT_SUCCESS_MESSAGES[outcome], {
                created: totals.created, overwritten: totals.overwritten, held: totals.held,
                skipped: totals.skipped, excluded: logs[0].result_counts?.excluded ?? 0,
            }), 'success')
        } else if (totals.issues > 0) {
            pushToast(
                t('pages.imports.messages.importSuccessWithIssues', {
                    imported: totals.imported,
                    skipped: totals.skipped,
                    count: totals.issues,
                }),
                'error',
            )
        } else if (totals.overwritten > 0) {
            pushToast(
                t('pages.imports.messages.importSuccessWithOverwrites', {
                    imported: totals.imported,
                    skipped: totals.skipped,
                    overwritten: totals.overwritten,
                }),
                'success',
            )
        } else {
            pushToast(t('pages.imports.messages.importSuccess', { imported: totals.imported, skipped: totals.skipped }), 'success')
        }
    }

    const uploadMutation = useMutation({
        mutationFn: (variables: Parameters<typeof uploadMeteringFiles>[0] & { scope: typeof scope; generation: number }) => {
            assertWritable(variables.scope)
            return uploadMeteringFiles(variables)
        },
        onSuccess: handleUploadOutcomes,
    })

    function describeDeletionError(error: unknown): string {
        const data = (error as { response?: { data?: { code?: string } } })?.response?.data
        if (data?.code === 'overwrite_import_protected') return t('pages.imports.delete.overwriteProtected')
        if (data?.code === 'quarantine_replace_protected') return t('pages.imports.delete.quarantineProtected')
        return requestFailureMessage(error, t) ?? t('pages.imports.messages.deleteFailed')
    }

    function deletionSuccessMessage(result: { deleted_logs: number; deleted_readings: number; deleted_quarantined_readings?: number }): string {
        const quarantined = result.deleted_quarantined_readings ?? 0
        if (quarantined > 0) {
            return t('pages.imports.messages.deleteSuccessWithHeld', { count: result.deleted_logs, readings: result.deleted_readings, held: quarantined })
        }
        return t('pages.imports.messages.deleteSuccess', { count: result.deleted_logs, logs: result.deleted_logs, readings: result.deleted_readings })
    }

    // The mutation object changes every render. Keep cells mounted so focus can return to the opener.
    const { mutate: deleteImport, isPending: deletingImport } = useMutation({
        mutationFn: ({ id, scope: submittingScope }: { id: string; scope: typeof scope }) => {
            assertWritable(submittingScope, false)
            return deleteImportLog(id)
        },
        onSuccess: (result, variables) => {
            invalidateReadingQueries(queryClient)
            if (!isCurrent(variables.scope)) return
            if (protocolLog?.id === variables.id) {
                closeProtocol()
            }
            pushToast(deletionSuccessMessage(result), 'success')
        },
        onError: (error, variables) => {
            if (!isCurrent(variables.scope)) return
            pushToast(describeDeletionError(error), 'error')
        },
    })

    const bulkDeleteMutation = useMutation({
        // A destructive confirmation must never queue for reconnect.
        networkMode: 'always',
        retry: false,
        mutationFn: (variables: Parameters<typeof bulkDeleteImportLogs>[0] & { scope: typeof scope }) => {
            assertWritable(variables.scope)
            return bulkDeleteImportLogs(variables)
        },
        onSuccess: (result, variables) => {
            invalidateReadingQueries(queryClient)
            if (!isCurrent(variables.scope)) return
            closeBulkDeleteModal()
            closeProtocol()
            pushToast(deletionSuccessMessage(result), 'success')
        },
        onError: (error, variables) => {
            const uncertain = mayHaveCommitted(error)
            if (uncertain) invalidateReadingQueries(queryClient)
            if (!isCurrent(variables.scope)) return
            setBulkReview(null)
            setBulkDeleteError(describeDeletionError(error))
            if (!uncertain) void refetchLogs()
        },
    })

    const detectMutation = useMutation({
        mutationFn: detectCsvSettings,
    })

    const hasFiles = files.length > 0
    const canGoStep2 = hasFiles && !hasFileError && !!scopedZevId
    const hasPreview = previews.length > 0
    const confirmed = previews.length === files.length && previews.every(({ preview }) => !!preview?.confirmation)
    const missingMeters = useMemo(() => aggregateMissingMeters(previews), [previews])
    const missingMeteringPoints = missingMeters.count
    const previewOutdated = hasPreview && !previewStampMatches
    const previewIssueCount = countPreviewIssues(previews)
    const hasPreviewErrors = previewIssueCount > 0
    const canStartImport = source === 'csv'
        ? hasFiles && !hasFileError && hasPreview && !previewMutation.isPending && confirmed && previewStampMatches &&
            csvConfigValid && !hasPreviewErrors && missingMeteringPoints === 0 && !!scopedZevId
        : hasFiles && !hasFileError && !!scopedZevId
    const [historyFilters, setHistoryFilters] = useState<ColumnFiltersState>([])
    const importLogRows = useMemo(
        () =>
            importLogs.map((log) => ({
                ...log,
                created_display: formatDateTime(log.created_at, settings),
                filename_display: log.filename || '—',
                rows_total_display: log.rows_total ?? '—',
                zev_display: log.zev_name || log.zev || '—',
                imported_by_display: log.imported_by_display || '—',
            })),
        [importLogs, settings],
    )

    const importLogColumns = useMemo<ColumnDef<(typeof importLogRows)[number], unknown>[]>(
        () => {
            const columns: ColumnDef<(typeof importLogRows)[number], unknown>[] = [
            {
                accessorKey: 'created_at',
                header: t('pages.imports.columns.created'),
                cell: (ctx) => ctx.row.original.created_display,
            },
            {
                accessorKey: 'source',
                header: t('pages.imports.columns.source'),
                filterFn: 'equalsString',
                cell: (ctx) => {
                    const raw = String(ctx.row.original.source ?? '').toLowerCase()
                    if (raw === 'csv') return t('pages.imports.format.csv')
                    if (raw === 'sdatch') return t('pages.imports.format.sdatch')
                    return ctx.row.original.source
                },
            },
            {
                accessorKey: 'zev_display',
                header: t('pages.imports.columns.zev'),
            },
            {
                accessorKey: 'imported_by_display',
                header: t('pages.imports.columns.importedBy'),
            },
            {
                accessorKey: 'filename',
                header: t('pages.imports.columns.filename'),
                cell: (ctx) => ctx.row.original.filename_display,
            },
            {
                accessorKey: 'rows_total',
                header: t('pages.imports.columns.total'),
                meta: { numeric: true },
                cell: (ctx) => ctx.row.original.rows_total_display,
            },
            {
                accessorKey: 'rows_imported',
                header: t('pages.imports.columns.imported'),
                meta: { numeric: true },
            },
            {
                accessorKey: 'rows_skipped',
                header: t('pages.imports.columns.skipped'),
                meta: { numeric: true },
            },
            {
                id: 'protocol',
                header: t('pages.imports.columns.protocol'),
                enableSorting: false,
                cell: (ctx) => (
                    <IconActionButton label={t('pages.imports.actions.openProtocol')} onClick={() => openProtocol(ctx.row.original)}>
                        <FontAwesomeIcon icon={faEye} fixedWidth aria-hidden="true" />
                    </IconActionButton>
                ),
            },
            {
                id: 'actions',
                header: t('pages.imports.columns.actions'),
                enableSorting: false,
                cell: (ctx) => isImportLogDeletable(ctx.row.original) ? (
                    <ActionMenu
                        label={t('pages.imports.actions.rowActions')}
                        icon={<FontAwesomeIcon icon={faEllipsis} fixedWidth />}
                        iconOnly
                        items={[
                            {
                                key: 'delete',
                                label: t('pages.imports.actions.deleteImport'),
                                iconButtonLabel: `${t('pages.imports.actions.deleteImport')}: ${ctx.row.original.filename || formatDateTime(ctx.row.original.created_at, settings)}`,
                                icon: <FontAwesomeIcon icon={faTrash} fixedWidth />,
                                danger: true,
                                disabled: deletingImport || dialogLoading,
                                onClick: () => confirm({
                                    title: t('pages.imports.delete.singleTitle'),
                                    message: t('pages.imports.delete.singleMessage', {
                                        filename: ctx.row.original.filename || '—',
                                        createdAt: formatDateTime(ctx.row.original.created_at, settings),
                                    }),
                                    confirmText: t('pages.imports.delete.confirmAction'),
                                    isDangerous: true,
                                    onConfirm: () => {
                                        if (scope.canWrite && isCurrent(scope)) deleteImport({ id: ctx.row.original.id, scope })
                                    },
                                }),
                            },
                        ]}
                    />
                ) : null,
            },
        ]
            return canWriteSelectedCommunity ? columns : columns.filter((column) => column.id !== 'actions')
        },
        [t, settings, confirm, deleteImport, deletingImport, dialogLoading, canWriteSelectedCommunity, scope, isCurrent, openProtocol],
    )

    function clearDetection() {
        detectReqId.current += 1
        detectedFor.current = null
        setDetection({ status: 'idle' })
        setStandardInterval('')
        setTimestampPosition('start')
        setDailyInterval('15')
    }

    function runDetection(force: boolean) {
        if (source !== 'csv' || files.length === 0) return
        const signature = JSON.stringify(stampFilesOf(files))
        if (!force && detectedFor.current === signature) return
        detectedFor.current = signature
        setSelection(prev => prev.map(({ file, id }) => ({ file, id, units: {} })))
        setPreviewStamp(null)
        previewReqId.current += 1
        const reqId = ++detectReqId.current
        // Detection reads the first file; the others are assumed to share its layout.
        setDetection({ status: 'loading', fileName: files[0].name, fileCount: files.length })
        detectMutation.mutate(files[0], {
            onSuccess: (result) => {
                if (reqId !== detectReqId.current) return
                if (result.detected || (result.settings.format_profile === 'daily_15min' && result.settings.interval_minutes === null)) {
                    const next = settingsFromDetection(result)
                    setHasHeader(next.hasHeader)
                    setDelimiter(next.delimiter)
                    if (next.formatProfile !== 'standard') setEstimateRef('')
                    setFormatProfile(next.formatProfile)
                    setTimestampFormat(next.timestampFormat)
                    setTimestampTimezone(next.timestampTimezone)
                    if (next.formatProfile === 'daily_15min') setDailyInterval(next.intervalMinutes)
                    setStandardInterval('')
                    // Detection cannot tell the position: keep the user's choice unless they start over.
                    if (force || next.formatProfile === 'daily_15min') setTimestampPosition('start')
                    setValuesCount(next.valuesCount)
                    setColumnMap(next.columnMap)
                    setPreviewStamp(null)
                }
                setDetection({
                    status: 'done', fileName: files[0].name, fileCount: files.length, undetected: result.undetected,
                    unsupportedIntervalMinutes: result.unsupported_interval_minutes,
                    unitHint: result.unit_hint,
                })
            },
            onError: () => {
                if (reqId !== detectReqId.current) return
                setDetection({ status: 'failed' })
            },
        })
    }

    function resetWizard() {
        setEstimateRef('')
        wizardGeneration.current += 1
        clearDetection()
        previewReqId.current += 1
        const cfg = csvConfigFor(true, 'daily_15min')
        setWizardOpen(false)
        setWizardStep(1)
        setSource('csv')
        setSelection([])
        setHasHeader(true)
        setDelimiter(cfg.delimiter)
        setFormatProfile('daily_15min')
        setTimestampFormat('%d.%m.%Y')
        setTimestampTimezone('Europe/Zurich')
        setValuesCount('96')
        setOverwriteExisting(false)
        setColumnMap(cfg.columnMap)
        setPreviewStamp(null)
    }

    function closeBulkDeleteModal() {
        setShowBulkDeleteModal(false)
        setBulkDeleteMode('period')
        setBulkDeleteFrom('')
        setBulkDeleteTo('')
        setBulkReview(null)
        setBulkDeleteError(null)
    }

    const resetWriteDialogs = useEffectEvent(() => {
        resetWizard()
        closeBulkDeleteModal()
        closeProtocol()
        cancelConfirmation()
    })
    useEffect(() => {
        if (scopeLoading) return
        if (dialogScope.current && dialogScope.current !== scope) resetWriteDialogs()
        dialogScope.current = scope
    }, [scope, scopeLoading])

    function handleSourceChange(nextSource: 'csv' | 'sdatch') {
        clearDetection()
        setEstimateRef('')
        setSource(nextSource)
        setSelection([])
        setPreviewStamp(null)
        setWizardStep(1)
    }

    function resetUnits() {
        // The file default still applies, but a new mapping can change stream identities.
        setSelection(prev => prev.map(item => ({
            ...item,
            units: { sourceUnit: item.units.sourceUnit },
            result: item.result && { fileName: item.file.name, preview: null, error: null },
        })))
        setPreviewStamp(null)
        previewReqId.current += 1
        setDetection((prev) => prev.status === 'done' ? { ...prev, unitHint: null } : prev)
    }

    function handleFormatProfileChange(nextProfile: CsvFormatProfile) {
        resetUnits()
        setEstimateRef('')
        setFormatProfile(nextProfile)
        setStandardInterval('')
        setTimestampPosition('start')
        const cfg = csvConfigFor(hasHeader, nextProfile)
        setDelimiter(cfg.delimiter)
        setColumnMap(cfg.columnMap)
        setPreviewStamp(null)
    }

    function retainFiles(original: File[], keep: (index: number) => boolean) {
        previewReqId.current += 1
        detectReqId.current += 1
        const retained = original.filter((_, i) => keep(i))
        const remaining = stampFilesOf(retained)
        if (detectedFor.current && detection.status !== 'loading') detectedFor.current = JSON.stringify(remaining)
        setDetection({ status: 'idle' })
        setSelection(prev => prev.filter((_, i) => keep(i)))
        setPreviewStamp(prev => prev && retained.length
            ? { ...prev, files: remaining, fileUnits: prev.fileUnits?.filter((_, i) => keep(i)) }
            : null)
        return retained
    }

    function handleRemoveFile(index: number) {
        retainFiles(files, i => i !== index)
    }

    function handleHasHeaderChange(nextHasHeader: boolean) {
        resetUnits()
        setHasHeader(nextHasHeader)
        const cfg = csvConfigFor(nextHasHeader, formatProfile)
        setDelimiter(cfg.delimiter)
        setColumnMap(cfg.columnMap)
    }

    function handleFileChange(event: React.ChangeEvent<HTMLInputElement>) {
        // File metadata is not an identity: a replacement can have the same
        // name, size and modification time but different contents.
        previewReqId.current += 1
        clearDetection()
        setPreviewStamp(null)
        setEstimateRef('')
        const picked = Array.from(event.target.files ?? [])
        const accepted = picked.filter((file) => !isLegacyExcel(file.name))
        if (accepted.length < picked.length) {
            pushToast(t('pages.imports.wizard.xlsRejected'), 'error')
        }
        if (accepted.length === 0) event.target.value = ''
        setSelection(accepted.map(file => ({ file, id: ++nextFileId.current, units: {} })))
    }

    function handleNextStep(event: FormEvent<HTMLFormElement>) {
        event.preventDefault()
        if (!hasFiles || hasFileError) {
            pushToast(t('pages.imports.messages.chooseFileFirst'), 'error')
            return
        }
        if (!scopedZevId) {
            pushToast(t('pages.imports.messages.selectZevFirst'), 'error')
            return
        }
        setWizardStep(2)
        runDetection(false)
    }

    function copyMissingMeterIds() {
        const ids = missingMeters.ids
        if (ids.length === 0) {
            pushToast(t('pages.imports.preview.copyMissingIdsFailed'), 'error')
            return
        }
        void copyToClipboard(ids.join('\n')).then((ok) => {
            if (ok) pushToast(t('pages.imports.preview.copiedMissingIds', { count: ids.length }), 'success')
            else pushToast(t('pages.imports.preview.copyMissingIdsFailed'), 'error')
        })
    }

    function downloadMissingMeterIds() {
        const ids = missingMeters.ids
        if (ids.length === 0) return
        downloadBlob(new Blob([ids.join('\n')], { type: 'text/plain' }), 'missing-meter-ids.txt')
    }

    function loadPreview() {
        if (previewInFlight.current) return
        if (!hasFiles || hasFileError) {
            pushToast(t('pages.imports.messages.chooseFileFirst'), 'error')
            return
        }
        if (!scopedZevId) {
            pushToast(t('pages.imports.messages.selectZevForCsv'), 'error')
            return
        }
        if (!csvSettings) {
            pushToast(t('pages.imports.messages.fixConfigFirst'), 'error')
            return
        }
        const stamp = currentStamp!
        const reqId = ++previewReqId.current
        const sameSettings = previewStamp && previewStampsEqual({ ...previewStamp, fileUnits }, stamp)
        const refresh = files.flatMap((_, i) => {
            const preserve = sameSettings && previews[i]?.pendingReplay &&
                JSON.stringify(previewStamp.fileUnits?.[i]) === JSON.stringify(fileUnits[i])
            return preserve ? [] : [i]
        })
        if (!refresh.length) {
            pushToast(t('pages.imports.units.retry'), 'info')
            return
        }
        previewInFlight.current = true
        previewMutation.mutate(
            {
                ...csvSettings,
                files: refresh.map(i => files[i]),
                fileUnits: refresh.map(i => fileUnits[i]),
            },
            {
                onSuccess: (outcomes) => {
                    if (reqId !== previewReqId.current) return
                    const loaded = [...previews]
                    const needsEnd = formatProfile === 'standard' && timestampPosition === 'end'
                    outcomes.forEach((outcome, i) => {
                        if (needsEnd && outcome.value && outcome.value.timestamp_position !== 'end') {
                            loaded[refresh[i]] = { fileName: outcome.file.name, preview: null, error: t('pages.imports.messages.endUnsupported') }
                            return
                        }
                        loaded[refresh[i]] = {
                            fileName: outcome.file.name,
                            preview: outcome.value,
                            error: outcome.value ? null : describeUploadError(outcome.error, t('pages.imports.messages.previewFailed')),
                        }
                    })
                    setSelection(prev => prev.map((item, i) => ({ ...item, result: loaded[i] })))
                    setPreviewStamp(stamp)
                    const issues = countPreviewIssues(loaded)
                    if (issues > 0) {
                        pushToast(t('pages.imports.messages.previewLoadedWithIssues', { count: issues }), 'error')
                    } else {
                        pushToast(t('pages.imports.messages.previewLoaded'), 'success')
                    }
                },
            },
        )
    }

    function startImport() {
        if (!canWriteSelectedCommunity) {
            pushToast(t('common.error'), 'error')
            return
        }
        if (!hasFiles || hasFileError) {
            pushToast(t('pages.imports.messages.chooseFileFirst'), 'error')
            return
        }
        if (!scopedZevId) {
            pushToast(t(source === 'csv' ? 'pages.imports.messages.selectZevForCsv' : 'pages.imports.messages.selectZevForSdatch'), 'error')
            return
        }

        if (source === 'csv') {
            if (!hasPreview || !previewStampMatches) {
                pushToast(t('pages.imports.messages.loadPreviewFirst'), 'error')
                return
            }
            if (hasPreviewErrors) {
                pushToast(t('pages.imports.messages.previewLoadedWithIssues', { count: previewIssueCount }), 'error')
                return
            }
            if (missingMeteringPoints > 0) {
                pushToast(t('pages.imports.messages.createMissingMetersFirst'), 'error')
                return
            }
            if (!csvSettings) {
                pushToast(t('pages.imports.messages.fixConfigFirst'), 'error')
                return
            }
            if (!confirmed) return
            const doUpload = () => {
                if (!scope.canWrite || !isCurrent(scope)) return
                uploadMutation.mutate({
                    scope,
                    generation: wizardGeneration.current,
                    source,
                    ...csvSettings,
                    fileUnits,
                    confirmations: previews.map(({ preview }) => preview?.confirmation ?? ''),
                })
            }
            if (overwriteExisting) {
                const existingCount = previews.reduce((sum, entry) => sum + (entry.preview?.summary.readings_existing ?? 0), 0)
                // One file is named; several are counted, so the message stays short.
                const multiple = files.length > 1
                const withCount = existingCount > 0
                const messageKey = multiple
                    ? (withCount ? 'pages.imports.wizard.overwriteConfirmMessageMultiWithCount' : 'pages.imports.wizard.overwriteConfirmMessageMulti')
                    : (withCount ? 'pages.imports.wizard.overwriteConfirmMessageWithCount' : 'pages.imports.wizard.overwriteConfirmMessage')
                const summary = t(messageKey, {
                    zevName: selectedZev?.name ?? scopedZevId,
                    filename: files[0].name,
                    files: files.length,
                    count: existingCount,
                })
                confirm({
                    title: t('pages.imports.wizard.overwriteConfirmTitle'),
                    message: `${summary} ${t('pages.imports.wizard.overwriteConfirmConsequences')}`,
                    confirmText: t('pages.imports.wizard.overwriteConfirmAction'),
                    isDangerous: true,
                    onConfirm: doUpload,
                })
                return
            }
            doUpload()
            return
        }

        uploadMutation.mutate({ source, zevId: scopedZevId, files, scope, generation: wizardGeneration.current })
    }

    const bulkDeleteScopeLogs = useMemo(() => {
        if (bulkDeleteMode === 'all') return importLogs
        // Table search/filter never narrows deletion: the scope must come
        // from exactly the backend scope (ZEV + dates). Both sides compare
        // instants in the same half-open range of Swiss civil days.
        if (!bulkDeleteFrom || !bulkDeleteTo) return []
        const start = businessDayStartMs(bulkDeleteFrom)
        const end = businessDayStartMs(nextIsoDate(bulkDeleteTo))
        return importLogs.filter((log) => {
            const createdAt = new Date(log.created_at).getTime()
            return createdAt >= start && createdAt < end
        })
    }, [bulkDeleteMode, bulkDeleteFrom, bulkDeleteTo, importLogs])

    const historyUnavailable = isError || isPaused
    const bulkPending = bulkDeleteMutation.isPending && bulkReview?.scope === scope
    const bulkBatches = useMemo(() => {
        const batches = new Map<string, string>()
        for (const { id, batch_id } of bulkDeleteScopeLogs) {
            // Offset pagination can repeat a log when a new import arrives between pages.
            if (!id || !batch_id || batches.has(id)) return null
            batches.set(id, batch_id)
        }
        return batches
    }, [bulkDeleteScopeLogs])

    // A background history refresh must never silently change an armed selection.
    const reviewChanged = useMemo(() => {
        if (!bulkReview) return false
        return bulkReview.scope !== scope || !bulkBatches || bulkBatches.size !== bulkReview.imports.length ||
            bulkReview.imports.some(({ id, batch_id }) => bulkBatches.get(id) !== batch_id)
    }, [bulkReview, bulkBatches, scope])
    useEffect(() => {
        // Scope changes already close the dialog. Never carry a warning into another community.
        if (reviewChanged && bulkReview?.scope === scope && !bulkPending) {
            setBulkReview(null)
            setBulkDeleteError(t('pages.imports.delete.selectionChanged'))
        }
    }, [reviewChanged, bulkReview, scope, bulkPending, t])

    // A billable or held replacement blocks the entire reviewed selection.
    const bulkDeleteProtectedLogs = useMemo(
        () => bulkDeleteScopeLogs.filter((log) => !isImportLogDeletable(log)),
        [bulkDeleteScopeLogs],
    )
    const bulkDeleteProtectedExamples = useMemo(
        () =>
            bulkDeleteProtectedLogs.slice(0, 5).map(
                (log) => [log.filename, formatDateTime(log.created_at, settings)].filter(Boolean).join(' — '),
            ),
        [bulkDeleteProtectedLogs, settings],
    )

    function submitBulkDelete() {
        if (bulkDeleteMode === 'period' && (!bulkDeleteFrom || !bulkDeleteTo)) {
            pushToast(t('pages.imports.messages.deleteDatesRequired'), 'error')
            return
        }
        if (!bulkBatches) {
            setBulkDeleteError(t('pages.imports.delete.reviewRequired'))
            void refetchLogs()
            return
        }
        setBulkDeleteError(null)
        setBulkReview({ scope, imports: Array.from(bulkBatches, ([id, batch_id]) => ({ id, batch_id })) })
    }

    function confirmBulkDelete() {
        if (!bulkReview || reviewChanged || bulkPending || historyUnavailable || isFetching || bulkDeleteProtectedLogs.length) return
        bulkDeleteMutation.mutate({
            scope: bulkReview.scope,
            reviewedImports: bulkReview.imports,
            mode: bulkDeleteMode,
            dateFrom: bulkDeleteMode === 'period' ? bulkDeleteFrom : undefined,
            dateTo: bulkDeleteMode === 'period' ? bulkDeleteTo : undefined,
            zevId: selectedZevId,
        })
    }

    if (isLoading)
        return <PageSkeleton variant="table" />
    if (isError && (!showBulkDeleteModal || !data || isAccessLost(logsError)))
        return (
            <div className="page-stack plain-feedback">
                <Notice tone="error" onRetry={() => void refetchLogs()} isRetrying={isFetching}>
                    {t('pages.imports.loadFailed')}
                    {logsErrorMessage ? ` — ${logsErrorMessage}` : ''}
                </Notice>
            </div>
        )

    return (
        <div className="page-stack plain-feedback">
            {wizardOpen && (
                <ImportWizardModal
                step={wizardStep}
                source={source}
                files={files}
                fileErrors={fileErrors}
                selection={selection}
                onUnitsChange={(index, units) => {
                    previewReqId.current += 1
                    setSelection(prev => prev.map((item, i) => {
                        if (index === null) return { ...item, units: { ...item.units, sourceUnit: units.sourceUnit } }
                        return i === index ? { ...item, units } : item
                    }))
                }}
                hasHeader={hasHeader}
                delimiter={delimiter}
                delimiterError={delimiterError}
                formatProfile={formatProfile}
                timestampFormat={timestampFormat}
                timestampFormatError={timestampFormatError}
                timestampTimezone={timestampTimezone}
                estimateRef={estimateRef}
                estimateRefError={estimateRefError}
                onEstimateRefChange={value => {
                    setEstimateRef(value)
                    if (value) {
                        setSelection(prev => prev.map(item => ({ ...item, units: { ...item.units, autumnHour: undefined } })))
                    }
                }}
                timestampPosition={timestampPosition}
                intervalMinutes={intervalMinutes}
                intervalMinutesError={intervalMinutesError}
                valuesCount={valuesCount}
                valuesCountError={valuesCountError}
                overwriteExisting={overwriteExisting}
                columnMap={columnMap}
                previews={previews}
                detection={detection}
                onRedetect={() => runDetection(true)}
                missingMeterIds={missingMeters.ids}
                previewOutdated={previewOutdated}
                previewLoading={previewMutation.isPending}
                missingMeteringPoints={missingMeteringPoints}
                scopedZevId={scopedZevId ?? ''}
                selectedZevName={selectedZev?.name ?? null}
                canGoStep2={canGoStep2}
                canStartImport={canStartImport}
                csvConfigValid={csvConfigValid}
                uploadPending={uploadMutation.isPending}
                navigationBypassRef={protocolNavigationBypass}
                onClose={resetWizard}
                onSourceChange={handleSourceChange}
                onFileChange={handleFileChange}
                onRemoveFile={handleRemoveFile}
                onHasHeaderChange={handleHasHeaderChange}
                onDelimiterChange={(next) => { resetUnits(); setDelimiter(next) }}
                onFormatProfileChange={handleFormatProfileChange}
                onTimestampFormatChange={setTimestampFormat}
                onTimestampTimezoneChange={setTimestampTimezone}
                onTimestampPositionChange={setTimestampPosition}
                onIntervalMinutesChange={formatProfile === 'standard' ? setStandardInterval : setDailyInterval}
                onValuesCountChange={setValuesCount}
                onColumnMapChange={(patch) => {
                    resetUnits()
                    setColumnMap((prev) => ({ ...prev, ...patch }))
                }}
                onOverwriteChange={setOverwriteExisting}
                onSubmitStep1={handleNextStep}
                onBackToStep1={() => setWizardStep(1)}
                onLoadPreview={loadPreview}
                onStartImport={startImport}
                onCopyMissingIds={copyMissingMeterIds}
                onDownloadMissingIds={downloadMissingMeterIds}
            />
            )}

            {requestedImportMissing && (
                <p className="warning-banner">{t('pages.imports.requestedImportMissing')}</p>
            )}

            {selectedZevId && selectedZev?.id === selectedZevId && user && !scopeLoading && (
                <SdatInboxPanel
                    key={`${user.id}:${selectedZevId}:${canSubmitSdat}`}
                    zevId={selectedZevId} accountId={user.id} canWrite={canSubmitSdat}
                    importLogs={importLogs} onOpenProtocol={openProtocol}
                />
            )}

            <ImportHistoryTable
                rows={importLogRows}
                columns={importLogColumns}
                getRowId={(row) => row.id}
                filters={historyFilters}
                onFiltersChange={setHistoryFilters}
                onNewImport={canWriteSelectedCommunity ? () => setWizardOpen(true) : undefined}
                onDeleteImports={canWriteSelectedCommunity && selectedZevId && !scopeLoading ? () => setShowBulkDeleteModal(true) : undefined}
            />

            <BulkDeleteModal
                open={showBulkDeleteModal}
                navigationBypassRef={protocolNavigationBypass}
                mode={bulkDeleteMode}
                dateFrom={bulkDeleteFrom}
                dateTo={bulkDeleteTo}
                armed={!!bulkReview && (!reviewChanged || bulkPending)}
                error={bulkDeleteError}
                matchingLogs={bulkDeleteScopeLogs}
                refreshing={isFetching}
                refreshFailed={historyUnavailable}
                onRetry={() => void refetchLogs()}
                visibleCount={bulkPending && bulkReview ? bulkReview.imports.length : bulkDeleteScopeLogs.length}
                protectedCount={bulkPending ? 0 : bulkDeleteProtectedLogs.length}
                protectedExamples={bulkDeleteProtectedExamples}
                pending={bulkPending}
                zevName={selectedZev?.name ?? selectedZevId}
                onClose={closeBulkDeleteModal}
                onModeChange={(value) => { setBulkDeleteError(null); setBulkDeleteMode(value) }}
                onDateFromChange={(value) => { setBulkDeleteError(null); setBulkDeleteFrom(value) }}
                onDateToChange={(value) => { setBulkDeleteError(null); setBulkDeleteTo(value) }}
                onReview={submitBulkDelete}
                onBack={() => setBulkReview(null)}
                onConfirm={confirmBulkDelete}
            />

            <ImportProtocolModal
                log={protocolLog}
                onClose={closeProtocol}
                focusCorrections={linkedProtocol}
                correctionPeriod={correctionPeriod ?? undefined}
            />

            {dialog && (
                <ConfirmDialog {...dialog} isLoading={dialogLoading} onConfirm={handleConfirm} onCancel={handleCancel} />
            )}
        </div>
    )
}
