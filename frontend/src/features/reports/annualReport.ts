import { csvBlob, csvText, formatCsv, type CsvRow } from '../../lib/csv'
import { downloadBlob } from '../../lib/downloadBlob'
import { grossRate } from '../../lib/supplementary'
import type { AnnualReport, AnnualReportParticipant } from '../../types/api'

export function participantSelfSufficiency(row: AnnualReportParticipant) {
    return row.has_behind_meter_generation ? grossRate(row.gross_energy) : row.self_sufficiency_rate
}

const meterKwh = (value: number) => value.toFixed(4)

function downloadRows(report: AnnualReport, section: string, columns: string[], rows: CsvRow[]) {
    const csv = formatCsv([['year', ...columns], ...rows.map(row => [report.year, ...row])])
    downloadBlob(csvBlob(csv), `annual-report-${report.year}-${section}-${report.zev_id}.csv`)
}

export function downloadMonthlyEnergy(report: AnnualReport) {
    downloadRows(report, 'monthly-energy', [
        'month', 'produced_kwh', 'consumed_kwh', 'imported_kwh', 'exported_kwh', 'self_consumed_kwh',
        'self_consumption_pct', 'self_sufficiency_pct', 'previous_self_consumption_pct', 'previous_self_sufficiency_pct',
    ], report.months.map(row => [
        row.month, meterKwh(row.produced_kwh), meterKwh(row.consumed_kwh),
        meterKwh(row.imported_kwh), meterKwh(row.exported_kwh), meterKwh(row.self_consumed_kwh),
        row.self_consumption_rate, row.self_sufficiency_rate,
        row.previous_self_consumption_rate, row.previous_self_sufficiency_rate,
    ]))
}

export function downloadParticipantSavings(report: AnnualReport, rows: AnnualReportParticipant[]) {
    downloadRows(report, 'participant-savings', [
        'participant_id', 'participant_name', 'consumed_kwh', 'from_zev_kwh', 'self_sufficiency_pct',
        'self_sufficiency_source', 'local_cost_chf', 'cost_at_grid_rate_chf', 'savings_chf',
    ], rows.map(row => {
        const rate = participantSelfSufficiency(row)
        const source = row.has_behind_meter_generation ? 'own_system' : 'metering'
        return [
            row.participant_id, csvText(row.participant_name), meterKwh(row.consumed_kwh), meterKwh(row.from_zev_kwh),
            rate, rate == null ? null : source,
            row.savings?.local_chf, row.savings?.hypothetical_chf, row.savings?.saved_chf,
        ]
    }))
}

export function downloadProducerUplift(report: AnnualReport, rows: AnnualReportParticipant[]) {
    downloadRows(report, 'producer-uplift', [
        'participant_id', 'participant_name', 'local_sold_kwh', 'local_revenue_chf', 'revenue_at_feed_in_tariff_chf', 'uplift_chf',
    ], rows.map(row => [
        row.participant_id, csvText(row.participant_name), row.uplift?.local_sold_kwh,
        row.uplift?.local_chf, row.uplift?.feed_in_chf, row.uplift?.uplift_chf,
    ]))
}
