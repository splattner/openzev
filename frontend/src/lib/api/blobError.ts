/**
 * A failed export answers with a JSON body, but the request asked for a
 * Blob — so axios hands back the error body as a Blob too, and the generic
 * error formatter sees nothing useful. This reads it back as text.
 */
export async function readBlobError(payload: unknown): Promise<{ detail?: string, code?: string }> {
  try {
    const data = payload instanceof Blob ? JSON.parse(await payload.text()) : payload
    return {
      detail: typeof data?.detail === 'string' ? data.detail : undefined,
      code: typeof data?.code === 'string' ? data.code : undefined,
    }
  } catch {
    return {}
  }
}
