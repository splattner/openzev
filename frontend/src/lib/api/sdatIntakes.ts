import type { SdatInbox, SdatIntake, SdatReservation } from '../../types/api'
import { api } from './client'

const root = '/metering/sdat-intakes/'

export async function fetchSdatInbox(zevId: string, signal: AbortSignal) {
    return (await api.get<SdatInbox>(root, { params: { zev_id: zevId }, signal })).data
}

export async function reserveSdatUpload(body: SdatReservation, signal: AbortSignal) {
    return (await api.post<SdatIntake>(root, body, { signal })).data
}

export async function sdatAction(id: string, action: 'cancel' | 'resume' | 'complete' | 'mappings',
    signal: AbortSignal, mapping?: { proposal_id: string; point_id: string }) {
    return (await api.post<SdatIntake>(`${root}${id}/${action}/`, mapping, { signal })).data
}

export async function sendSdatChunk(item: SdatIntake, chunk: ArrayBuffer, digest: string, signal: AbortSignal) {
    return (await api.put<SdatIntake>(`${root}${item.id}/chunks/`, chunk, {
        signal,
        headers: {
            'Content-Type': 'application/octet-stream',
            'Content-Range': `bytes ${item.offset}-${item.offset + chunk.byteLength - 1}/${item.length}`,
            'X-Chunk-SHA256': digest,
        },
    })).data
}
