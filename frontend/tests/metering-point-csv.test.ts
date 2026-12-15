import { describe, expect, it } from 'vitest'
import { meteringPointCsv } from '../src/features/meteringPoints/meteringPointCsv'
import type { AppSettings, MeteringPoint, MeteringPointAssignment } from '../src/types/api'

const header = 'meter_id,type,active,location,current_holder,valid_from,valid_to,allocation_mode\r\n'
const settings: AppSettings = {
    date_format_short: 'dd.MM.yyyy', date_format_long: 'd MMMM yyyy', date_time_format: 'dd.MM.yyyy HH:mm', updated_at: '',
}
const point = {
    id: 'mp', meter_id: 'CH-004', meter_type: 'consumption', is_active: false,
    location_description: 'Café, "Ost"\r\nÉtage 2',
} as MeteringPoint
const current: MeteringPointAssignment = {
    id: 'a', metering_point: 'mp', participant: 'p', allocation_mode: 'community',
    valid_from: '2025-04-13', valid_to: '2027-09-28', created_at: '', updated_at: '',
}

describe('metering point inventory CSV', () => {
    it('writes a fixed header even with no rows', () => {
        expect(meteringPointCsv([], new Map(), new Map(), settings)).toBe(header)
    })

    it('quotes multiline fields, doubles quotes, preserves accents and leaves missing fields empty', () => {
        const unassigned = { ...point, id: 'other', meter_id: 'CH-001', is_active: true, location_description: undefined }
        expect(meteringPointCsv([point, unassigned], new Map([['mp', current]]), new Map([['p', 'Müller, Inès']]), settings))
            .toBe(header + 'CH-004,consumption,false,"Café, ""Ost""\r\nÉtage 2","Müller, Inès",13.04.2025,28.09.2027,community\r\n'
                + 'CH-001,consumption,true,,,,,\r\n')
    })

    it.each([
        ['yyyy-MM-dd', '2025-04-13'],
        ['dd/MM/yyyy', '13/04/2025'],
        ['MM/dd/yyyy', '04/13/2025'],
    ] as const)('uses %s for civil dates and leaves an open end empty', (date_format_short, date) => {
        const holders = new Map([['mp', { ...current, valid_to: null, allocation_mode: 'personal' as const }]])
        const csv = meteringPointCsv([point], holders, new Map([['p', 'Alice']]), { ...settings, date_format_short })
        expect(csv).toContain(`,Alice,${date},,personal\r\n`)
    })

    it.each(['=1+2', '+42', '-1', '@SUM(A1)', '\tvalue', '  =1', '\uFEFF@cmd', '＝1'])(
        'neutralises spreadsheet prefixes in every free text field (%s)', value => {
            const unsafe = { ...point, meter_id: value, location_description: value }
            const csv = meteringPointCsv([unsafe], new Map([['mp', current]]), new Map([['p', value]]), settings)
            expect(csv).toContain(`'${value},consumption,false,'${value},'${value},13.04.2025`)
        },
    )

    it('protects quoted formulas and keeps injected delimiters inside the original cell', () => {
        const unsafe = { ...point, meter_id: '=SUM(1,2)', location_description: 'x";=123' }
        const csv = meteringPointCsv([unsafe], new Map(), new Map(), settings)
        expect(csv).toBe(header + `"'=SUM(1,2)",consumption,false,"x"";=123",,,,\r\n`)
    })
})
