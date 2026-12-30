import type { TFunction } from 'i18next'
import { meteringGapDays } from '../../lib/meteringLabels'
import type { AttentionItem, ReadinessStep } from '../../types/api'

/** Maps a next_action back to the steps that can own it, in step order (for their open link). */
export const NEXT_ACTION_STEP_KEYS: Record<string, string[]> = {
    fix_metering: ['metering'],
    fix_assignments: ['assignments'],
    fix_tariffs: ['tariffs'],
    review_data_corrections: ['data_corrections'],
    generate: ['generated', 'charges'],
    review_generation_conflicts: ['generation_conflicts'],
    approve: ['approved'],
    send: ['sent'],
    track_payments: ['paid'],
}
function localSlot(value: string, format: (date: string) => string) {
    return `${format(value.slice(0, 10))} ${value.slice(11, 16)} ${value.slice(19)}`
}

export function stepDetailText(step: ReadinessStep, t: TFunction, format = (date: string) => date): string | null {
    const d = (key: string, vars: Record<string, unknown> = {}) =>
        t(`pages.dashboard.cockpit.stepDetails.${key}`, vars)
    switch (step.key) {
        case 'metering': {
            if (step.status !== 'warn') return null
            if (step.detail_data?.supply_gaps?.length) {
                const first = step.detail_data.supply_gaps[0]
                return [d(`priceIssues.${first.code}`), first.meter_id, first.direction.toUpperCase(), localSlot(first.start, format)].filter(Boolean).join(' · ')
            }
            const points = d('meteringWarn', { count: step.count })
            const days = meteringGapDays(t, step.detail_data?.missing_days, step.detail_data?.partial_days)
            return days ? `${points} · ${days}` : points
        }
        case 'assignments':
            if (step.status !== 'warn') return null
            return d('assignmentsWarn', { count: step.count })
        case 'tariffs':
            if (step.status === 'todo') return d('tariffsTodo')
            if (step.status === 'warn') {
                const problems: string[] = []
                const overlap = step.detail_data?.premium_overlap
                if (overlap) {
                    problems.push(d('premiumBaseOverlap', {
                        tariff: overlap.tariff_name,
                        other: overlap.other_name,
                        timestamp: format(overlap.overlap_from),
                    }))
                }
                const tariff = step.detail_data?.missing_feed_in_bands
                if (tariff) problems.push(d('missingFeedInBands', { tariff }))
                const issues = step.detail_data?.price_issues ?? []
                problems.push(...issues.map(issue => d(`priceIssues.${issue}`)))
                if (step.total == null || (!issues.length && problems.length)) {
                    return problems.join(' ') || t('pages.dashboard.cockpit.stepLabels.tariffs')
                }
                const summary = d(issues.length ? 'tariffPricingWarn' : 'tariffsWarn', { days: step.count, total: step.total })
                return [summary, ...problems].join(' ')
            }
            return null
        case 'generated':
            if (step.status !== 'todo') return null
            if (step.total == null) return t('pages.overview.cards.missingInvoices')
            return d('generatedTodo', {
                missing: step.detail_data?.missing ?? Math.max(0, step.total - step.count),
                // The noun is the full set of billable participants, even when only one invoice is missing.
                count: step.total,
            })
        case 'generation_conflicts': {
            if (step.status !== 'warn') return null
            const names = (step.detail_data?.conflicts ?? [])
                .slice(0, 3)
                .map((conflict) => conflict.participant_name)
                .join(', ')
            return d('conflictsWarn', {
                count: step.detail_data?.conflict_count ?? step.count,
                names,
            })
        }
        case 'charges': {
            const messages: string[] = []
            if (step.status === 'todo') messages.push(d('chargesTodo', { count: step.detail_data?.stale_drafts ?? 0 }))
            const names = step.detail_data?.unbilled_charges ?? []
            if (names.length) {
                messages.push(d('chargesWarn', {
                    count: names.length + (step.detail_data?.more_unbilled ?? 0),
                    names: names.join(', '),
                }))
            }
            return messages.join(' · ') || null
        }
        case 'data_corrections': {
            if (step.status !== 'warn') return null
            const invoices = (step.detail_data?.corrections ?? [])
                .slice(0, 3)
                .map((correction) => correction.invoice_number)
                .join(', ')
            return d('correctionsWarn', {
                count: step.count,
                invoices,
            })
        }
        case 'approved': {
            if (step.status !== 'todo') return null
            const parts = [d('approvedTodo', { count: step.count })]
            const data = step.detail_data
            for (const issue of data?.price_issues ?? []) parts.push(d(`priceIssues.${issue}`))
            if (data?.missing_payment_addresses) {
                parts.push(d('missingPaymentAddresses', { count: data.missing_payment_addresses }))
                if (data.missing_issuer_address === null) parts.push(d('assignPaymentIssuer'))
                else if (data.missing_issuer_address) parts.push(d('completeIssuerAddress', { name: data.missing_issuer_address }))
                if (data.missing_recipient_addresses?.length) {
                    const names = data.missing_recipient_addresses.join(', ')
                    parts.push(data.more_recipient_addresses
                        ? d('moreRecipientAddresses', { names, count: data.more_recipient_addresses })
                        : d('completeRecipientAddresses', { names }))
                }
            }
            if (data?.drafts_to_regenerate) {
                parts.push(d('draftsToRegenerate', { count: data.drafts_to_regenerate }))
            }
            return parts.join(' · ')
        }
        case 'sent':
            return step.status === 'todo' && step.count > 0 ? d('sentTodo', { count: step.count }) : null
        case 'paid':
            if (step.status !== 'todo') return null
            return d('paidTodo', {
                unpaid: step.detail_data?.unpaid ?? (step.total ?? 0) - step.count,
                total: step.total ?? 0,
            })
        default:
            return null
    }
}

export interface StepBreakdown {
    title: string
    rows: { label: string; days?: string; dates?: string[] }[]
    more?: string
}

export function stepBreakdown(step: ReadinessStep, t: TFunction, format: (date: string) => string): StepBreakdown | null {
    const data = step.detail_data
    if (!data) return null
    function preview(title: string, rows: StepBreakdown['rows'], moreKey: string, count = 0) {
        const more = count > 0 ? t(moreKey, { count }) : undefined
        return rows.length || more ? { title, rows, more } : null
    }
    switch (step.key) {
        case 'metering': {
            if (data.supply_gaps?.length) {
                return preview(t('supply.windows'), data.supply_gaps.map(gap => ({
                    label: [gap.meter_id, gap.direction.toUpperCase()].filter(Boolean).join(' '),
                    days: t(`pages.dashboard.cockpit.stepDetails.priceIssues.${gap.code}`),
                    dates: [localSlot(gap.start, format)],
                })), 'supply.moreIssues', data.more_supply_gaps)
            }
            const rows = (data.meters ?? []).filter(meter => meter.meter_id?.trim()).map(({ meter_id, missing_days, partial_days, from, to }) => {
                // Days between the first and last gaps can be complete.
                const dates = !from || !to ? [] : from === to ? [format(from)] : [
                    t('pages.overview.cards.firstGapDay', { date: format(from) }),
                    t('pages.overview.cards.lastGapDay', { date: format(to) }),
                ]
                const days = meteringGapDays(t, missing_days, partial_days) || undefined
                return { label: meter_id, days, dates }
            })
            return preview(t('pages.overview.cards.missingReadings'), rows, 'pages.overview.cards.moreMeters', data.more_meters)
        }
        case 'tariffs': {
            const rows = (data.ranges ?? []).filter(range => range.from && range.to).map(({ from, to }) => ({
                label: from === to ? format(from) : `${format(from)} – ${format(to)}`,
            }))
            return preview(t('pages.dashboard.cockpit.stepLabels.tariffs'), rows, 'pages.overview.cards.moreRanges', data.more_ranges)
        }
        case 'generated': {
            const rows = (data.missing_participants ?? []).filter(name => name.trim()).map(label => ({ label }))
            return preview(t('pages.overview.cards.missingInvoices'), rows, 'pages.overview.cards.moreParticipants', data.more_missing)
        }
        default:
            return null
    }
}

/** Cross-period alerts only: the attention types the cockpit cannot show as
 * steps. Localized from the structured fields — the English `label` fallback
 * is never rendered. */
export function attentionText(item: AttentionItem, t: TFunction, format: (v: string) => string): string {
    switch (item.type) {
        case 'email_failed':
            return t('pages.dashboard.attention.text.emailFailed', {
                number: item.invoice_number,
                recipient: item.recipient,
            })
        case 'email_unconfirmed':
            return t('pages.dashboard.attention.text.emailUnconfirmed', { number: item.invoice_number })
        case 'invoice_overdue':
            return t('pages.dashboard.attention.text.invoiceOverdue', {
                number: item.invoice_number,
                due: format(item.due_date ?? ''),
            })
        case 'participant_validity':
            return item.expired
                ? t('pages.dashboard.attention.text.participantExpired', {
                      name: item.participant_name,
                      validTo: format(item.valid_to ?? ''),
                  })
                : t('pages.dashboard.attention.text.participantExpiring', {
                      name: item.participant_name,
                      validTo: format(item.valid_to ?? ''),
                  })
        default:
            return item.label
    }
}
