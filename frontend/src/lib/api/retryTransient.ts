import { isAxiosError } from 'axios'

/** The app's query default: retry only what can pass by itself. A refusal (4xx) is shown at once. */
export function retryTransient(failureCount: number, error: unknown): boolean {
  const status = isAxiosError(error) ? error.response?.status : undefined
  return failureCount < 3 && (status === undefined || status >= 500)
}
