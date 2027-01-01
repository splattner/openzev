import axios from 'axios'
import { filenameFromDisposition } from '../downloadBlob'
import type { TransferSection, TransferSectionName } from '../../features/zev/transferSections'
import type { ApiDiagnostic, ZevArchiveImportResult } from '../../types/api'
import { api } from './client'

export type ArchiveManifest = {
  format_version: number
  exported_at: string
  source_instance: string
  sections: TransferSectionName[]
  counts: Record<string, number>
  source_zev: { id: string; name: string }
}

export type ImportEntryError = {
  section: TransferSectionName
  position: number | null
  label: string
  errors: Record<string, string[]>
  diagnostics?: Record<string, Array<ApiDiagnostic | null>>
}

export async function fetchTransferSections(): Promise<TransferSection[]> {
  const { data } = await api.get<{ sections: TransferSection[] }>('/zev/zevs/transfer-sections/')
  return data.sections
}

/**
 * Download the archive as a Blob.
 *
 * `responseType: 'blob'` matters: axios would otherwise try to decode the ZIP
 * as text and hand back a corrupted string.
 */
export async function exportZevArchive(
  zevId: string,
  sections: TransferSectionName[],
  signal?: AbortSignal,
): Promise<{ blob: Blob; filename: string }> {
  const response = await api.get<Blob>(`/zev/zevs/${zevId}/export/`, {
    params: { sections: sections.join(',') },
    responseType: 'blob',
    signal,
  }).catch(decodeExportError)
  return {
    blob: response.data,
    filename: filenameFromDisposition(response.headers['content-disposition']) ?? 'openzev-export.zip',
  }
}

/** Read an archive's manifest without importing it. */
export async function inspectZevArchive(file: File): Promise<ArchiveManifest> {
  const body = new FormData()
  body.append('file', file)
  const { data } = await api.post<ArchiveManifest>('/zev/zevs/inspect-archive/', body)
  return data
}

export async function importZevArchive(
  file: File,
  sections: TransferSectionName[],
  name: string,
): Promise<ZevArchiveImportResult> {
  const body = new FormData()
  body.append('file', file)
  body.append('sections', sections.join(','))
  if (name.trim()) {
    body.append('name', name.trim())
  }
  const { data } = await api.post<ZevArchiveImportResult>('/zev/zevs/import-archive/', body)
  return data
}

/** Restore JSON errors for the shared API translator, including legacy detail-only responses. */
async function decodeExportError(error: unknown): Promise<never> {
  if (axios.isAxiosError(error) && error.response?.data instanceof Blob) {
    try {
      error.response.data = JSON.parse(await error.response.data.text())
    } catch {
      // A proxy can return an HTML error page. Keep the caller's fallback.
    }
  }
  throw error
}
