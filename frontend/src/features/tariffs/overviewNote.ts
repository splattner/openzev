import type { QueryClient } from '@tanstack/react-query'
import { queryKeys } from '../../lib/api/queryKeys'
import { updateZev } from '../../lib/api/zev'

/** The server's limit on `Zev.tariff_overview_note`. */
export const OVERVIEW_NOTE_MAX_LENGTH = 1000

/** Saves the note on the ZEV before a PDF is made, since the server prints the saved one. */
export async function saveOverviewNote(queryClient: QueryClient, zevId: string, note: string, saved: string) {
    if (note.trim() === saved.trim()) return
    await updateZev(zevId, { tariff_overview_note: note.trim() })
    await queryClient.invalidateQueries({ queryKey: queryKeys.zev.list() })
}
