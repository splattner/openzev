/** The overview PDF's scope, chosen at the download. */
export type TariffValidityFilter = 'valid' | 'all'

export function tariffOverviewParams(
    zevId: string,
    validityFilter: TariffValidityFilter,
    asOf?: string,
): { zev_id: string; scope: 'valid' | 'all'; as_of?: string } {
    // "All versions" takes no date: the server shows it as of today.
    if (validityFilter === 'all') return { zev_id: zevId, scope: 'all' }
    return { zev_id: zevId, scope: 'valid', ...(asOf && { as_of: asOf }) }
}
