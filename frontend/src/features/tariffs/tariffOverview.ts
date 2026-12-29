/** The overview PDF's scope, chosen at the download. */
export type TariffValidityFilter = 'valid' | 'all'

export function tariffOverviewParams(
    zevId: string,
    validityFilter: TariffValidityFilter,
): { zev_id: string; scope: 'valid' | 'all' } {
    return { zev_id: zevId, scope: validityFilter === 'all' ? 'all' : 'valid' }
}
