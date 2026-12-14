import type { AnnualStatementsExportJob, ExportJob, ParticipantDataExportJob } from '../../types/api'
import { api } from './client'

/** Request a whole-ZEV annual-statement ZIP; resolves with the queued job. */
export async function createAnnualStatementsExport(params: {
    year: number
    zev_id: string
}): Promise<AnnualStatementsExportJob> {
    const { data } = await api.post<{ job: AnnualStatementsExportJob }>('/exports/jobs/', {
        export_type: 'annual_statements',
        zev_id: params.zev_id,
        params: { year: params.year },
    })
    return data.job
}

/** The caller's own annual-statement export jobs for a ZEV, newest first. */
export async function fetchAnnualStatementExports(zevId: string): Promise<AnnualStatementsExportJob[]> {
    const { data } = await api.get<AnnualStatementsExportJob[]>('/exports/jobs/', {
        params: { export_type: 'annual_statements', zev_id: zevId },
    })
    return data
}

/** Poll one job's progress and download availability. */
export async function fetchExportJob(jobId: string, signal?: AbortSignal): Promise<ExportJob> {
    const { data } = await api.get<ExportJob>(`/exports/jobs/${jobId}/`, { signal })
    return data
}

/** Download the completed artifact as a blob. */
export async function downloadExportJob(jobId: string, signal?: AbortSignal): Promise<Blob> {
    const { data } = await api.get<Blob>(`/exports/jobs/${jobId}/download/`, {
        responseType: 'blob', signal,
    })
    return data
}

function forMember(job: ExportJob, zevId: string, participantId: string): ParticipantDataExportJob {
    if (job.export_type !== 'participant_data' || job.zev_id !== zevId || job.params.participant_id !== participantId) {
        throw new Error('Unexpected export scope')
    }
    return job
}

export async function createParticipantDataExport(zevId: string, participantId: string, signal: AbortSignal) {
    const { data } = await api.post<{ job: ExportJob }>('/exports/jobs/', {
        export_type: 'participant_data', zev_id: zevId, params: { participant_id: participantId },
    }, { signal })
    return forMember(data.job, zevId, participantId)
}

export async function fetchParticipantDataExport(
    zevId: string, participantId: string, signal: AbortSignal, jobId?: string,
): Promise<ParticipantDataExportJob | null> {
    if (jobId) {
        const job = await fetchExportJob(jobId, signal)
        if (job.id !== jobId) throw new Error('Unexpected export job')
        return forMember(job, zevId, participantId)
    }
    const { data } = await api.get<ExportJob[]>('/exports/jobs/', {
        params: { export_type: 'participant_data', zev_id: zevId, participant_id: participantId, limit: 1 },
        signal,
    })
    return data.length ? forMember(data[0], zevId, participantId) : null
}
