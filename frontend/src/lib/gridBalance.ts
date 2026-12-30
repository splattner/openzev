import type { GridBalance, GridReconciliation } from '../types/api'

type Limits = Pick<GridReconciliation, 'threshold_pct' | 'minimum_kwh'>
type Flows = Pick<GridBalance, 'import_kwh' | 'export_kwh' | 'consumption_kwh' | 'production_kwh'>

/** The backend compares at most one year per request. */
export const MAX_GRID_DAYS = 366

// Meter readings have four decimal places. Exact integers keep the warning identical to the backend's.
function units(value: string) {
    const [whole, fraction = ''] = value.split('.')
    return BigInt(whole + fraction.padEnd(4, '0'))
}

function decimal(value: bigint) {
    const digits = (value < 0n ? -value : value).toString().padStart(5, '0')
    return (value < 0n ? '-' : '') + digits.slice(0, -4) + '.' + digits.slice(-4)
}

function comparison(flows: Flows, limits: Limits, complete: boolean) {
    const { import_kwh: incoming, export_kwh: outgoing, consumption_kwh: consumed, production_kwh: produced } = flows
    if (incoming === null || outgoing === null || consumed === null || produced === null) {
        return { residual_kwh: null, deviation_pct: null, warning: false }
    }
    const through = units(incoming) + units(outgoing)
    const residual = units(incoming) - units(outgoing) - units(consumed) + units(produced)
    const magnitude = residual < 0n ? -residual : residual
    const pct = units(limits.threshold_pct)
    return {
        residual_kwh: decimal(residual),
        deviation_pct: complete && through ? String(100 * Number(magnitude) / Number(through)) : null,
        warning: complete && magnitude > units(limits.minimum_kwh) && 1_000_000n * magnitude > pct * through,
    }
}

export const validGridTotal = (value: string) => /^\d{1,12}([.,]\d{1,4})?$/.test(value)

export function checkStatement(report: GridReconciliation, incoming: string, outgoing: string) {
    if (!report.internal || !validGridTotal(incoming) || !validGridTotal(outgoing)) return null
    const flows = { ...report.internal, import_kwh: incoming.replace(',', '.'), export_kwh: outgoing.replace(',', '.') }
    return { ...flows, ...comparison(flows, report, true) }
}
