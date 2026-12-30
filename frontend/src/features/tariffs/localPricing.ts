export function isDerivedLocalMode(mode: string | undefined): mode is 'fixed_share' | 'supply_demand' {
    return mode === 'fixed_share' || mode === 'supply_demand'
}
