import { useState } from 'react'
import type { UseQueryResult } from '@tanstack/react-query'
import { isAccessLost, readingErrorKey } from './api/errors'

/** Keep a result through a transient failure only if this view already
 * displayed it and no reading or access error has since invalidated it. */
export function useReadingData<T>(query: UseQueryResult<T>, summaryRejectedAt?: number) {
    const { data, dataUpdatedAt, error } = query
    const [last, setLast] = useState<{ data: T; at: number; usable: boolean }>()
    // A fresh profile can arrive before the retry of the summary completes.
    const outdated = summaryRejectedAt !== undefined && dataUpdatedAt <= summaryRejectedAt
    const invalid = outdated || !!readingErrorKey(error) || isAccessLost(error)
    const previous = last && last.at === dataUpdatedAt && last.data === data ? last : undefined
    const usable = !invalid && (previous?.usable ?? query.isSuccess)
    if (data !== undefined && previous?.usable !== usable) {
        setLast({ data, at: dataUpdatedAt, usable })
    }
    return usable ? data : undefined
}
