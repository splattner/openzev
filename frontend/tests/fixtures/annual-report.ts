import { zonedParts } from '../../src/lib/dates'
import type { AnnualReport, AnnualReportBalance } from '../../src/types/api'

export function swissYear() {
    return zonedParts(new Date()).year
}

const BALANCE: AnnualReportBalance = {
    produced_kwh: 10,
    consumed_kwh: 10,
    imported_kwh: 6,
    exported_kwh: 6,
    self_consumed_kwh: 4,
    self_consumption_rate: 40,
    self_sufficiency_rate: 40,
}

export function makeReport(overrides: Partial<AnnualReport> = {}): AnnualReport {
    return {
        zev_id: 'zev-1',
        year: swissYear() - 1,
        has_data: true,
        excluded_cross_year_invoices: 0,
        has_behind_meter_generation: false,
        totals: BALANCE,
        previous_totals: { ...BALANCE, self_consumption_rate: 50, self_sufficiency_rate: 100 },
        months: Array.from({ length: 12 }, (_, i) => ({
            ...BALANCE,
            month: i + 1,
            previous_self_consumption_rate: null,
            previous_self_sufficiency_rate: null,
        })),
        participants: [
            {
                participant_id: 'p-1',
                participant_name: 'Pia Muster',
                consumed_kwh: 10,
                produced_kwh: 0,
                from_zev_kwh: 4,
                from_grid_kwh: 6,
                self_sufficiency_rate: 40,
                has_behind_meter_generation: false,
                gross_energy: null,
                savings: {
                    local_kwh: '4.00',
                    local_chf: '0.80',
                    local_rp: '20.00',
                    grid_rp: '30.00',
                    hypothetical_chf: '1.20',
                    saved_chf: '0.40',
                },
                uplift: null,
            },
            {
                participant_id: 'p-2',
                participant_name: 'Paul Produzent',
                consumed_kwh: 0,
                produced_kwh: 10,
                from_zev_kwh: 0,
                from_grid_kwh: 0,
                self_sufficiency_rate: null,
                has_behind_meter_generation: false,
                gross_energy: null,
                savings: null,
                uplift: null,
            },
        ],
        savings_total_chf: '0.40',
        uplift_total_chf: null,
        ...overrides,
    }
}
