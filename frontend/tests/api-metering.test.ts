import MockAdapter from 'axios-mock-adapter'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  bulkDeleteImportLogs,
  detectCsvSettings,
  fetchChartData,
  fetchMeteringDataQualityStatus,
  previewCsvImport,
  previewCsvImports,
  uploadMeteringFile,
  uploadMeteringFiles,
} from '../src/lib/api/metering'
import { api } from '../src/lib/api/client'

describe('metering api module', () => {
  let apiMock: MockAdapter

  beforeEach(() => {
    apiMock = new MockAdapter(api)
  })

  afterEach(() => {
    apiMock.restore()
    vi.restoreAllMocks()
  })

  it('maps bulk delete payload fields to backend shape', async () => {
    const reviewedImports = [{ id: 'log-1', batch_id: 'batch-1' }]
    apiMock.onPost('/metering/import-logs/bulk-delete/').reply((config) => {
      const payload = JSON.parse(config.data as string)
      expect(payload).toEqual({
        mode: 'reviewed_period',
        date_from: '2026-01-01',
        date_to: '2026-01-31',
        zev_id: 'zev-1',
        reviewed_imports: reviewedImports,
      })
      return [200, { deleted_logs: 1, deleted_readings: 120 }]
    })

    const result = await bulkDeleteImportLogs({
      mode: 'period',
      dateFrom: '2026-01-01',
      dateTo: '2026-01-31',
      zevId: 'zev-1',
      reviewedImports,
    })

    expect(result).toEqual({ deleted_logs: 1, deleted_readings: 120 })
  })

  it.each(['period', 'all'] as const)('never falls back to an unreviewed %s deletion on an older server', async mode => {
    apiMock.onPost('/metering/import-logs/bulk-delete/').reply(config => {
      expect(config.timeout).toBe(60_000)
      expect(config.skipAuthReplay).toBe(true)
      const payload = JSON.parse(config.data)
      expect(payload.mode).toBe(`reviewed_${mode}`)
      return [400, { error: 'Unsupported deletion mode.' }]
    })
    await expect(bulkDeleteImportLogs({
      mode, dateFrom: '2026-01-01', dateTo: '2026-01-31', reviewedImports: [{ id: 'a', batch_id: 'b' }],
    })).rejects.toMatchObject({ response: { status: 400 } })
    expect(apiMock.history.post).toHaveLength(1)
  })

  it('builds quality-status query string with optional filters', async () => {
    apiMock.onGet(/\/metering\/readings\/data-quality-status\/\?.*/).reply((config) => {
      expect(config.url).toContain('date_from=2026-01-01')
      expect(config.url).toContain('date_to=2026-01-31')
      expect(config.url).toContain('zev_id=zev-1')
      expect(config.url).toContain('metering_point=mp-1')
      return [200, { overall_status: 'ok', days: [] }]
    })

    const result = await fetchMeteringDataQualityStatus({
      dateFrom: '2026-01-01',
      dateTo: '2026-01-31',
      zevId: 'zev-1',
      meteringPointId: 'mp-1',
    })

    expect(result.overall_status).toBe('ok')
  })

  it('requests chart data for a single metering point', async () => {
    apiMock.onGet('/metering/readings/chart-data/').reply((config) => {
      expect(config.params).toEqual({
        metering_point: 'mp-1',
        zev_id: undefined,
        date_from: '2026-01-01',
        date_to: '2026-01-31',
        bucket: 'day',
      })
      return [200, [{ bucket: '2026-01-01T00:00:00+00:00', in_kwh: 1, out_kwh: 0 }]]
    })

    const result = await fetchChartData({
      meteringPoint: 'mp-1',
      dateFrom: '2026-01-01',
      dateTo: '2026-01-31',
    })

    expect(result).toHaveLength(1)
  })

  it('requests chart data aggregated by zevId instead of a single meter (#650)', async () => {
    apiMock.onGet('/metering/readings/chart-data/').reply((config) => {
      expect(config.params).toEqual({
        metering_point: undefined,
        zev_id: 'zev-1',
        date_from: '2026-01-01',
        date_to: '2026-01-31',
        bucket: 'hour',
      })
      return [200, []]
    })

    await fetchChartData({
      zevId: 'zev-1',
      dateFrom: '2026-01-01',
      dateTo: '2026-01-31',
      bucket: 'hour',
    })
  })

  it('pairs units and signed approvals by file position even when names match', async () => {
    const files = ['a', 'b'].map(text => new File([text], 'export.csv'))
    const shared = {
      files, zevId: 'z', intervalMinutes: 30,
      fileUnits: [{ sourceUnit: 'average_kw' as const, seriesUnits: { out: 'interval_kwh' as const } },
        { sourceUnit: 'interval_kwh' as const }],
    }
    apiMock.onPost().reply(200, {})
    await previewCsvImports(shared)
    await uploadMeteringFiles({ ...shared, source: 'csv', confirmations: ['first', 'second'] })
    const fields = (key: string) => apiMock.history.post.map(req => (req.data as FormData).get(key))
    expect(fields('source_unit')).toEqual(['average_kw', 'interval_kwh', 'average_kw', 'interval_kwh'])
    const overrides = JSON.stringify(shared.fileUnits[0].seriesUnits)
    expect(fields('series_units')).toEqual([overrides, null, overrides, null])
    expect(fields('standard_interval_minutes')).toEqual(['30', '30', '30', '30'])
    expect(fields('confirmation')).toEqual([null, null, 'first', 'second'])
  })

  it('binds repeated-hour choices to individual files and sends the estimate reference on preview and commit', async () => {
    const files = ['a', 'b'].map(text => new File([text], 'clock.csv'))
    apiMock.onPost().reply(200, {})
    const settings = { files, zevId: 'z', fileUnits: [{ autumnHour: 'merged' as const }, {}] }
    await previewCsvImports(settings)
    await uploadMeteringFiles({ ...settings, source: 'csv' })
    const estimate = { files: files.slice(1), zevId: 'z', estimateRef: 'Register 2' }
    await previewCsvImports(estimate)
    await uploadMeteringFiles({ ...estimate, source: 'csv' })
    const values = (key: string) => apiMock.history.post.map(req => (req.data as FormData).get(key))
    expect(values('autumn_hour')).toEqual(['merged', null, 'merged', null, null, null])
    expect(values('estimate_ref')).toEqual([null, null, null, null, 'Register 2', 'Register 2'])
  })

  it('sends csv upload settings as multipart form-data fields', async () => {
    apiMock.onPost('/metering/import/csv/').reply((config) => {
      const formData = config.data as FormData
      expect(formData.get('zev_id')).toBe('zev-1')
      expect(formData.get('col_meter_id')).toBe('meter')
      expect(formData.get('col_timestamp')).toBe('time')
      expect(formData.has('col_energy_kwh')).toBe(false)
      expect(formData.get('col_energy_start')).toBe('first')
      expect(formData.get('delimiter')).toBe(';')
      expect(formData.get('has_header')).toBe('true')
      expect(formData.get('format_profile')).toBe('daily_15min')
      expect(formData.get('interval_minutes')).toBe('15')
      expect(formData.get('values_count')).toBe('96')
      expect(formData.get('overwrite_existing')).toBe('true')
      return [200, { id: 'import-1' }]
    })

    const file = new File(['meter,data'], 'readings.csv', { type: 'text/csv' })
    const result = await uploadMeteringFile({
      source: 'csv',
      zevId: 'zev-1',
      file,
      columnMap: {
        meter_id: 'meter',
        timestamp: 'time',
        energy_kwh: 'value',
        energy_start: 'first',
      },
      delimiter: ';',
      hasHeader: true,
      formatProfile: 'daily_15min',
      intervalMinutes: 15,
      valuesCount: 96,
      overwriteExisting: true,
    })

    expect(result.id).toBe('import-1')
  })

  it.each([undefined, 15, 60])('sends a separate standard interval only for an explicit choice (%s)', async (intervalMinutes) => {
    apiMock.onPost(/\/metering\/import\/(preview-)?csv\//).reply((config) => {
      const data = config.data as FormData
      expect(data.get('format_profile')).toBe('standard')
      expect(data.get('standard_interval_minutes')).toBe(intervalMinutes ? String(intervalMinutes) : null)
      expect(data.has('interval_minutes')).toBe(false)
      expect(data.has('values_count')).toBe(false)
      expect(data.has('col_energy_start')).toBe(false)
      expect(data.get('col_energy_kwh')).toBe('value')
      return [200, {}]
    })
    const settings = {
      file: new File(['x'], 'readings.csv'), zevId: 'zev-1', intervalMinutes,
      valuesCount: 96, columnMap: { energy_kwh: 'value', energy_start: 'first' },
    }
    await previewCsvImport(settings)
    await uploadMeteringFile({ ...settings, source: 'csv' })
  })

  it.each([['standard', 'end'], ['daily_15min', null]] as const)('sends the timestamp position only for the standard profile (%s)', async (formatProfile, sent) => {
    apiMock.onPost(/\/metering\/import\/(preview-)?csv\//).reply((config) => {
      expect((config.data as FormData).get('timestamp_position')).toBe(sent)
      return [200, {}]
    })
    const settings = { file: new File(['x'], 'readings.csv'), zevId: 'zev-1', formatProfile, timestampPosition: 'end' as const }
    await previewCsvImport(settings)
    await uploadMeteringFile({ ...settings, source: 'csv' })
  })

  it.each([false, true])('sends the target and overwrite mode (%s) with the preview', async (overwriteExisting) => {
    apiMock.onPost('/metering/import/preview-csv/').reply((config) => {
      const formData = config.data as FormData
      expect(formData.get('zev_id')).toBe('zev-1')
      expect(formData.get('overwrite_existing')).toBe(String(overwriteExisting))
      return [200, { rows_total: 0, preview_rows: [], summary: {}, missing_meter_ids: [], errors: [] }]
    })

    const file = new File(['meter,data'], 'readings.csv', { type: 'text/csv' })
    await previewCsvImport({ file, zevId: 'zev-1', overwriteExisting })
  })

  it('uploads a batch one file at a time with shared settings and keeps going after a failure', async () => {
    const seen: string[] = []
    apiMock.onPost('/metering/import/sdatch/').reply((config) => {
      const formData = config.data as FormData
      const name = (formData.get('file') as File).name
      seen.push(name)
      expect(formData.get('zev_id')).toBe('zev-1')
      return name === 'b.xml' ? [400, { error: 'unreadable' }] : [201, { id: `log-${name}` }]
    })

    const files = ['a.xml', 'b.xml', 'c.xml'].map((name) => new File(['<x/>'], name))
    const outcomes = await uploadMeteringFiles({ source: 'sdatch', zevId: 'zev-1', files })

    expect(seen).toEqual(['a.xml', 'b.xml', 'c.xml'])
    expect(outcomes.map((outcome) => outcome.file.name)).toEqual(['a.xml', 'b.xml', 'c.xml'])
    expect(outcomes.map((outcome) => outcome.value?.id ?? null)).toEqual(['log-a.xml', null, 'log-c.xml'])
    expect(outcomes[1].error).toBeTruthy()
  })

  it('posts only the file to the detection endpoint', async () => {
    apiMock.onPost('/metering/import/detect-csv/').reply((config) => {
      const formData = config.data as FormData
      expect((formData.get('file') as File).name).toBe('readings.csv')
      expect(Array.from(formData.keys())).toEqual(['file'])
      return [200, { detected: true, undetected: [], settings: { has_header: true } }]
    })

    const result = await detectCsvSettings(new File(['a,b'], 'readings.csv'))

    expect(result.detected).toBe(true)
  })
})
