import type { ZevPartyRole } from '../types/api'

/** A role covers both boundary dates. A missing end date leaves the term open. */
export function roleActiveOn(row: ZevPartyRole, day: string): boolean {
    return row.valid_from <= day && (row.valid_to === null || row.valid_to >= day)
}
