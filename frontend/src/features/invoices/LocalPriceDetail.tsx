import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { CivilDateInput } from '../../components/CivilDateInput'
import { Disclosure } from '../../components/Disclosure'
import { Notice } from '../../components/Notice'
import { SupplyDemandExplanation } from '../../components/SupplyDemandExplanation'
import { getLocalPriceDetail } from '../../lib/api/invoices'
import type { Invoice, LocalPriceRow } from '../../types/api'

function Value({ value }: { value: string }) {
    const { i18n } = useTranslation()
    const shown = Number(value).toLocaleString(i18n.language, { maximumSignificantDigits: 9 })
    const digits = value.replace(/^[+-]/, '').replace('.', '').replace(/^0+|0+$/g, '')
    return digits.length > 9
        ? <details><summary>≈ {shown}</summary>{value}</details>
        : shown
}

function Trades({ invoice, date }: { invoice: Invoice; date: string }) {
    const { t } = useTranslation()
    const [rows, setRows] = useState<LocalPriceRow[] | null>()
    const id = invoice.id
    useEffect(() => {
        const controller = new AbortController()
        getLocalPriceDetail(id, date, controller.signal).then(
            result => { if (!controller.signal.aborted) setRows(result) },
            () => { if (!controller.signal.aborted) setRows(null) },
        )
        return () => controller.abort()
    }, [id, date])
    if (rows === undefined) return <p role="status">{t('common.loading')}</p>
    if (rows === null) return <Notice tone="error">{t('supply.failed')}</Notice>
    const headers = [
        t('supply.slot'), t('supply.line'), 'kWh', `${t('pages.tariffs.energyTypes.feed_in')} CHF/kWh`,
        `${t('pages.tariffs.energyTypes.grid')} CHF/kWh`, t('supply.demandWeight'), `${t('pages.tariffs.energyTypes.local')} CHF/kWh`, 'CHF',
    ]
    const lines = new Map(invoice.items?.map((item, i) => [item.id, i + 1]))
    return <>
        <p role="status">{t('supply.verified')} {rows.length === 0 && t('supply.empty')}</p>
        {rows.length > 0 && <div className="table-scroll">
            <table className="local-trades">
                <thead><tr>{headers.map(name => <th key={name} scope="col">{name}</th>)}</tr></thead>
                <tbody>{rows.map(row => <tr key={row.item_id + row.start}>
                    <th scope="row">{row.start.slice(11)} – {row.end.slice(11)}</th>
                    <td data-label={headers[1]}>
                        <span>{t(`supply.${row.direction}`)} · {lines.get(row.item_id)}
                            {row.estimated && <strong> · {t('supply.estimated')}</strong>}</span>
                    </td>
                    {[row.kwh, row.feed_in, row.grid, row.weight, row.local, row.amount_chf].map((value, i) =>
                        <td key={headers[i + 2]} data-label={headers[i + 2]}><Value value={value} /></td>)}
                </tr>)}</tbody>
            </table>
        </div>}
    </>
}

export function LocalPriceDetail({ invoice }: { invoice: Invoice }) {
    const { t } = useTranslation()
    const [date, setDate] = useState(invoice.period_start)
    return <Disclosure lazy summary={t('supply.check')}>
        <p>{t('supply.average')}</p>
        <div className="mb-1"><SupplyDemandExplanation /></div>
        <CivilDateInput value={date} minDate={invoice.period_start} maxDate={invoice.period_end}
            ariaLabel={t('supply.day')} clearable={false} onChange={day => day && setDate(day)} />
        <Trades key={date} invoice={invoice} date={date} />
    </Disclosure>
}
