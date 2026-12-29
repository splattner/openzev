import { Link } from 'react-router-dom'
import { createPortal } from 'react-dom'
import { useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { FormModal } from '../../components/FormModal'
import { FormModalFooter } from '../../components/FormModalFooter'
import { Notice } from '../../components/Notice'
import { reviewDemand } from '../../lib/api/tariffs'
import { shiftIsoDate, todayBusinessIso } from '../../lib/dates'
import { formatChf } from '../../lib/numbers'
import type { DemandInput, DemandResult, TariffVersion } from '../../types/api'
import { formatTariffError } from './errors'
import { invalidateTariffQueries } from './invalidate'
import './DemandReview.css'

type Props = { tariff: TariffVersion, readOnly?: boolean }

export function DemandReview({ tariff, readOnly }: Props) {
    const { t } = useTranslation()
    const [open, setOpen] = useState(false)
    const months = tariff.confirmed_months ?? []
    const completed = tariff.valid_from < todayBusinessIso().slice(0, 7) + '-01'
    return <section className="page-stack">
        <p>{t('pages.tariffs.demand.scope')}</p>
        <p className="muted">{months.length
            ? t('pages.tariffs.demand.saved', { months: months.map(day => day.slice(0, 7)).join(', ') })
            : t('pages.tariffs.demand.pending')}</p>
        {!completed && <p>{t('pages.tariffs.apiErrors.demand_wait')}</p>}
        {completed && !readOnly && <div className="actions-row">
            <button type="button" className="button button-secondary" onClick={() => setOpen(true)}>
                {t('pages.tariffs.demand.review')}
            </button>
        </div>}
        {!readOnly && open && createPortal(<DemandDialog key={tariff.id} tariff={tariff} onClose={() => setOpen(false)} />, document.body)}
    </section>
}

type Review =
    | { step: 'entry' }
    | { step: 'preview', plan: DemandResult, input: DemandInput }
    | { step: 'inspect' | 'remove', plan: DemandResult }
    | { step: 'complete', plan: DemandResult | null }

function DemandDialog({ tariff, onClose }: { tariff: TariffVersion, onClose: () => void }) {
    const { t } = useTranslation()
    const client = useQueryClient()
    const last = shiftIsoDate(todayBusinessIso().slice(0, 7) + '-01', -1)
    const end = tariff.valid_to && tariff.valid_to < last ? tariff.valid_to : last
    const [month, setMonth] = useState((end < tariff.valid_from ? tariff.valid_from : end).slice(0, 7))
    const [csv, setCsv] = useState(false)
    const [review, setReview] = useState<Review>({ step: 'entry' })
    const result = review.step === 'entry' ? null : review.plan
    const input = review.step === 'preview' ? review.input : null
    const [error, setError] = useState('')
    const [busy, setBusy] = useState(false)
    const complete = review.step === 'complete'
    const removing = review.step === 'remove'
    const [verified, setVerified] = useState(false)
    const day = month + '-01'
    const blocked = result?.conflicts?.some(invoice => invoice.status !== 'draft') ?? false
    const stale = Boolean(result && !input && !result.confirmed)

    function reset() {
        setReview({ step: 'entry' })
        setError('')
        setVerified(false)
    }

    async function request(payload: DemandInput) {
        setBusy(true)
        setError('')
        try {
            const plan = await reviewDemand(tariff.id, payload)
            setVerified(false)
            if (payload.operation === 'confirm' || payload.operation === 'clear') {
                setReview({ step: 'complete', plan })
                await Promise.all([
                    invalidateTariffQueries(client, tariff.zev),
                    client.invalidateQueries({ queryKey: ['invoices'] }),
                ])
            } else if (!plan) {
                setError(t('pages.tariffs.demand.missing'))
                await invalidateTariffQueries(client, tariff.zev)
            } else if (payload.operation === 'preview') {
                setReview({ step: 'preview', plan, input: payload })
            } else {
                setReview({ step: 'inspect', plan })
            }
        } catch (err) {
            if (payload.operation === 'confirm') reset()
            setError(formatTariffError(err, t('pages.tariffs.demand.failed'), t))
        } finally {
            setBusy(false)
        }
    }

    async function submit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault()
        if (busy || complete || (result && (blocked || !verified))) return
        if (result && input && verified) {
            await request({ ...input, operation: 'confirm', verified: true, digest: result.digest,
                previous_digest: result.previous_digest })
            return
        }
        if (result && !input) {
            if (!removing) return
            await request({ month: day, operation: 'clear', digest: result.digest })
            return
        }
        const data = new FormData(event.currentTarget)
        const value = (key: string) => String(data.get(key) ?? '').trim()
        const payload: DemandInput = {
            operation: 'preview', month: day, reference: value('reference'), connection: value('connection'),
            minimum_kw: value('minimum_kw'), net_chf: value('net_chf'),
        }
        if (csv) {
            const file = data.get('intervals')
            if (!(file instanceof File) || !file.size || file.size > 750000) {
                setError(t('pages.tariffs.apiErrors.demand_csv'))
                return
            }
            setBusy(true)
            try {
                payload.intervals = await file.text()
            } catch {
                setBusy(false)
                setError(t('pages.tariffs.apiErrors.demand_csv'))
                return
            }
        } else {
            payload.peak_kw = value('peak_kw')
            if (value('peak_at')) payload.peak_at = value('peak_at')
        }
        await request(payload)
    }

    return <FormModal isOpen title={t('pages.tariffs.demand.review')} size="md" onClose={onClose}
        saving={busy} dirty={complete ? false : undefined}>
        <form className="demand-review" onSubmit={submit}>
            <p><strong>{tariff.name} · {Number(tariff.price_chf_per_kw)} CHF/kW/M</strong></p>
            <p>{t('pages.tariffs.demand.scope')} {t('pages.tariffs.demand.terms')}</p>
            <fieldset className="form-grid" disabled={busy}>
                <label>
                    <span>{t('pages.tariffs.demand.month')}</span>
                    <input type="month" placeholder="YYYY-MM" pattern="[0-9]{4}-(0[1-9]|1[0-2])" required min={tariff.valid_from.slice(0, 7)} max={end.slice(0, 7)}
                        value={month} onChange={e => { reset(); setMonth(e.target.value) }} />
                </label>
                {tariff.confirmed_months?.includes(day) && <div className="actions-row">
                    <button type="button" className="button button-secondary"
                        onClick={() => { reset(); void request({ month: day, operation: 'inspect' }) }}>
                        {t('pages.tariffs.demand.inspect')}
                    </button>
                </div>}
            </fieldset>
            {!complete && (!result || input) && <fieldset key={month} className="form-grid" disabled={busy} onChange={reset}>
                <label><span>{t('pages.tariffs.demand.reference')}</span>
                    <input name="reference" required maxLength={80} /></label>
                <label><span>{t('pages.tariffs.demand.connection')}</span>
                    <input name="connection" required maxLength={200} /></label>
                <label><span>{t('pages.tariffs.demand.minimum')}</span>
                    <input name="minimum_kw" type="number" required min="0" step="0.00001" /></label>
                <label><span>{t('pages.tariffs.demand.amount')}</span>
                    <input name="net_chf" type="number" required min="0" step="0.01" /></label>
                <label className="grid-span-full"><span>{t('pages.tariffs.demand.source')}</span>
                    <select value={csv ? 'intervals' : 'statement'} onChange={event => setCsv(event.target.value === 'intervals')}>
                        <option value="statement">{t('pages.tariffs.demand.statement')}</option>
                        <option value="intervals">{t('pages.tariffs.demand.intervals')}</option>
                    </select>
                </label>
                {csv ? <label className="grid-span-full">
                    <span>{t('pages.tariffs.demand.csv')}</span>
                    <input type="file" name="intervals" accept=".csv,text/csv" required />
                    <small>{t('pages.tariffs.demand.format')}</small>
                </label> : <>
                    <label><span>{t('pages.tariffs.demand.peak')}</span>
                        <input name="peak_kw" type="number" min="0" step="0.00001" required /></label>
                    <label><span>{t('pages.tariffs.demand.time')}</span>
                        <input name="peak_at" placeholder="2026-03-24T11:15+01:00" maxLength={40} /></label>
                </>}
            </fieldset>}
            {stale && <Notice tone="warning">{t('pages.tariffs.apiErrors.demand_changed')}</Notice>}
            {result && <DemandBreakdown plan={result} />}
            {result && review.step === 'inspect' && <div className="actions-row">
                <button type="button" className="button button-secondary" onClick={reset}>
                    {t('pages.tariffs.demand.replace')}
                </button>
                <button type="button" className="button button-secondary" onClick={() => setReview({ step: 'remove', plan: result })}>
                    {t('pages.tariffs.demand.clear')}
                </button>
            </div>}
            {result && !complete && (input || removing) && !blocked && <>
                <label className="actions-row">
                    <input type="checkbox" required checked={verified} disabled={busy} onChange={e => setVerified(e.target.checked)} />
                    {t(input ? 'pages.tariffs.demand.verify' : 'pages.tariffs.demand.clearHint')}
                </label>
            </>}
            {error && <Notice tone="error">{error}</Notice>}
            {complete ? <div className="actions-row">
                <strong role="status">{t(result ? 'pages.tariffs.demand.confirmed' : 'pages.tariffs.demand.cleared')}</strong>
                <button type="button" className="button button-secondary" onClick={onClose}>{t('common.close')}</button>
            </div> : result && (blocked || (!input && !removing)) ? <div className="actions-row">
                {blocked && input && <button type="button" className="button button-primary" disabled={busy}
                    onClick={() => void request(input)}>{t('pages.tariffs.demand.preview')}</button>}
                <button type="button" className="button button-secondary" onClick={onClose}>{t('common.close')}</button>
            </div> : <FormModalFooter isPending={busy} onCancel={onClose}
                disabled={Boolean(result && !verified) || end < tariff.valid_from}
                submitLabel={t(!result ? 'pages.tariffs.demand.preview' : input ? 'pages.tariffs.demand.confirm' : 'pages.tariffs.demand.clear')} />}
        </form>
    </FormModal>
}

function DemandBreakdown({ plan }: { plan: DemandResult }) {
    const { t } = useTranslation()
    const drafts = plan.conflicts?.filter(invoice => invoice.status === 'draft') ?? []
    const issued = plan.conflicts?.filter(invoice => invoice.status !== 'draft') ?? []
    function invoiceLinks(rows: typeof issued) {
        return <ul>{rows.map(row => <li key={row.id}>
            <Link to={`/billing/invoices/${row.id}?review=demand`} target="_blank" rel="noopener noreferrer">
                {row.invoice_number} · {t('pdf.openInNewTab')}
            </Link>
        </li>)}</ul>
    }
    return <section className="demand-distribution" aria-live="polite">
        <h3>{plan.reference} · {plan.connection} · {plan.month.slice(0, 7)}</h3>
        <p>{t(plan.source === 'statement' ? 'pages.tariffs.demand.statement' : 'pages.tariffs.demand.intervals')}
            {' · '}{Number(plan.peak_kw)} kW · {plan.peak_at || t('pages.tariffs.demand.unknown')}
            {plan.source === 'intervals' && <> · {t('pages.tariffs.demand.substitutes', { number: plan.substitutes })}</>}</p>
        <p>{t('pages.tariffs.demand.calculation', { minimum: Number(plan.minimum_kw), quantity: Number(plan.billable_kw),
            price: Number(plan.price_chf_per_kw), amount: formatChf(plan.net_chf) })}</p>
        {plan.vat_mode !== 'not_registered' && <p>
            {t(plan.vat_mode === 'inclusive' ? 'pages.tariffs.demand.inclusive' : 'pages.tariffs.demand.registered',
                { rate: Number((Number(plan.vat_rate) * 100).toFixed(2)) })}
        </p>}
        <strong>{t('pages.tariffs.demand.split', { amount: formatChf(plan.total_chf), energy: plan.grid_kwh })}</strong>
        <ul>{plan.shares.map(row => <li key={row.participant}>
            {row.name} · {row.grid_kwh} kWh · <strong>{formatChf(row.amount_chf)}</strong>
        </li>)}</ul>
        {plan.shares.length > 0 && <small>{t('pages.tariffs.demand.rounding')}</small>}
        {drafts.length > 0 && <Notice tone="warning">
            {t('pages.tariffs.demand.drafts')} {plan.confirmed ? invoiceLinks(drafts) : drafts.map(row => row.invoice_number).join(', ')}
        </Notice>}
        {issued.length > 0 && <Notice tone="warning">
            {t('pages.tariffs.apiErrors.demand_conflict')}
            {invoiceLinks(issued)}
        </Notice>}
    </section>
}
