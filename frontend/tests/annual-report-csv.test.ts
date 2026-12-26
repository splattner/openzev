import { beforeEach, describe, expect, it, vi } from 'vitest'
import { downloadMonthlyEnergy, downloadParticipantSavings, downloadProducerUplift } from '../src/features/reports/annualReport'
import { downloadBlob } from '../src/lib/downloadBlob'
import { makeReport } from './fixtures/annual-report'

vi.mock('../src/lib/downloadBlob', () => ({ downloadBlob: vi.fn() }))

function downloadedFile(section: string) {
    expect(downloadBlob).toHaveBeenCalledOnce()
    const [blob, filename] = vi.mocked(downloadBlob).mock.lastCall!
    expect(filename).toBe(`annual-report-2025-${section}-zev-1.csv`)
    return blob
}

describe('annual report CSV', () => {
    beforeEach(() => { vi.clearAllMocks() })

    it('exports twelve months with a UTF-8 BOM, four-decimal kWh and distinct blank and zero rates', async () => {
        const report = makeReport({ year: 2025 })
        report.months[0].previous_self_sufficiency_rate = 0
        report.months[0].self_consumed_kwh = 0.1 + 0.2
        downloadMonthlyEnergy(report)

        const blob = downloadedFile('monthly-energy')
        expect(blob.type).toBe('text/csv;charset=utf-8')
        expect([...new Uint8Array(await blob.arrayBuffer(), 0, 3)]).toEqual([0xef, 0xbb, 0xbf])
        const lines = (await blob.text()).split('\r\n')
        expect(lines[0]).toBe('year,month,produced_kwh,consumed_kwh,imported_kwh,exported_kwh,self_consumed_kwh,self_consumption_pct,self_sufficiency_pct,previous_self_consumption_pct,previous_self_sufficiency_pct')
        expect(lines.slice(1, -1).map(line => Number(line.split(',')[1]))).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12])
        expect(lines[1]).toBe('2025,1,10.0000,10.0000,6.0000,6.0000,0.3000,40,40,,0')
        expect(lines.at(-1)).toBe('')
    })

    it('preserves savings row order, quotes multiline names and omits the total', async () => {
        const report = makeReport({ year: 2025 })
        const [consumer, producer] = report.participants
        consumer.participant_name = 'Zoë, "Z"\nMüller'
        producer.participant_name = '  =1+1'
        downloadParticipantSavings(report, [producer, consumer])

        expect(await downloadedFile('participant-savings').text()).toBe(
            'year,participant_id,participant_name,consumed_kwh,from_zev_kwh,self_sufficiency_pct,self_sufficiency_source,local_cost_chf,cost_at_grid_rate_chf,savings_chf\r\n' +
            `2025,p-2,'  =1+1,0.0000,0.0000,,,,,\r\n` +
            '2025,p-1,"Zoë, ""Z""\nMüller",10.0000,4.0000,40,metering,0.80,1.20,0.40\r\n',
        )
    })

    it.each(['\tvalue', '\rvalue', '\nvalue', '\u200b＝1', '\u0001@value'])(
        'prefixes participant names starting with controls or hidden formula markers (%j)', async name => {
            const report = makeReport({ year: 2025 })
            report.participants[0].participant_name = name
            downloadParticipantSavings(report, report.participants)
            expect(await downloadedFile('participant-savings').text()).toContain(`'${name}`)
        },
    )

    it('omits both the own-system rate and its source when the rate is withheld', async () => {
        const report = makeReport({ year: 2025 })
        report.participants.forEach((row, index) => {
            row.has_behind_meter_generation = true
            row.self_sufficiency_rate = null
            row.gross_energy = {
                source_provider: 'solar_manager', covered_from: '2025-01-01', covered_to: '2025-12-31',
                production_kwh: 100, consumption_kwh: 50, import_kwh: 20, export_kwh: 70, self_consumption_kwh: 30,
                self_consumption_rate: 30, self_sufficiency_rate: 60, coverage_pct: index === 0 ? 100 : 10,
                rates_withheld_reason: index === 0 ? null : 'low_coverage',
            }
        })
        downloadParticipantSavings(report, report.participants)

        const csv = await downloadedFile('participant-savings').text()
        expect(csv).toContain('60,own_system,0.80,1.20,0.40\r\n')
        expect(csv).toContain(',p-2,Paul Produzent,0.0000,0.0000,,,,,\r\n')
    })

    it('prefixes formula-like producer names but keeps negative CHF numeric and unknown comparisons blank', async () => {
        const report = makeReport({ year: 2025, uplift_total_chf: '-4.00' })
        const producer = report.participants[1]
        downloadProducerUplift(report, [{
            ...producer, participant_id: 'p-3', participant_name: '-Müller',
            uplift: { local_sold_kwh: '200.00', local_chf: '5.00', local_rp: '2.50', feed_in_chf: '9.00', feed_in_rp: '4.50', uplift_chf: '-4.00' },
        }, producer])

        expect(await downloadedFile('producer-uplift').text()).toBe(
            'year,participant_id,participant_name,local_sold_kwh,local_revenue_chf,revenue_at_feed_in_tariff_chf,uplift_chf\r\n' +
            `2025,p-3,'-Müller,200.00,5.00,9.00,-4.00\r\n` +
            '2025,p-2,Paul Produzent,,,,\r\n',
        )
    })
})
