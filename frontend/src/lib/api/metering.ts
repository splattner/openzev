import type {
  AnalysisScope,
  AnalysisSeries,
  ChartDataPoint,
  CsvDetectResult,
  DataQualityStatusResponse,
  HeldMeteringPage,
  HourlyProfileResponse,
  ImportDeletionResult,
  ImportLog,
  ImportPreviewResult,
  ImportTimestampTimezone,
  MeteringDashboardSummary,
  RawMeteringDailyRow,
  RawMeteringReading,
  SavingsEstimate,
  SavingsParams,
} from '../../types/api'
import { api } from './client'
import { fetchAllPages } from './pagination'

export async function fetchImportLogs(): Promise<ImportLog[]> {
  return fetchAllPages<ImportLog>('/metering/import-logs/')
}

/**
 * One import log with its recorded correction history. The list endpoint leaves
 * `reading_changes` out, so the protocol fetches this when it opens.
 */
export async function fetchImportLog(id: string): Promise<ImportLog> {
  const { data } = await api.get<ImportLog>(`/metering/import-logs/${id}/`)
  return data
}

export async function deleteImportLog(id: string): Promise<ImportDeletionResult> {
  const { data } = await api.delete<ImportDeletionResult>(`/metering/import-logs/${id}/`)
  return data
}

export async function bulkDeleteImportLogs(payload: {
  mode: 'all' | 'period'
  dateFrom?: string
  dateTo?: string
  zevId?: string
}): Promise<ImportDeletionResult> {
  const { data } = await api.post<ImportDeletionResult>('/metering/import-logs/bulk-delete/', {
    mode: payload.mode,
    date_from: payload.dateFrom,
    date_to: payload.dateTo,
    zev_id: payload.zevId,
  })
  return data
}

export type UploadMeteringFilePayload = {
  source: 'csv' | 'sdatch'
  zevId: string
  file: File
  columnMap?: {
    meter_id?: string
    timestamp?: string
    energy_kwh?: string
    direction?: string
    energy_start?: string
  }
  hasHeader?: boolean
  delimiter?: string
  formatProfile?: 'standard' | 'daily_15min'
  timestampFormat?: string
  timestampTimezone?: ImportTimestampTimezone
  intervalMinutes?: number
  valuesCount?: number
  overwriteExisting?: boolean
}

export async function uploadMeteringFile(payload: UploadMeteringFilePayload): Promise<ImportLog> {
  const formData = new FormData()
  formData.append('zev_id', payload.zevId)
  formData.append('file', payload.file)
  if (payload.columnMap && payload.source === 'csv') {
    if (payload.columnMap.meter_id) formData.append('col_meter_id', payload.columnMap.meter_id)
    if (payload.columnMap.timestamp) formData.append('col_timestamp', payload.columnMap.timestamp)
    if (payload.columnMap.energy_kwh) formData.append('col_energy_kwh', payload.columnMap.energy_kwh)
    if (payload.columnMap.direction) formData.append('col_direction', payload.columnMap.direction)
    if (payload.columnMap.energy_start) formData.append('col_energy_start', payload.columnMap.energy_start)
    formData.append('has_header', String(payload.hasHeader ?? true))
    formData.append('delimiter', payload.delimiter ?? ',')
    formData.append('format_profile', payload.formatProfile ?? 'standard')
    if (payload.timestampFormat) formData.append('timestamp_format', payload.timestampFormat)
    if (payload.timestampTimezone) formData.append('timestamp_timezone', payload.timestampTimezone)
    if (payload.intervalMinutes != null) formData.append('interval_minutes', String(payload.intervalMinutes))
    if (payload.valuesCount != null) formData.append('values_count', String(payload.valuesCount))
    formData.append('overwrite_existing', String(payload.overwriteExisting ?? false))
  }

  const { data } = await api.post<ImportLog>(
    `/metering/import/${payload.source}/`,
    formData,
    { headers: { 'Content-Type': 'multipart/form-data' } },
  )
  return data
}

export type PreviewCsvImportPayload = {
  file: File
  zevId: string
  columnMap?: {
    meter_id?: string
    timestamp?: string
    energy_kwh?: string
    direction?: string
    energy_start?: string
  }
  hasHeader?: boolean
  delimiter?: string
  formatProfile?: 'standard' | 'daily_15min'
  timestampFormat?: string
  timestampTimezone?: ImportTimestampTimezone
  intervalMinutes?: number
  valuesCount?: number
  overwriteExisting?: boolean
}

export async function previewCsvImport(payload: PreviewCsvImportPayload): Promise<ImportPreviewResult> {
  const formData = new FormData()
  formData.append('file', payload.file)
  formData.append('zev_id', payload.zevId)
  formData.append('overwrite_existing', String(payload.overwriteExisting ?? false))
  if (payload.columnMap) {
    if (payload.columnMap.meter_id) formData.append('col_meter_id', payload.columnMap.meter_id)
    if (payload.columnMap.timestamp) formData.append('col_timestamp', payload.columnMap.timestamp)
    if (payload.columnMap.energy_kwh) formData.append('col_energy_kwh', payload.columnMap.energy_kwh)
    if (payload.columnMap.direction) formData.append('col_direction', payload.columnMap.direction)
    if (payload.columnMap.energy_start) formData.append('col_energy_start', payload.columnMap.energy_start)
  }
  formData.append('has_header', String(payload.hasHeader ?? true))
  formData.append('delimiter', payload.delimiter ?? ',')
  formData.append('format_profile', payload.formatProfile ?? 'standard')
  if (payload.timestampFormat) formData.append('timestamp_format', payload.timestampFormat)
  if (payload.timestampTimezone) formData.append('timestamp_timezone', payload.timestampTimezone)
  if (payload.intervalMinutes != null) formData.append('interval_minutes', String(payload.intervalMinutes))
  if (payload.valuesCount != null) formData.append('values_count', String(payload.valuesCount))

  const { data } = await api.post<ImportPreviewResult>('/metering/import/preview-csv/', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
  return data
}

/** Ask the backend which import settings fit the file (advisory, reads no data). */
export async function detectCsvSettings(file: File): Promise<CsvDetectResult> {
  const formData = new FormData()
  formData.append('file', file)
  const { data } = await api.post<CsvDetectResult>('/metering/import/detect-csv/', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
  return data
}

/** Outcome of one file in a multi-file request; `error` is set when it failed. */
export type BatchFileOutcome<T> = { file: File; value: T | null; error: unknown }

// The backend takes one file per request and records one import log per file,
// so a batch is a sequence of single-file calls. They run one after another
// (not in parallel): each file is its own transaction and a burst would trip
// the per-user import throttle for no gain. A failing file never stops the rest.
async function runPerFile<T>(files: File[], run: (file: File) => Promise<T>): Promise<BatchFileOutcome<T>[]> {
  const outcomes: BatchFileOutcome<T>[] = []
  for (const file of files) {
    try {
      outcomes.push({ file, value: await run(file), error: null })
    } catch (error) {
      outcomes.push({ file, value: null, error })
    }
  }
  return outcomes
}

export function previewCsvImports(
  payload: Omit<PreviewCsvImportPayload, 'file'> & { files: File[] },
): Promise<BatchFileOutcome<ImportPreviewResult>[]> {
  const { files, ...shared } = payload
  return runPerFile(files, (file) => previewCsvImport({ ...shared, file }))
}

export function uploadMeteringFiles(
  payload: Omit<UploadMeteringFilePayload, 'file'> & { files: File[] },
): Promise<BatchFileOutcome<ImportLog>[]> {
  const { files, ...shared } = payload
  return runPerFile(files, (file) => uploadMeteringFile({ ...shared, file }))
}

export async function fetchChartData(params: {
  /** Exactly one of meteringPoint / zevId — the latter aggregates every metering point in that ZEV (#650). */
  meteringPoint?: string
  zevId?: string
  dateFrom?: string
  dateTo?: string
  bucket?: 'day' | 'hour' | 'month'
}): Promise<ChartDataPoint[]> {
  const { data } = await api.get<ChartDataPoint[]>('/metering/readings/chart-data/', {
    params: {
      metering_point: params.meteringPoint,
      zev_id: params.zevId,
      date_from: params.dateFrom,
      date_to: params.dateTo,
      bucket: params.bucket ?? 'day',
    },
  })
  return data
}

/** Compact per-day summary (no individual readings) for the raw-data overview table. */
export async function fetchRawMeteringData(params: {
  meteringPoint: string
  dateFrom?: string
  dateTo?: string
}): Promise<RawMeteringDailyRow[]> {
  const { data } = await api.get<RawMeteringDailyRow[]>('/metering/readings/raw-data/', {
    params: {
      metering_point: params.meteringPoint,
      date_from: params.dateFrom,
      date_to: params.dateTo,
    },
  })
  return data
}

export async function fetchRawReadingsCsv(params: {
  meteringPoint: string
  dateFrom: string
  dateTo: string
  signal: AbortSignal
}): Promise<Blob> {
  const { data } = await api.get<Blob>('/metering/readings/raw-data-csv/', {
    params: {
      metering_point: params.meteringPoint,
      date_from: params.dateFrom,
      date_to: params.dateTo,
    },
    headers: { Accept: 'text/csv' },
    responseType: 'blob',
    signal: params.signal,
  })
  return data
}

/** Individual readings for a single day, fetched lazily when a day row is expanded. */
export async function fetchRawMeteringDay(params: {
  meteringPoint: string
  date: string
}): Promise<RawMeteringReading[]> {
  const { data } = await api.get<RawMeteringReading[]>('/metering/readings/raw-data/', {
    params: {
      metering_point: params.meteringPoint,
      date: params.date,
    },
  })
  return data
}

/**
 * One page of held (quarantined) observations, scoped to a meter and period or
 * to a single import. Never part of an accepted-energy total.
 */
export async function fetchHeldMeteringReadings(params: {
  meteringPoint?: string
  dateFrom?: string
  dateTo?: string
  importBatch?: string
  page?: number
}): Promise<HeldMeteringPage> {
  const { data } = await api.get<HeldMeteringPage>(
    '/metering/held-readings/',
    {
      params: {
        metering_point: params.meteringPoint,
        date_from: params.dateFrom,
        date_to: params.dateTo,
        import_batch: params.importBatch,
        page: params.page,
      },
    },
  )
  return data
}

export async function fetchSavings(params: SavingsParams, signal: AbortSignal): Promise<SavingsEstimate> {
  const { data } = await api.get<SavingsEstimate>('/metering/readings/savings/', { params, signal })
  return data
}

export async function fetchMeteringDashboardSummary(params?: {
  dateFrom?: string
  dateTo?: string
  bucket?: 'day' | 'hour' | 'month'
  zevId?: string
  participantId?: string
}): Promise<MeteringDashboardSummary> {
  const { data } = await api.get<MeteringDashboardSummary>('/metering/readings/dashboard-summary/', {
    params: {
      date_from: params?.dateFrom,
      date_to: params?.dateTo,
      bucket: params?.bucket ?? 'day',
      zev_id: params?.zevId,
      participant_id: params?.participantId,
    },
  })
  return data
}

export async function fetchAnalysisSeries(
  zev: string, scope: AnalysisScope, period: { from: string; to: string },
  granularity: 'hour' | 'day', signal: AbortSignal, participant?: string,
) {
  const direction = scope === 'zev' && granularity === 'hour' ? undefined : 'in'
  const { data } = await api.get<AnalysisSeries>('/analytics/series/', {
    params: { zev, ...period, group_by: scope, participant, direction, granularity },
    signal,
  })
  return data
}

export async function fetchHourlyProfile(params: {
  dateFrom: string
  dateTo: string
  zevId?: string
  participantId?: string
}): Promise<HourlyProfileResponse> {
  const { data } = await api.get<HourlyProfileResponse>('/metering/readings/hourly-profile/', {
    params: {
      date_from: params.dateFrom,
      date_to: params.dateTo,
      zev_id: params.zevId,
      participant_id: params.participantId,
    },
  })
  return data
}

export async function fetchMeteringDataQualityStatus(params: {
  dateFrom: string
  dateTo: string
  zevId?: string
  meteringPointId?: string
}): Promise<DataQualityStatusResponse> {
  const queryParams = new URLSearchParams({
    date_from: params.dateFrom,
    date_to: params.dateTo,
  })
  if (params.zevId) {
    queryParams.set('zev_id', params.zevId)
  }
  if (params.meteringPointId) {
    queryParams.set('metering_point', params.meteringPointId)
  }

  const { data } = await api.get<DataQualityStatusResponse>(`/metering/readings/data-quality-status/?${queryParams.toString()}`)
  return data
}
