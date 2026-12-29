import { describe, it, expect } from 'vitest'
import {
    bearersLabel,
    chargeFieldErrors,
    chargeInputFrom,
    chargeToValues,
    clampDate,
    emptyChargeValues,
    participantLabels,
    type ChargeFormValues,
} from '../src/features/charges/chargeForm'
import { stepDetailText } from '../src/features/overview/readinessPresentation'
import type { Charge, MeteringPoint, Participant, ReadinessStep } from '../src/types/api'

const t = ((key: string, options?: Record<string, unknown>) =>
    options ? `${key}:${JSON.stringify(options)}` : key) as never

const filled = (overrides: Partial<ChargeFormValues> = {}): ChargeFormValues => ({
    ...emptyChargeValues('2026-01-15'),
    description: ' Porto ',
    amount: '12.5',
    ...overrides,
})

describe('chargeFieldErrors', () => {
    it('accepts a complete charge for everyone', () => {
        expect(chargeFieldErrors(filled())).toEqual({})
    })

    it('flags a blank description, a non-positive amount and a missing date', () => {
        expect(chargeFieldErrors(filled({ description: '  ', amount: '0', chargeDate: null }))).toEqual({
            description: true,
            amount: true,
            chargeDate: true,
        })
        expect(chargeFieldErrors(filled({ amount: '' })).amount).toBe(true)
    })

    it('requires a participant once the charge is for selected participants', () => {
        expect(chargeFieldErrors(filled({ allocation: 'selected_participants' })).participants).toBe(true)
        expect(
            chargeFieldErrors(filled({ allocation: 'selected_participants', participants: ['p1'] })).participants,
        ).toBeUndefined()
    })
})

describe('chargeInputFrom', () => {
    it('is null while the form is incomplete, so no preview is asked for', () => {
        expect(chargeInputFrom(filled({ amount: '' }), 'zev-1')).toBeNull()
    })

    it('trims, formats the amount to centimes and scopes it to the community', () => {
        expect(chargeInputFrom(filled(), 'zev-1')).toEqual({
            zev: 'zev-1',
            description: 'Porto',
            amount_chf: '12.50',
            charge_date: '2026-01-15',
            allocation: 'all_participants',
            split_key: 'equal',
            vat_treatment: 'taxable',
            participants: [],
        })
    })

    it('sends no participants for a charge for everyone, even if some were ticked before', () => {
        expect(chargeInputFrom(filled({ participants: ['p1'] }), 'zev-1')?.participants).toEqual([])
        expect(
            chargeInputFrom(filled({ allocation: 'selected_participants', participants: ['p1'] }), 'zev-1')?.participants,
        ).toEqual(['p1'])
    })
})

describe('chargeToValues', () => {
    it('round-trips a stored charge into the form', () => {
        const charge: Charge = {
            id: 'c1', zev: 'zev-1', description: 'Reparatur', amount_chf: '80.00', charge_date: '2026-02-03',
            allocation: 'selected_participants', split_key: 'weight', vat_treatment: 'pass_through',
            participants: ['p1'], is_locked: false, created_at: '', updated_at: '',
        }

        expect(chargeInputFrom(chargeToValues(charge), 'zev-1')).toMatchObject({
            description: 'Reparatur', amount_chf: '80.00', split_key: 'weight', vat_treatment: 'pass_through', participants: ['p1'],
        })
    })
})

describe('bearersLabel', () => {
    const names = new Map([['p1', 'Alice Muster']])

    it('names a single bearer and counts several', () => {
        expect(bearersLabel({ allocation: 'all_participants', participants: [] }, names, t)).toBe('pages.charges.bearers.all')
        expect(bearersLabel({ allocation: 'selected_participants', participants: ['p1'] }, names, t)).toBe('Alice Muster')
        expect(bearersLabel({ allocation: 'selected_participants', participants: ['p1', 'p2'] }, names, t))
            .toBe('pages.charges.bearers.selected:{"count":2}')
    })
})

describe('participantLabels', () => {
    const point = (meter_id: string, location_description = ''): MeteringPoint => ({ meter_id, location_description }) as MeteringPoint
    const participant = (id: string, party: string, overrides: Partial<Participant> = {}): Participant => ({
        id, party, display_name: id.startsWith('ben') ? 'Mr. Ben Consumer' : 'Alice Muster',
        valid_from: '2026-01-01', valid_to: null, metering_points: [], ...overrides,
    }) as Participant
    const date = (day: string) => `<${day}>`

    it('leaves a party with one participation as its plain name', () => {
        const labels = participantLabels([participant('alice', 'a'), participant('ben', 'b')], date, t)
        expect([...labels.values()]).toEqual(['Alice Muster', 'Mr. Ben Consumer'])
    })

    it('tells a party’s participations apart by their meters’ locations', () => {
        const labels = participantLabels([
            participant('ben-1', 'b', { metering_points: [point('M-1', 'Garage'), point('M-2')] }),
            participant('ben-2', 'b', { metering_points: [point('M-3', 'Apartment 3')] }),
        ], date, t)
        expect(labels.get('ben-1')).toBe('Mr. Ben Consumer (Garage, M-2)')
        expect(labels.get('ben-2')).toBe('Mr. Ben Consumer (Apartment 3)')
    })

    it('adds the validity where the locations still do not tell them apart', () => {
        const labels = participantLabels([
            participant('ben-1', 'b', { valid_to: '2026-03-31', metering_points: [point('M-1', 'Apartment')] }),
            participant('ben-2', 'b', { valid_from: '2026-04-01', metering_points: [point('M-9', 'Apartment')] }),
        ], date, t)
        expect(labels.get('ben-1')).toBe(
            'Mr. Ben Consumer (Apartment, pages.charges.fields.participantValidity:{"from":"<2026-01-01>","to":"<2026-03-31>"})',
        )
        expect(labels.get('ben-2')).toBe(
            'Mr. Ben Consumer (Apartment, pages.charges.fields.participantValiditySince:{"from":"<2026-04-01>"})',
        )
    })
})

describe('readiness charges step', () => {
    const step = (overrides: Partial<ReadinessStep>): ReadinessStep => ({
        key: 'charges', status: 'done', count: 0, ...overrides,
    } as ReadinessStep)

    it('asks to regenerate stale drafts', () => {
        expect(stepDetailText(step({ status: 'todo', count: 1, detail_data: { stale_drafts: 2 } }), t))
            .toBe('pages.dashboard.cockpit.stepDetails.chargesTodo:{"count":2}')
    })

    it('shows both the stale draft and the unbilled charge after a membership change', () => {
        const detail = stepDetailText(step({ status: 'todo', count: 1, detail_data: {
            stale_drafts: 1, unbilled_charges: ['Porto'],
        } }), t)
        expect(detail).toContain('chargesTodo:{"count":1}')
        expect(detail).toContain('chargesWarn:{"count":1,"names":"Porto"}')
    })

    it('names charges nobody can be billed for', () => {
        expect(stepDetailText(step({ status: 'warn', count: 1, detail_data: { unbilled_charges: ['Porto'], more_unbilled: 1 } }), t))
            .toBe('pages.dashboard.cockpit.stepDetails.chargesWarn:{"count":2,"names":"Porto"}')
    })

    it('says nothing when everything is billed', () => {
        expect(stepDetailText(step({ status: 'done', count: 3 }), t)).toBeNull()
    })
})

describe('clampDate', () => {
    it('keeps a day inside the period and pulls the others to its edges', () => {
        expect(clampDate('2026-11-05', '2026-10-01', '2026-12-31')).toBe('2026-11-05')
        expect(clampDate('2026-09-30', '2026-10-01', '2026-12-31')).toBe('2026-10-01')
        expect(clampDate('2027-01-01', '2026-10-01', '2026-12-31')).toBe('2026-12-31')
    })
})
