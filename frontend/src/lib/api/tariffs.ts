import type {
  DemandInput,
  DemandResult,
  ElcomAdvisory,
  DynamicPriceHistory,
  DynamicSourceFetchResult,
  DynamicSourceDiscovery,
  DynamicApiVersion,
  DynamicTariffSource,
  DynamicTariffSourceInput,
  Tariff,
  TariffInput,
  TariffPeriod,
  TariffPeriodInput,
  TariffPeriodUpdateInput,
  TariffProgression,
  TariffProgressionEnergyType,
  TariffSeries,
  TariffUpdateInput,
  TariffVersionInput,
  VseTariffImportApplyInput,
  VseTariffImportPreview,
  VseTariffImportPreviewInput,
  VseTariffImportResult,
} from '../../types/api'
import { api } from './client'
import { fetchAllPages } from './pagination'

export async function fetchElcomAdvisory(zevId: string, asOf: string): Promise<ElcomAdvisory> {
  const { data } = await api.get<ElcomAdvisory>('/tariffs/elcom-advisory/', {
    params: { zev_id: zevId, as_of: asOf },
  })
  return data
}

/**
 * Tariffs grouped into series (same name = versions of one tariff), each with
 * its active version and any gaps in its timeline already worked out by the
 * backend. Not paginated: the payload is one entry per tariff, not per version.
 */
export async function fetchTariffSeries(zevId?: string): Promise<TariffSeries[]> {
  const { data } = await api.get<TariffSeries[]>('/tariffs/tariffs/series/', {
    params: zevId ? { zev_id: zevId } : undefined,
  })
  return data
}

/**
 * The combined per-kWh price of one energy type over time (read-only): one line
 * per band, category subtotals and net/gross by the ZEV's VAT mode. Computed by
 * the backend with the invoice engine's band and VAT rules. Blank dates mean the
 * whole history.
 */
export async function fetchTariffProgression(params: {
  zevId: string
  energyType: TariffProgressionEnergyType
  from?: string
  to?: string
}): Promise<TariffProgression> {
  const { data } = await api.get<TariffProgression>('/tariffs/tariffs/progression/', {
    params: {
      zev_id: params.zevId,
      energy_type: params.energyType,
      ...(params.from ? { from: params.from } : {}),
      ...(params.to ? { to: params.to } : {}),
    },
  })
  return data
}

/** Add a version to the tariff's series, closing the previous one. */
export async function createTariffVersion(id: string, payload: TariffVersionInput): Promise<Tariff> {
  const { data } = await api.post<Tariff>(`/tariffs/tariffs/${id}/new-version/`, payload)
  return data
}

/** Copy a tariff under a new name, leaving the source's timeline untouched. */
export async function duplicateTariff(id: string, payload: TariffVersionInput & { name: string }): Promise<Tariff> {
  const { data } = await api.post<Tariff>(`/tariffs/tariffs/${id}/duplicate/`, payload)
  return data
}

/** Rename every version at once — the name is what groups them. */
export async function renameTariffSeries(id: string, name: string): Promise<Tariff> {
  const { data } = await api.post<Tariff>(`/tariffs/tariffs/${id}/rename-series/`, { name })
  return data
}

export async function createTariff(payload: TariffInput): Promise<Tariff> {
  const { data } = await api.post<Tariff>('/tariffs/tariffs/', payload)
  return data
}

export async function updateTariff(id: string, payload: TariffUpdateInput): Promise<Tariff> {
  const { data } = await api.patch<Tariff>(`/tariffs/tariffs/${id}/`, payload)
  return data
}

export async function deleteTariff(id: string): Promise<void> {
  await api.delete(`/tariffs/tariffs/${id}/`)
}

export async function createTariffPeriod(payload: TariffPeriodInput): Promise<TariffPeriod> {
  const { data } = await api.post<TariffPeriod>('/tariffs/periods/', payload)
  return data
}

export async function updateTariffPeriod(id: string, payload: TariffPeriodUpdateInput): Promise<TariffPeriod> {
  const { data } = await api.patch<TariffPeriod>(`/tariffs/periods/${id}/`, payload)
  return data
}

export async function deleteTariffPeriod(id: string): Promise<void> {
  await api.delete(`/tariffs/periods/${id}/`)
}

/**
 * Every configured dynamic price source — global, not scoped to a ZEV, so
 * this is what a tariff form's "use a dynamic source" picker reads from.
 */
export async function fetchDynamicTariffSources(): Promise<DynamicTariffSource[]> {
  return fetchAllPages<DynamicTariffSource>('/tariffs/dynamic-sources/')
}

/**
 * `warnings` names units the probed endpoint publishes but cannot bill (a
 * demand charge, a fixed fee riding beside the requested energy component) —
 * empty when an existing source was reused rather than freshly probed.
 */
export async function createDynamicTariffSource(
  payload: DynamicTariffSourceInput,
): Promise<DynamicTariffSource & { warnings: string[] }> {
  const { data } = await api.post<DynamicTariffSource & { warnings: string[] }>(
    '/tariffs/dynamic-sources/', payload,
  )
  return data
}

export async function discoverDynamicTariffSource(
  url: string,
  apiVersion?: DynamicApiVersion,
): Promise<DynamicSourceDiscovery> {
  const { data } = await api.post<DynamicSourceDiscovery>('/tariffs/dynamic-sources/discover/', {
    url,
    ...(apiVersion ? { api_version: apiVersion } : {}),
  })
  return data
}

export async function updateDynamicTariffSource(
  id: string,
  payload: Partial<DynamicTariffSourceInput>,
): Promise<DynamicTariffSource> {
  const { data } = await api.patch<DynamicTariffSource>(`/tariffs/dynamic-sources/${id}/`, payload)
  return data
}

export async function fetchDynamicPriceHistory(
  id: string,
  dateFrom?: string,
  dateTo?: string,
): Promise<DynamicPriceHistory> {
  const { data } = await api.get<DynamicPriceHistory>(`/tariffs/dynamic-sources/${id}/prices/`, {
    params: { date_from: dateFrom, date_to: dateTo },
  })
  return data
}

export async function queueDynamicSourceFetch(id: string, backfill = false): Promise<DynamicSourceFetchResult> {
  const { data } = await api.post<DynamicSourceFetchResult>(`/tariffs/dynamic-sources/${id}/fetch/`, { backfill })
  return data
}

/**
 * Refresh capabilities such as supports_backfill without changing the source identity. A
 * transient failure can cause the first probe to miss range support.
 */
export async function recheckDynamicTariffSource(
  id: string,
): Promise<DynamicTariffSource & { warnings: string[] }> {
  const { data } = await api.post<DynamicTariffSource & { warnings: string[] }>(
    `/tariffs/dynamic-sources/${id}/recheck/`,
  )
  return data
}

/**
 * Delete the fetched prices but keep the source itself, so it refills on the
 * next fetch. `confirmation` is the source's own label, typed back.
 */
export async function clearDynamicSourcePrices(
  id: string,
  confirmation: string,
): Promise<{ deleted_points: number }> {
  const { data } = await api.delete<{ deleted_points: number }>(`/tariffs/dynamic-sources/${id}/prices/`, {
    data: { confirmation },
  })
  return data
}

/**
 * Remove the source itself, and with it every price it fetched. The server
 * refuses while any tariff still links to it.
 */
export async function deleteDynamicTariffSource(id: string, confirmation: string): Promise<void> {
  await api.delete(`/tariffs/dynamic-sources/${id}/`, { data: { confirmation } })
}

/**
 * Read the grid operator's published tariff document and report what importing
 * it would do — nothing is written. Omitting `url` uses the address stored on
 * the ZEV.
 */
export async function previewVseTariffImport(payload: VseTariffImportPreviewInput): Promise<VseTariffImportPreview> {
  const { data } = await api.post<VseTariffImportPreview>('/tariffs/imports/vse/preview/', payload)
  return data
}

/**
 * Create the selected candidates. Only the keys and the billing mode chosen
 * for each travel back, never the tariff data: the server re-fetches the
 * document and refuses the write if `document_digest` no longer matches what
 * the preview showed.
 */
export async function applyVseTariffImport(payload: VseTariffImportApplyInput): Promise<VseTariffImportResult> {
  const { data } = await api.post<VseTariffImportResult>('/tariffs/imports/vse/apply/', payload)
  return data
}

export async function reviewDemand(id: string, input: DemandInput): Promise<DemandResult | null> {
  const response = await api.post<DemandResult>(`/tariffs/tariffs/${id}/demand/`, input)
  return response.status === 204 ? null : response.data
}
