import { useTranslation } from 'react-i18next'
import { ConfirmDialog, useConfirmDialog } from '../../components/ConfirmDialog'
import { cancelInvoice } from '../../lib/api/invoices'
import { useToast } from '../../lib/toast'
import type { Invoice } from '../../types/api'
import { hasCreditApplied } from './invoiceCredits'
import { invoiceErrorText } from './paymentReference'

/** A replacement cannot be calculated until all conflicting issued shares are reversed. */
export function DemandCancellation({ invoice, onChanged }: { invoice: Invoice; onChanged: (row: Invoice) => void }) {
    const { t } = useTranslation()
    const { pushToast } = useToast()
    const { dialog, confirm, handleConfirm, handleCancel, isLoading } = useConfirmDialog()
    const zero = invoice.status === 'paid' && Number(invoice.total_chf) === 0
        && invoice.items?.some(item => item.item_type === 'demand') && !hasCreditApplied(invoice)
    if (invoice.participant_anonymized_at || invoice.payments?.length !== 0 || invoice.credits?.length
        || (!zero && invoice.status !== 'approved' && invoice.status !== 'sent')) return null

    const label = t('pages.tariffs.demand.cancel')
    return <div className="actions-row">
        <button type="button" className="button button-secondary" onClick={() => confirm({
            title: label,
            message: t('pages.tariffs.demand.cancelConfirm', { number: invoice.invoice_number }),
            confirmText: label,
            isDangerous: true,
            onConfirm: async () => {
                try {
                    onChanged(await cancelInvoice(invoice.id))
                } catch (error) {
                    pushToast(invoiceErrorText(t, error, t('common.error')), 'error')
                }
            },
        })}>{label}</button>
        {dialog && <ConfirmDialog {...dialog} isLoading={isLoading} onConfirm={handleConfirm} onCancel={handleCancel} />}
    </div>
}
