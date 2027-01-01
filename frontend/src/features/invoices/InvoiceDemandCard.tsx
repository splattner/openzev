import { useTranslation } from 'react-i18next'
import { formatChf } from '../../lib/numbers'
import type { Invoice } from '../../types/api'

/** The same frozen shares as the PDF, available even before a draft has been rendered. */
export function InvoiceDemandCard({ invoice }: { invoice: Pick<Invoice, 'items'> }) {
    const { t } = useTranslation()
    const items = invoice.items?.filter(item => item.item_type === 'demand')
    if (!items?.length) return null
    return (
        <section className="card page-stack" aria-labelledby="invoice-demand-title">
            <h3 id="invoice-demand-title" className="m-0">{t('pages.tariffs.demand.title')}</h3>
            {items.map(item => (
                <dl className="m-0" key={item.id}>
                    <dt style={{ overflowWrap: 'anywhere' }}>{item.description}</dt>
                    <dd className="m-0"><strong>{formatChf(item.total_chf)}</strong></dd>
                </dl>
            ))}
        </section>
    )
}
