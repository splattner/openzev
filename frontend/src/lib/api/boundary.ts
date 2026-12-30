import type { BoundaryImport, BoundaryInventory, GridReconciliation, ReconciliationProfile } from '../../types/api'
import { api } from './client'

const boundaryUrl = (zevId: string) => `/metering/zevs/${zevId}/boundary/`

export async function fetchReconciliation(zevId: string, start: string, end: string, signal?: AbortSignal) {
    const { data } = await api.get<GridReconciliation>(`/metering/zevs/${zevId}/grid-balance/`, {
        signal, params: { period_start: start, period_end: end },
    })
    return data
}

export async function fetchBoundaryInventory(zevId: string, page: number) {
    return (await api.get<BoundaryInventory>(boundaryUrl(zevId), { params: { page } })).data
}

export async function uploadBoundaryReadings(zevId: string, file: File, previewToken?: string) {
    const form = new FormData()
    form.append('file', file)
    if (previewToken) form.append('preview_token', previewToken)
    return (await api.post<BoundaryImport>(boundaryUrl(zevId), form)).data
}

export async function updateReconciliationProfile(zevId: string, profile: ReconciliationProfile) {
    await api.put(boundaryUrl(zevId), profile)
}

export async function withdrawBoundaryReadings(zevId: string, batch: BoundaryInventory['batches'][number]) {
    await api.delete(boundaryUrl(zevId), { params: { batch_id: batch.batch_id, expected_count: batch.count } })
}
