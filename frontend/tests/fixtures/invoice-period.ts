import type { Invoice, InvoiceItem, InvoicePeriodOverview, InvoicePeriodParticipantRow } from '../../src/types/api'

export const invoice: Invoice = {
    id: 'i1', invoice_number: 'INV-1', zev: '42', zev_name: 'Review ZEV', participant: 'p1', participant_name: 'Anna',
    period_start: '2026-01-01', period_end: '2026-01-31', status: 'sent', total_chf: '10.00', pdf_url: '/stored.pdf',
    allowed_actions: ['send_email', 'mark_paid', 'record_payment'],
}
export const rows: InvoicePeriodParticipantRow[] = [
    // Sent invoice with a stored PDF.
    {
        participant_id: 'p1', participant_name: 'Anna', metering_data_complete: true, metering_points_total: 1,
        participant_kind: 'person', participant_name_addition: '', participant_valid_from: '2026-01-01',
        participant_valid_to: null, party_id: 'party-1', metering_point_labels: [],
        metering_points_with_data: 1, missing_meter_ids: [], generation_eligibility: null, invoice: { ...invoice },
    },
    // Draft without a document.
    {
        participant_id: 'p2', participant_name: 'Beat', metering_data_complete: true, metering_points_total: 1,
        participant_kind: 'person', participant_name_addition: '', participant_valid_from: '2026-01-01',
        participant_valid_to: null, party_id: 'party-1', metering_point_labels: [],
        metering_points_with_data: 1, missing_meter_ids: [], generation_eligibility: { state: 'eligible', invoice_id: null, invoice_number: null },
        invoice: {
            ...invoice, id: 'i2', invoice_number: 'INV-2', participant: 'p2', participant_name: 'Beat', status: 'draft', pdf_url: null,
            allowed_actions: ['approve', 'delete'],
        },
    },
    // Nothing generated yet, but eligible: the recommended batch action's target.
    {
        participant_id: 'p3', participant_name: 'Carla', metering_data_complete: true, metering_points_total: 1,
        participant_kind: 'person', participant_name_addition: '', participant_valid_from: '2026-01-01',
        participant_valid_to: null, party_id: 'party-1', metering_point_labels: [],
        metering_points_with_data: 1, missing_meter_ids: [], generation_eligibility: { state: 'eligible', invoice_id: null, invoice_number: null }, invoice: null,
    },
]

export const line: InvoiceItem = {
    id: 'l1', item_type: 'local_energy', tariff_category: 'energy', description: 'Solar, "day"\nHT',
    quantity_kwh: '50.0000', unit: 'kWh', unit_price_chf: '0.20000', total_chf: '10.00', sort_order: 1,
}
export const overview: InvoicePeriodOverview = {
    zev_id: '42', zev_name: 'Review ZEV', billing_interval: 'monthly',
    period_start: '2026-01-01', period_end: '2026-01-31',
    rows: [
        { ...rows[0], invoice: { ...invoice, pdf_url: null, pdf_status: 'failed', items: [line] } },
        { ...rows[1], invoice: { ...rows[1].invoice!, pdf_status: 'pending', items: [
            { ...line, id: 'l2', item_type: 'credit', description: '  =SUM(1;2)', quantity_kwh: '12.3456',
                unit_price_chf: '-0.12340', total_chf: '-1.52' },
            { ...line, id: 'l3', sort_order: 2, item_type: 'fee', tariff_category: 'other', description: 'Monthly fee',
                quantity_kwh: '1.0000', unit: 'month', unit_price_chf: '11.52000', total_chf: '11.52' },
        ] } },
        rows[2],
    ],
}
